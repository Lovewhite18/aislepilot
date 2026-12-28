"""Build a standalone evidence viewer. No scripts, fonts or logs fetched remotely."""

import json
from pathlib import Path

from aislepilot.evidence import demonstrate
from aislepilot.server import ROOT

SCENES = ((8, 60), (31, 125), (20007, 60), (20310, 60), (20672, 60))


def build():
    page = (ROOT / "twins.html").read_text(encoding="utf8")
    css = (ROOT / "twins.css").read_text(encoding="utf8")
    js = (ROOT / "twins.js").read_text(encoding="utf8")
    snapshots = json.dumps([demonstrate(*case) for case in SCENES], separators=(",", ":"))
    return (
        page.replace('href="/field"', 'href="twin-lab.html"')
        .replace('<link rel="stylesheet" href="/twins.css">', f"<style>{css}</style>")
        .replace("<!-- snapshots -->", f"<script>window.snapshots={snapshots}</script>")
        .replace('<script src="/twins.js"></script>', f"<script>{js}</script>")
    )


def field():
    page = (ROOT / "field.html").read_text(encoding="utf8")
    css = (ROOT / "field.css").read_text(encoding="utf8")
    names = ("audit", "review", "field")
    scripts = [(ROOT / f"{name}.js").read_text(encoding="utf8") for name in names]
    for name in names:
        page = page.replace(f'<script defer src="/{name}.js"></script>', "")
    js = "\n".join(scripts)
    return page.replace(
        '<link rel="stylesheet" href="/field.css">', f"<style>{css}</style>"
    ).replace("</body>", f"<script>{js}</script></body>")


if __name__ == "__main__":
    Path("docs/simulation-lab.html").write_text(build(), encoding="utf8", newline="\n")
    Path("docs/twin-lab.html").write_text(field(), encoding="utf8", newline="\n")
