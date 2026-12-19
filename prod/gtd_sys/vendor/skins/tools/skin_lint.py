"""skin_lint.py - find hard-coded look values a skin cannot reach (skinroles 20261119).

    python skin_lint.py <rom folder or file> [...] [--json] [--summary] [--strict] [--fallbacks] [--max=N]
    --summary: one line per folder (total and per-category counts)

A rom is skin-ready when every color, border color, radius, shadow and font in its rules
comes from a token (var(--dex-role-*), a --dex-* core token, or the rom's own --xyz-* token
that is mapped from them). Literal values are allowed ONLY as the rom's native fallback:
custom-property declarations (--name: value) inside a :root-level block (:root, :where(:root),
:root:not([data-dsc-skin]), html, [data-theme=...]). Skin files (*.dsc folders, skin-packs)
are skipped: that is where literals belong.

Scans *.css, <style> blocks and style="" in *.html, and inline styles built in *.js
(style="...", .style.x = "...", cssText, setProperty("--x", "#...")).

Categories: color, font, radius, shadow, token (a --x: literal outside a :root block),
unmapped (a rom token with a literal look value that rules use, but that no [data-dsc-skin]
block maps to the shared roles, so every skin shows the rom's own value),
fallback (a literal inside var(--x, <literal>); reported, counted only with --fallbacks).
A JS or HTML line that carries a color as data (not a look) says so with the comment "skin-lint: data".
Exit code 1 with --strict when anything counts. Read-only: never writes a file."""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

NAMED = set("""aliceblue antiquewhite aqua aquamarine azure beige bisque black blanchedalmond blue blueviolet brown
burlywood cadetblue chartreuse chocolate coral cornflowerblue cornsilk crimson cyan darkblue darkcyan darkgoldenrod
darkgray darkgreen darkgrey darkkhaki darkmagenta darkolivegreen darkorange darkorchid darkred darksalmon darkseagreen
darkslateblue darkslategray darkslategrey darkturquoise darkviolet deeppink deepskyblue dimgray dimgrey dodgerblue
firebrick floralwhite forestgreen fuchsia gainsboro ghostwhite gold goldenrod gray grey green greenyellow honeydew
hotpink indianred indigo ivory khaki lavender lavenderblush lawngreen lemonchiffon lightblue lightcoral lightcyan
lightgoldenrodyellow lightgray lightgreen lightgrey lightpink lightsalmon lightseagreen lightskyblue lightslategray
lightslategrey lightsteelblue lightyellow lime limegreen linen magenta maroon mediumaquamarine mediumblue mediumorchid
mediumpurple mediumseagreen mediumslateblue mediumspringgreen mediumturquoise mediumvioletred midnightblue mintcream
mistyrose moccasin navajowhite navy oldlace olive olivedrab orange orangered orchid palegoldenrod palegreen
paleturquoise palevioletred papayawhip peachpuff peru pink plum powderblue purple rebeccapurple red rosybrown
royalblue saddlebrown salmon sandybrown seagreen seashell sienna silver skyblue slateblue slategray slategrey snow
springgreen steelblue tan teal thistle tomato turquoise violet wheat white whitesmoke yellow yellowgreen""".split())
GENERIC = {"serif", "sans-serif", "monospace", "cursive", "fantasy", "system-ui", "ui-monospace", "ui-sans-serif",
           "ui-serif", "ui-rounded", "emoji", "math"}
JS_STYLE_LINE = re.compile(r"style|colou?r|background|border|fill|stroke|\bRED\b|\bINK\b", re.I)
COLOR_RE = re.compile(r"#[0-9a-fA-F]{3,8}\b|\b(?:rgba?|hsla?|hwb|lab|lch|oklab|oklch)\(")
WORD_RE = re.compile(r"[A-Za-z-]+")
LEN_RE = re.compile(r"(?<![\w-])-?(?:\d*\.)?\d+(?:px|em|rem|%|vh|vw|pt)(?![\w-])")
ROOTISH = re.compile(r"^(?:(?::where\()?(?::root|html)\)?(?:\[[^\]]*\]|:not\([^)]*\)|\.[\w-]+)*|\[data-theme[^\]]*\])$")
COLOR_PROPS = ("color", "background", "border", "outline", "fill", "stroke", "caret", "text-decoration", "column-rule",
               "accent-color", "scrollbar-color")


def strip_vars(v: str) -> tuple[str, list[str]]:
    """Remove var(...) calls (nesting-aware); return the rest and the literal fallbacks found."""
    out, fb, i = [], [], 0
    while i < len(v):
        if v.startswith("var(", i):
            depth, j = 0, i
            while j < len(v):
                if v[j] == "(":
                    depth += 1
                elif v[j] == ")":
                    depth -= 1
                    if depth == 0:
                        break
                j += 1
            inner = v[i + 4:j]
            if "," in inner:
                rest = inner.split(",", 1)[1]
                r2, fb2 = strip_vars(rest)
                fb += fb2
                if r2.strip():
                    fb.append(r2.strip())
            out.append(" ")
            i = j + 1
        else:
            out.append(v[i])
            i += 1
    return "".join(out), fb


def has_color(rest: str) -> bool:
    if COLOR_RE.search(rest):
        return True
    return any(w.lower() in NAMED for w in WORD_RE.findall(re.sub(r"url\([^)]*\)", " ", rest)))


def check_decl(prop: str, val: str, rootish: bool) -> list[tuple[str, str]]:
    prop = prop.strip().lower()
    val = re.sub(r"\s*!important\s*$", "", val.strip())
    hits: list[tuple[str, str]] = []
    if prop.startswith("--"):
        rest, _ = strip_vars(val)
        if not rootish and (has_color(rest) or re.search(r"[\"']", rest)):
            hits.append(("token", f"{prop}: {val}"))
        return hits
    rest, fbs = strip_vars(val)
    low = rest.lower()
    for fb in fbs:
        if has_color(fb) or re.search(r"[\"']", fb) or any(not m.endswith("%") for m in LEN_RE.findall(fb)):
            hits.append(("fallback", f"{prop}: {val}"))
            break
    if prop.startswith(COLOR_PROPS) or prop in ("box-shadow", "text-shadow", "background-image"):
        if has_color(rest):
            hits.append(("color", f"{prop}: {val}"))
    if prop in ("font-family", "font"):
        words = {w.lower() for w in WORD_RE.findall(rest)}
        if re.search(r"[\"']", rest) or words & GENERIC or (prop == "font-family" and rest.strip() and
                                                            rest.strip().lower() not in ("inherit", "initial", "unset")):
            hits.append(("font", f"{prop}: {val}"))
    if prop.startswith("border") and "radius" in prop:
        # 50% is a circle (a dot or a round bullet), a shape rather than a skin choice
        lens = [m for m in LEN_RE.findall(rest) if float(re.sub(r"[a-z%]+$", "", m)) != 0 and m != "50%"]
        if lens:
            hits.append(("radius", f"{prop}: {val}"))
    if prop in ("box-shadow", "text-shadow"):
        if rest.strip() and rest.strip().lower() not in ("none", "inherit", "initial", "unset") and LEN_RE.search(rest):
            if not any(h[0] == "color" for h in hits):
                hits.append(("shadow", f"{prop}: {val}"))
    return hits


def css_hits(text: str, line0: int = 1) -> list[tuple[int, str, str]]:
    """Brace walk: selector stack, skip @font-face, report (line, category, decl)."""
    out: list[tuple[int, str, str]] = []
    text = re.sub(r"/\*.*?\*/", lambda m: re.sub(r"[^\n]", " ", m.group(0)), text, flags=re.S)
    stack: list[str] = []
    buf, start, i = "", 0, 0
    line = line0
    while i < len(text):
        ch = text[i]
        if ch == "{":
            stack.append(" ".join(buf.split()))
            buf = ""
        elif ch == "}":
            if buf.strip():
                out += decl_hits(buf, stack, line - buf.count("\n"))
            buf = ""
            if stack:
                stack.pop()
        elif ch == ";" and stack:
            out += decl_hits(buf, stack, line - buf.count("\n"))
            buf = ""
        else:
            buf += ch
        if ch == "\n":
            line += 1
        i += 1
    return out


TOK = {"defs": {}, "uses": {}}


def decl_hits(buf: str, stack: list[str], line: int) -> list[tuple[int, str, str]]:
    if any(s.lower().startswith("@font-face") for s in stack) or ":" not in buf:
        return []
    prop, val = buf.split(":", 1)
    if not re.fullmatch(r"\s*-{0,2}[\w-]+\s*", prop):
        return []
    sel = stack[-1] if stack else ""
    native_only = ":not([data-dsc-skin])" in sel.replace(" ", "")
    skin = "[data-dsc-skin]" in sel and not native_only
    name = prop.strip()
    if name.startswith("--"):
        rest, _ = strip_vars(val)
        look = has_color(rest) or bool(re.search(r"[\"']", rest)) or bool({w.lower() for w in WORD_RE.findall(rest)} & GENERIC)
        TOK["defs"].setdefault(name, []).append(("native" if native_only else "skin" if skin else "any", look, line))
    if not native_only:
        for u in re.findall(r"var\((--[\w-]+)", val):
            TOK["uses"].setdefault(u, line + buf[:len(buf) - len(buf.lstrip())].count("\n"))
    rootish = all(ROOTISH.match(p.strip()) for p in sel.split(",")) if sel else False
    lead = len(buf) - len(buf.lstrip("\n "))
    ln = line + buf[:lead].count("\n")
    return [(ln, c, d) for c, d in check_decl(prop, val, rootish)]


def inline_hits(style: str, line: int) -> list[tuple[int, str, str]]:
    out = []
    for part in style.split(";"):
        if ":" in part:
            p, v = part.split(":", 1)
            if re.fullmatch(r"\s*-{0,2}[\w-]+\s*", p):
                out += [(line, c, d) for c, d in check_decl(p, v, False)]
    return out


JS_PROP = {"color": "color", "background": "background", "backgroundColor": "background-color", "borderColor": "border-color",
           "border": "border", "font": "font", "fontFamily": "font-family", "boxShadow": "box-shadow", "borderRadius": "border-radius",
           "outline": "outline"}


def unmapped() -> list[tuple[int, str, str]]:
    """Rom tokens the rules read that keep a literal look value under every skin."""
    out, defs = [], TOK["defs"]
    resolved: dict[str, bool] = {}

    def needs_map(name: str, seen: frozenset = frozenset()) -> bool:
        if name in resolved:
            return resolved[name]
        ds = defs.get(name, [])
        if not ds or name.startswith("--dex-") or any(d[0] == "skin" for d in ds) or name in seen:
            resolved[name] = False
            return False
        r = any(d[1] for d in ds if d[0] == "any") or all(d[0] == "native" for d in ds)
        resolved[name] = r
        return r
    for name, line in sorted(TOK["uses"].items(), key=lambda x: x[1]):
        if needs_map(name):
            why = "only defined for Rom's own look" if all(d[0] == "native" for d in defs[name]) else "literal, never mapped under [data-dsc-skin]"
            out.append((line, "unmapped", f"{name} ({why})"))
    return out


def file_hits(path: Path) -> list[tuple[int, str, str]]:
    text = path.read_text(encoding="utf-8", errors="replace")
    suf = path.suffix.lower()
    TOK["defs"], TOK["uses"] = {}, {}
    if suf == ".css":
        return css_hits(text) + unmapped()
    out: list[tuple[int, str, str]] = []
    lines = text.split("\n")
    if suf in (".html", ".htm"):
        for m in re.finditer(r"<style[^>]*>(.*?)</style>", text, flags=re.S | re.I):
            out += css_hits(m.group(1), text[:m.start(1)].count("\n") + 1)
    for n, ln in enumerate(lines, 1):
        # a color that is data, not look (a picker's default, a user's saved swatch), is marked on its line
        # with the comment "skin-lint: data" (// in JS, <!-- --> in HTML); that line then stays quiet.
        if "skin-lint: data" in ln:
            continue
        for m in re.finditer(r"style=\\?[\"']([^\"'\\]+)", ln):
            out += inline_hits(m.group(1), n)
        if suf == ".js":
            for m in re.finditer(r"cssText\s*[+]?=\s*([\"'`])(.*?)\1", ln):
                out += inline_hits(m.group(2), n)
            for m in re.finditer(r"\.style\.(\w+)\s*=\s*([\"'`])([^\"'`]*)\2", ln):
                prop = JS_PROP.get(m.group(1))
                if prop:
                    out += [(n, c, d) for c, d in check_decl(prop, m.group(3), False)]
            for m in re.finditer(r"setProperty\(\s*[\"'](--[\w-]+)[\"']\s*,\s*[\"']([^\"']+)[\"']", ln):
                rest, _ = strip_vars(m.group(2))
                if has_color(rest):
                    out.append((n, "token", f"{m.group(1)}: {m.group(2)} (set from JS)"))
            # "#rrggbb" / "#rrggbbaa" string literals used as colors in JS. 3/4-digit ones ("#d33") count
            # only on a line that also talks about style/color, so "#add" (an element id) stays quiet.
            for m in re.finditer(r"[\"'](#[0-9a-fA-F]{6}|#[0-9a-fA-F]{8})[\"']", ln):
                out.append((n, "color", f"JS literal {m.group(1)}"))
            if JS_STYLE_LINE.search(ln):
                for m in re.finditer(r"[\"'](#[0-9a-fA-F]{3}|#[0-9a-fA-F]{4})[\"']", ln):
                    out.append((n, "color", f"JS literal {m.group(1)}"))
    return out


SKIP_DIRS = {"node_modules", "vendor", "__pycache__", ".git", "tests", "test", "store", "data", "library", "media"}


def files_of(arg: Path) -> list[Path]:
    if arg.is_file():
        return [arg]
    out = []
    for p in sorted(arg.rglob("*")):
        if not p.is_file() or p.suffix.lower() not in (".css", ".html", ".htm", ".js"):
            continue
        parts = {x.lower() for x in p.relative_to(arg).parts[:-1]}
        if parts & SKIP_DIRS or any(x.endswith(".dsc") or x == "skin-packs" for x in parts):
            continue
        if p.name.startswith("test_") or p.name.endswith((".min.js", ".min.css")):
            continue
        out.append(p)
    return out


def main(argv: list[str]) -> int:
    args = [a for a in argv if not a.startswith("--")]
    flags = {a for a in argv if a.startswith("--") and not a.startswith("--max")}
    mx = 12
    for a in argv:
        if a.startswith("--max="):
            mx = int(a.split("=", 1)[1])
    report, total = [], 0
    for a in args:
        root = Path(a)
        for f in files_of(root):
            hits = file_hits(f)
            counted = [h for h in hits if h[1] != "fallback" or "--fallbacks" in flags]
            cats: dict[str, int] = {}
            for h in hits:
                cats[h[1]] = cats.get(h[1], 0) + 1
            total += len(counted)
            report.append({"file": str(f), "count": len(counted), "by": cats,
                           "hits": [{"line": l, "cat": c, "decl": d[:160]} for l, c, d in hits]})
    if "--summary" in flags:
        for a in args:
            rs = [r for r in report if Path(r["file"]).is_relative_to(Path(a)) or r["file"] == a]
            by: dict[str, int] = {}
            for r in rs:
                for k, v in r["by"].items():
                    by[k] = by.get(k, 0) + v
            n = sum(r["count"] for r in rs)
            print(f"{a}: {n} leftovers in {sum(1 for r in rs if r['count'])} files  " + " ".join(f"{k}={v}" for k, v in sorted(by.items())))
        print(f"TOTAL leftovers: {total}")
    elif "--json" in flags:
        print(json.dumps({"total": total, "files": report}, indent=1))
    else:
        for r in report:
            if not r["hits"]:
                continue
            by = ", ".join(f"{k} {v}" for k, v in sorted(r["by"].items()))
            print(f"{r['file']}: {r['count']} ({by})")
            for h in [h for h in r["hits"] if h["cat"] != "fallback" or "--fallbacks" in flags][:mx]:
                print(f"   {h['line']:>5}  {h['cat']:<8} {h['decl']}")
        print(f"TOTAL leftovers: {total}" + ("" if "--fallbacks" in flags else "  (literal var() fallbacks not counted; add --fallbacks)"))
    return 1 if ("--strict" in flags and total) else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
