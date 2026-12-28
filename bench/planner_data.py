"""Convert the next six RoboCup excerpts. Keep them separate from development games."""

import argparse
import json
from pathlib import Path

from .robocup import ROOT, convert, fetch

MATCHES = {
    "2024-07-18_12-01_GROUP_PHASE_TurtleRabbit-vs-UBC_Thunderbots": "930d8b8af7dbeef600c1f8e6de843598afc4f83985ad17e3920dc776de686321",
    "2024-07-18_13-03_GROUP_PHASE_ITAndroids-vs-A-Team": "33c622e0cb777f7495bf276b292e621f12ad6ba0c650ed8ab86f5cb0020f5866",
    "2024-07-18_14-14_GROUP_PHASE_RoboJackets-vs-NAMeC": "7fbd90f8fd4ca9b97843263a26e6df7fcc3815d28f8105136dbd508b0d3e9bcb",
    "2024-07-18_15-01_GROUP_PHASE_Ri-one-vs-Delft_Mercurians": "c8c4c879b53187454cf8772a1292ab49cd169e291bcb4b0e6a853a839a17d760",
    "2024-07-18_16-01_GROUP_PHASE_RoboFEI-vs-ITAndroids": "f9317813e7ee2f509b97e4e047fe52c99e5b2cdfb8eecad2abd5e2677b5fb526",
    "2024-07-18_17-04_GROUP_PHASE_NAMeC-vs-UBC_Thunderbots": "9f731f44ff14f31b7cf836eda74cef2a18c09b470849681d854320c1f9b485f5",
}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--download", action="store_true")
    download = parser.parse_args().download
    ROOT.mkdir(exist_ok=True)
    records = []
    for game, (name, digest) in enumerate(MATCHES.items(), 4):
        info = convert(fetch(name, digest, download), game, stop=188)
        print(game, info, flush=True)
        records.append({"game": game, "name": name, "prefix_sha256": digest, "sources": info})
    dest = Path("results/planner")
    dest.mkdir(exist_ok=True, parents=True)
    (dest / "ingest.json").write_text(
        json.dumps(records, indent=2) + "\n", encoding="utf8", newline="\n"
    )


if __name__ == "__main__":
    main()
