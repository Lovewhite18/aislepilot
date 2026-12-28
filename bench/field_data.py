"""Prepare the optional local sample. Do not commit or ship the raw recordings."""

import argparse
import hashlib
import json
import urllib.request
from pathlib import Path

REVISION = "ed9ec8192b803c90aa0335b6c77850f17e5e8f4c"
BASE = f"https://raw.githubusercontent.com/1988kramer/UTIAS-practice/{REVISION}/MRCLAM_Dataset1"
HASHES = [
    "c6e6f1d4bd241e8612f0947387c8ec1c3a617438e91be38dc2a9cb70a67ff0a9",
    "6f18dc6de7925577b74dad293e136743556e5cdd4c3b836bbfb9692a93102fd8",
    "cd389d151679d8053f58675e1f77a49cc56710d8551c5c8f080e8f902c835380",
    "9ab55e17a7d5e1677efe72bf9fa9409aa87869849fd9c02d9ef2555fb9fb19ac",
    "473acf3062890783964aeabc1f9564709e3d96bd34538641f8c387b2e316fea6",
]


def prepare(download=False):
    dest = Path(".local/MRCLAM_Dataset1")
    dest.mkdir(exist_ok=True, parents=True)
    files = []
    for i, digest in enumerate(HASHES, 1):
        name = f"Robot{i}_Groundtruth.dat"
        path = dest / name
        if not path.exists() and download:
            with urllib.request.urlopen(f"{BASE}/{name}", timeout=60) as response:
                data = response.read(6_000_000)
        else:
            data = path.read_bytes()
        if hashlib.sha256(data).hexdigest() != digest:
            raise ValueError(f"Unexpected SHA-256 for {name}")
        if not path.exists():
            path.write_bytes(data)
        files.append({"name": name, "text": data.decode("ascii")})
    Path(".local/utias.js").write_text(
        "window.utiasData=" + json.dumps(files, separators=(",", ":")) + ";\n",
        encoding="utf8",
        newline="\n",
    )
    print("Five files verified. Open docs/twin-lab.html and select UTIAS.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--download", action="store_true", help="Fetch missing files from mirror")
    prepare(parser.parse_args().download)
