#!/usr/bin/env python3
"""Compile the design system's tokens.json into arena/web/static/tokens.css."""
import json, pathlib, re

ROOT = pathlib.Path(__file__).resolve().parent.parent
SRC = ROOT / "design" / "tokens.json"
OUT = ROOT / "arena" / "web" / "static" / "tokens.css"

def value(v, theme, first):
    v = v if isinstance(v, str) else v.get(theme, v[first])
    m = re.fullmatch(r"\{(.+)\}", v)
    return f"var(--{m.group(1)})" if m else v

def build():
    t = json.loads(SRC.read_text(encoding="utf-8"))
    themes = [x["id"] for x in t["color"]["themes"]]
    themed = t["color"]["tokens"] + t["shadow"]["tokens"]
    out = []
    for i, th in enumerate(themes):
        sel = f':root, [data-theme="{th}"]' if i == 0 else f'[data-theme="{th}"]'
        body = "\n".join(f"  --{k['name']}: {value(k['value'], th, themes[0])};" for k in themed)
        out.append(f"{sel} {{\n{body}\n}}")
    flat = [k for fam in ("spacing", "radius", "size", "zIndex") for k in t[fam]["tokens"]]
    fonts = [f"  --font-{k}: {s};" for k, s in t["type"]["families"].items()]
    out.append(":root {\n" + "\n".join([f"  --{k['name']}: {k['value']};" for k in flat] + fonts) + "\n}")
    for g in t["type"]["groups"]:
        for s in g["styles"]:
            ls = f" letter-spacing: {s['letterSpacing']};" if "letterSpacing" in s else ""
            out.append(f".{s['name']} {{ font: {s['fontWeight']} {s['fontSize']}/{s['lineHeight']} var(--font-{s.get('family', g['family'])});{ls} }}")
    OUT.write_text("/* Generated from design/tokens.json. Do not edit. */\n" + "\n".join(out) + "\n", encoding="utf-8")

if __name__ == "__main__":
    build()
