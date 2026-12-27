import argparse
import json

from .dispatch import POLICIES
from .language import QwenRouter, parse, rules
from .server import serve
from .simulation import manifest
from .tools import invoke, replay


def main():
    parser = argparse.ArgumentParser(description="AislePilot warehouse replay lab")
    parser.add_argument("action", choices=["serve", "run", "ask", "compare", "diagnose", "recover"])
    parser.add_argument("request", nargs="?")
    parser.add_argument("--seed", type=int, default=1000)
    parser.add_argument("--mode", choices=["clear", "closure", "outage", "mixed"], default="mixed")
    parser.add_argument("--policy", choices=POLICIES, default="rollout")
    parser.add_argument("--tick", type=int, default=12)
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--open", action="store_true", help="Open dashboard in the default browser")
    parser.add_argument("--model", help="Local Qwen3-0.6B folder")
    parser.add_argument("--trace", action="store_true", help="Emit full replay for run")
    args = parser.parse_args()
    try:
        router = QwenRouter(args.model) if args.model else rules
        if args.action == "serve":
            serve(args.port, router, open_browser=args.open)
            return
        if args.action == "run":
            result = replay(manifest(args.seed, args.mode), args.policy)
            if not args.trace:
                result = result["summary"]
        else:
            if args.action in ("diagnose", "ask", "recover") and not args.request:
                parser.error("Specify an order ID or request")
            call = {"tool": args.action}
            if args.action == "ask":
                call = parse(args.request, router)
            if args.action in ("diagnose", "recover"):
                call["order"] = args.request
            result = {
                "call": call,
                "result": invoke(call, args.seed, args.mode, args.policy, args.tick),
            }
    except ValueError as e:
        parser.error(str(e))
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
