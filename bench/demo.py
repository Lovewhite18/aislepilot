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
        page.replace('<link rel="stylesheet" href="/twins.css">', f"<style>{css}</style>")
        .replace("<!-- snapshots -->", f"<script>window.snapshots={snapshots}</script>")
        .replace('<script src="/twins.js"></script>', f"<script>{js}</script>")
    )


if __name__ == "__main__":
    Path("docs/twin-lab.html").write_text(build(), encoding="utf8", newline="\n")
