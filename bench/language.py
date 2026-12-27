"""Small bilingual smoke suite. Score the whole tool call, including arguments."""

import json
import sys
from pathlib import Path
from time import perf_counter

from aislepilot.language import QwenRouter, parse, rules


def main(path):
    cases = json.loads(Path("bench/language.json").read_text(encoding="utf-8"))
    model = QwenRouter(path)
    results = {}
    for name, router in [("keywords", rules), ("Qwen3-0.6B", model)]:
        rows = []
        for request, tool, *args in cases:
            expected = {"tool": tool}
            if args:
                expected.update(target=args[0], duration=args[1])
            start = perf_counter()
            call = parse(request, router)
            ms = round(1000 * (perf_counter() - start), 2)
            rows.append(
                {
                    "request": request,
                    "expected": expected,
                    "actual": call,
                    "correct": call == expected,
                    "ms": ms,
                }
            )
        results[name] = rows
        print(name, sum(row["correct"] for row in rows), "/", len(rows))
    Path("results/language.json").write_text(
        json.dumps(results, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )


if __name__ == "__main__":
    main(sys.argv[1])
