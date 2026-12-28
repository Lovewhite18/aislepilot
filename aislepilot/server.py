"""Local-only replay dashboard. No file serving outside the static asset list."""

import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Lock

from .language import parse, rules
from .simulation import manifest
from .tools import compare, invoke, replay

ROOT = Path(__file__).parent / "static"
ASSETS = {
    "/planner": ("planner.html", "text/html"),
    "/planner.js": ("planner.js", "text/javascript"),
    "/field": ("field.html", "text/html"),
    "/field.css": ("field.css", "text/css"),
    "/field.js": ("field.js", "text/javascript"),
    "/audit.js": ("audit.js", "text/javascript"),
    "/review.js": ("review.js", "text/javascript"),
    "/": ("index.html", "text/html"),
    "/twins": ("twins.html", "text/html"),
    "/twins.js": ("twins.js", "text/javascript"),
    "/twins.css": ("twins.css", "text/css"),
    "/app.js": ("app.js", "text/javascript"),
    "/style.css": ("style.css", "text/css"),
}


def api(body, router=rules):
    if body["action"] == "twins":
        from .evidence import demonstrate

        if type(body["end"]) is not int or body["end"] not in (60, 125):
            raise ValueError("Choose 60 or 125 ticks")
        return demonstrate(body["seed"], body["end"])
    params = {k: body[k] for k in ("seed", "mode", "policy", "edits")}
    shift = manifest(params["seed"], params["mode"], params["edits"])
    if body["action"] == "replay":
        return {
            "trace": replay(shift, params["policy"]),
            "scores": compare(shift),
            "router": "Commands" if router is rules else "Qwen3 · 0.6B",
        }
    if body["action"] == "ask":
        call = parse(body["request"], router)
    elif body["action"] in ("diagnose", "recover"):
        call = {"tool": body["action"], "order": body["order"]}
    else:
        raise ValueError("Unknown action")
    return {"call": call, "result": invoke(call, tick=body["tick"], **params)}


def serve(port=8765, router=rules, open_browser=False, planner=None):
    lock = Lock()

    class Handler(BaseHTTPRequestHandler):
        def send(self, code, data, content="application/json"):
            if isinstance(data, dict):
                data = json.dumps(data).encode()
            self.send_response(code)
            self.send_header("Content-Type", content + "; charset=utf-8")
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header(
                "Content-Security-Policy",
                "default-src 'self'; img-src 'self' data:; style-src 'self' 'unsafe-inline'; "
                "worker-src 'self' blob:; frame-ancestors 'none'",
            )
            self.end_headers()
            self.wfile.write(data)

        def do_GET(self):
            if self.path not in ASSETS:
                return self.send(404, {"error": "Not found"})
            file, mime = ASSETS[self.path]
            self.send(200, (ROOT / file).read_bytes(), mime)

        def do_POST(self):
            if self.path != "/api" or self.headers.get_content_type() != "application/json":
                return self.send(400, {"error": "Expected JSON at /api"})
            if self.headers.get("Host") not in {f"127.0.0.1:{port}", f"localhost:{port}"}:
                return self.send(403, {"error": "Local requests only"})
            try:
                size = int(self.headers.get("Content-Length", 0))
                if not 0 < size <= 8192:
                    raise ValueError("Invalid request size")
                body = json.loads(self.rfile.read(size))
                with lock:
                    if isinstance(body, dict) and body.get("action") == "investigate":
                        if planner is None:
                            if body.get("list") is True:
                                return self.send(200, {"files": [], "available": False})
                            raise ValueError("请用 Start Planner.cmd 启动本地规划器。")
                        result = planner(body)
                    else:
                        result = api(body, router)
            except (OSError, RuntimeError):
                return self.send(
                    503, {"error": "Local inference unavailable. Check the model and log files."}
                )
            except (TypeError, ValueError, KeyError, RecursionError) as e:
                return self.send(
                    400, {"error": str(e) if isinstance(e, ValueError) else "Invalid request"}
                )
            self.send(200, result)

    with ThreadingHTTPServer(("127.0.0.1", port), Handler) as httpd:
        url = f"http://127.0.0.1:{port}" + ("/planner" if planner else "/")
        print(f"AislePilot at {url}", flush=True)
        if open_browser:
            import webbrowser

            webbrowser.open_new_tab(url)
        try:
            httpd.serve_forever()
        except KeyboardInterrupt:
            pass
