"""Read the two tracker streams from a pinned prefix of three official SSL game logs."""

import argparse
import csv
import gzip
import hashlib
import json
import math
import statistics
import struct
import urllib.request
from collections import defaultdict
from pathlib import Path

from google.protobuf import descriptor_pb2, descriptor_pool, message_factory

BASE = "https://seafile.tigers-mannheim.de/d/e85851d9bc9944bf95bb/files/?p=%2Fgamelogs%2F2024%2Fdiv-b%2F"
GAMES = {
    "2024-07-18_07-18_GROUP_PHASE_ITAndroids-vs-Delft_Mercurians": "be1c1d889103e749f00c705b404be22fb775b0654220039c0ef9cc4b21d99f59",
    "2024-07-18_09-04_GROUP_PHASE_A-Team-vs-Ri-one": "32f6c4fade3e3aa34277665a380b09563a9591959c02eeb12586bfd374a895b1",
    "2024-07-18_11-01_GROUP_PHASE_RoboFEI-vs-Delft_Mercurians": "1784bd92147e5ef4ad46a9b6bd3567a1580a158b4732ccea7a0c1a537f9aa091",
}
SOURCES = ("ER-FORCE", "TIGERs")
ROOT = Path(".local")
PREFIX = 16 * 1024**2


def tracker_type():
    """Wire-compatible read-only subset of SSL TrackerWrapperPacket (proto2)."""
    desc = descriptor_pb2.FileDescriptorProto(name="tracker_subset.proto", syntax="proto2")
    field = descriptor_pb2.FieldDescriptorProto
    for name, fields in {
        "Vec": [(1, "x", field.TYPE_FLOAT), (2, "y", field.TYPE_FLOAT)],
        "Identity": [(1, "number", field.TYPE_UINT32), (2, "color", field.TYPE_UINT32)],
        "Robot": [(1, "identity", "Identity"), (2, "pos", "Vec")],
        "Frame": [(2, "timestamp", field.TYPE_DOUBLE), (4, "robots", "Robot")],
        "Packet": [
            (1, "uuid", field.TYPE_STRING),
            (2, "source", field.TYPE_STRING),
            (3, "frame", "Frame"),
        ],
    }.items():
        msg = desc.message_type.add(name=name)
        for num, key, kind in fields:
            f = msg.field.add(name=key, number=num)
            f.label = field.LABEL_REPEATED if key == "robots" else field.LABEL_REQUIRED
            if isinstance(kind, str):
                f.type, f.type_name = field.TYPE_MESSAGE, "." + kind
            else:
                f.type = kind
    pool = descriptor_pool.DescriptorPool()
    pool.Add(desc)
    return message_factory.GetMessageClass(pool.FindMessageTypeByName("Packet"))


def fetch(name, digest, download):
    path = ROOT / (name + ".part")
    if not path.exists() and download:
        with urllib.request.urlopen(BASE + name + ".log.gz&dl=1", timeout=90) as response:
            data = response.read(PREFIX)
    else:
        data = path.read_bytes()
    if len(data) != PREFIX or hashlib.sha256(data).hexdigest() != digest:
        raise ValueError(f"Prefix mismatch for {name}")
    if not path.exists():
        path.write_bytes(data)
    return path


def frames(path, stop=195):
    packet = tracker_type()
    origin = None
    with gzip.open(path, "rb") as stream:
        if stream.read(16) != b"SSL_LOG_FILE\x00\x00\x00\x01":
            raise ValueError("Expected SSL log v1")
        while True:
            stamp, kind, length = struct.unpack(">qii", stream.read(16))
            if origin is None:
                origin = stamp
            received = (stamp - origin) / 1e9
            if received > stop:
                break
            if not 0 <= length <= 2**20:
                raise ValueError("Unexpected message length")
            data = stream.read(length)
            if kind != 5:
                continue
            rec = packet.FromString(data)
            if rec.source not in SOURCES or not rec.HasField("frame"):
                continue
            if not rec.IsInitialized() or not math.isfinite(rec.frame.timestamp):
                raise ValueError("Malformed tracker message")
            yield received, origin / 1e9, rec


def convert(path, game, stop=195):
    offsets, ids, residuals = defaultdict(list), defaultdict(set), defaultdict(list)
    bias, files, outputs, counts, repeated = {}, {}, {}, defaultdict(int), defaultdict(int)
    seen = {src: set() for src in SOURCES}
    try:
        for src in SOURCES:
            dest = ROOT / f"ssl-{game}-{src}.csv"
            files[src] = dest.open("w", encoding="utf8", newline="")
            outputs[src] = csv.writer(files[src], lineterminator="\n")
            outputs[src].writerow(["time", "robot_id", "x", "y"])
        for received, origin, rec in frames(path, stop):
            src = rec.source
            ids[src].add(rec.uuid)
            lag = received - (rec.frame.timestamp - origin)
            if received < 10:
                offsets[src].append(lag)
                continue
            if src not in bias:
                bias[src] = statistics.median(offsets[src])
            residuals[src].append(abs(lag - bias[src]))
            # Keep samples on the common receiver-relative time axis, with 1 s tail padding.
            t = round((rec.frame.timestamp - origin) + bias[src], 6)
            if t > 191:
                continue
            # The first publication wins. Later packets may revise the same frame.
            if t in seen[src]:
                repeated[src] += 1
                continue
            seen[src].add(t)
            for robot in rec.frame.robots:
                team = {1: "Y", 2: "B"}[robot.identity.color]
                outputs[src].writerow(
                    [t, team + str(robot.identity.number), robot.pos.x, robot.pos.y]
                )
                counts[src] += 1
    finally:
        for f in files.values():
            f.close()
    if any(len(ids[src]) != 1 or not counts[src] for src in SOURCES):
        raise ValueError("Expected one active stream per source")
    return {
        src: {
            "rows": counts[src],
            "calibration_frames": len(offsets[src]),
            "receiver_minus_native_s": round(bias[src], 6),
            "residual_p95_ms": round(statistics.quantiles(residuals[src], n=100)[94] * 1000, 3),
            "duplicate_frames": repeated[src],
        }
        for src in SOURCES
    }


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--download", action="store_true")
    args = parser.parse_args()
    ROOT.mkdir(exist_ok=True)
    records = []
    for game, (name, digest) in enumerate(GAMES.items(), 1):
        info = convert(fetch(name, digest, args.download), game)
        print(name, info)
        records.append({"game": game, "name": name, "prefix_sha256": digest, "sources": info})
    dest = Path("results/transfer")
    dest.mkdir(exist_ok=True, parents=True)
    (dest / "ingest.json").write_text(json.dumps(records, indent=2) + "\n", newline="\n")
    # A local, optional two-stream example. Neither the prefix nor the CSVs ship in Git.
    paths = [ROOT / f"ssl-3-{src}.csv" for src in SOURCES]
    inputs = [{"name": path.name, "text": path.read_text(encoding="utf8")} for path in paths]
    (ROOT / "ssl.js").write_text(
        "window.sslData=" + json.dumps(inputs, separators=(",", ":")) + ";\n",
        encoding="utf8",
        newline="\n",
    )


if __name__ == "__main__":
    main()
