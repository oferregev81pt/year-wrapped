#!/usr/bin/env python3
"""Turn stats.json from collect_stats.py into one self-contained Wrapped story page.

Usage:
  python3 build_page.py --stats stats.json --name "Dana" --out wrapped.html
         [--palette poster|night|mono|ocean] [--persona-name "The Conductor" --persona-line "..."]
         [--extra extra_slides.json] [--source-note "..."]

extra_slides.json is an optional list of {"kicker", "big", "text", "bg"} objects for
cards that are not in Claude Code history (for example, webinars or posts). bg is one of
c1..c5. They are shown after the model card, before the persona.
"""
import argparse, json, os, re

PALETTES = {
    "poster": {"--ink": "#1d1033", "--c1": "#ff5a2b", "--c2": "#ffd53d", "--c3": "#76dfae", "--c4": "#93b7ff", "--c5": "#ff9ecb", "--paper": "#fff5e6"},
    "night":  {"--ink": "#12062e", "--c1": "#ff5fa2", "--c2": "#c8ff4d", "--c3": "#3fe0d0", "--c4": "#9b6bff", "--c5": "#f5f1ff", "--paper": "#f5f1ff"},
    "ocean":  {"--ink": "#0b1d2e", "--c1": "#ff7a59", "--c2": "#ffe066", "--c3": "#5ce1c6", "--c4": "#7fb7ff", "--c5": "#ffb3c7", "--paper": "#f4fbff"},
    "mono":   {"--ink": "#111111", "--c1": "#e8e8e8", "--c2": "#ffffff", "--c3": "#d4d4d4", "--c4": "#bdbdbd", "--c5": "#f2f2f2", "--paper": "#fafafa"},
}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--stats", required=True)
    ap.add_argument("--name", required=True, help="first name shown on the cards")
    ap.add_argument("--out", default="wrapped.html")
    ap.add_argument("--palette", default="poster", choices=sorted(PALETTES))
    ap.add_argument("--persona-name"); ap.add_argument("--persona-line")
    ap.add_argument("--extra", help="JSON file with extra slides")
    ap.add_argument("--source-note", help="replaces the footnote on the summary card")
    a = ap.parse_args()

    here = os.path.dirname(os.path.abspath(__file__))
    tpl = open(os.path.join(here, "..", "assets", "template.html"), encoding="utf-8").read()
    data = json.load(open(a.stats, encoding="utf-8"))
    data["name"] = a.name
    if a.persona_name:
        data["persona"] = {"name": a.persona_name, "line": a.persona_line or data["persona"]["line"]}
    if a.extra:
        data["extra_slides"] = json.load(open(a.extra, encoding="utf-8"))
    if a.source_note:
        data["source_note"] = a.source_note

    year = data["range"]["until"][:4]
    title = f"{a.name}'s Claude Wrapped {year}"
    payload = json.dumps(data, ensure_ascii=False).replace("</", "<\\/")
    pal = PALETTES[a.palette]
    css = re.sub(r":root\{--ink:[^}]*?--paper:#[0-9a-fA-F]{3,8};",
                 ":root{" + "".join(f"{k}:{v};" for k, v in pal.items()), tpl, count=1)
    html = css.replace("__TITLE__", title.replace("<", "&lt;")).replace("/*__WRAPPED_DATA__*/null", payload)
    with open(a.out, "w", encoding="utf-8") as f:
        f.write(html)
    print(f"Wrote {a.out} ({len(html) // 1024} KB), title: {title}")


if __name__ == "__main__":
    main()
