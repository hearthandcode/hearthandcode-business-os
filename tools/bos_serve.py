#!/usr/bin/env python3
"""bos_serve.py — the public desk server: /api/v1 (bos_api) + the static surface.

    python3 tools/bos_serve.py [--host 127.0.0.1] [--port 5292] [--static surface/dist]

Loopback only. Serves the /api/v1 read routes from tools/bos_api.py over
schema bos, and the built surface in surface/dist (build it with
`cd surface && bun install && bun build ./src/main.jsx --outdir ./dist`).
"""

from __future__ import annotations

import argparse
import json
import mimetypes
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

import bos_api
import bos_config

ROOT = Path(__file__).resolve().parent.parent


def starter_state() -> dict:
    """The starter desk state — an empty, shaped overview (no business data layer in the public distribution)."""
    from datetime import datetime, timezone
    now = datetime.now(timezone.utc).replace(microsecond=0).isoformat()
    zero = {"income": 0, "expenses": 0, "net": 0}
    return {
        "ok": True, "generated": now, "month": now[:7],
        "money": {"month": dict(zero), "all_time": dict(zero), "transactions": []},
        "hours": {"month": 0, "all_time": 0, "line": 80, "remaining_this_month": 80,
                  "over_line": False, "entries": []},
        "budget": {"categories": []}, "projects": [],
        "registry": {"statuses": ["candidate", "ready", "active", "blocked", "done", "parked"],
                     "stages": ["R0", "R1", "R2", "R3", "R4", "R5"], "updated": None},
        "ledger": {"stance": None, "offers": [], "pricing": None, "open_questions": [],
                   "next_actions": [], "funding_routes": [], "decisions": []},
        "threads": [], "proposals": [], "runs": [], "roster": [], "signals": [], "risks": [],
        "spandala": {"nodes": None, "edges": None, "tensions": None}, "problems": [],
    }


class Handler(BaseHTTPRequestHandler):
    server_version = "hcc-bos-serve/0.1"
    static_dir = ROOT / "surface" / "dist"

    def log_message(self, *args):
        pass

    def _json(self, code: int, obj):
        body = json.dumps(obj, ensure_ascii=False, default=str).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _serve(self, path: Path):
        if not path.resolve().is_relative_to(self.static_dir.resolve()):
            return self._json(403, {"ok": False, "error": "forbidden"})
        if not path.is_file():
            return self._json(404, {"ok": False, "error": "not found"})
        ctype = mimetypes.guess_type(str(path))[0] or "application/octet-stream"
        if path.suffix == ".js":
            ctype = "text/javascript; charset=utf-8"
        body = path.read_bytes()
        self.send_response(200)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        u = urlsplit(self.path)
        p = u.path
        try:
            if p in ("/api/state", "/api/v1/state"):
                return self._json(200, starter_state())
            if p == "/api/v1":
                return self._json(200, {"ok": True, "service": "bos-serve",
                                        "routes": ["/api/v1/health", "/api/v1/modules", "/api/v1/modules/<id>",
                                                   "/api/v1/threads", "/api/v1/risks", "/api/v1/decisions",
                                                   "/api/v1/ledger", "/api/v1/events", "/api/v1/search",
                                                   "/api/v1/freshness", "/api/v1/docs/state",
                                                   "/api/v1/docs/list", "/api/v1/docs/search", "/api/v1/docs/doc"]})
            if p.startswith("/api/v1/"):
                code, obj = bos_api.get(p, parse_qs(u.query))
                return self._json(code, obj)
            rel = p.lstrip("/") or "index.html"
            if rel.startswith("business/"):
                rel = rel[len("business/"):]
            cand = self.static_dir / rel
            if cand.is_file():
                return self._serve(cand)
            if "." not in rel.rsplit("/", 1)[-1] and (self.static_dir / "index.html").is_file():
                return self._serve(self.static_dir / "index.html")
            return self._json(404, {"ok": False, "error": "not found"})
        except Exception as exc:  # no silent failure
            return self._json(500, {"ok": False, "error": f"{type(exc).__name__}: {exc}"})


def main() -> int:
    ap = argparse.ArgumentParser(description="the public desk server: /api/v1 + the static surface (loopback)")
    ap.add_argument("--host", default=bos_config.desk_host())
    ap.add_argument("--port", type=int, default=bos_config.desk_port())
    ap.add_argument("--static", type=Path, default=ROOT / "surface" / "dist")
    args = ap.parse_args()
    Handler.static_dir = args.static
    srv = ThreadingHTTPServer((args.host, args.port), Handler)
    print(f"bos: http://{args.host}:{args.port}/  (api /api/v1, static {args.static})", flush=True)
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
