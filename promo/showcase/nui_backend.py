#!/usr/bin/env python3
"""
HTTP front for nui_bridge.lua.

Stands where FiveM's CEF host stands: it receives the NUI's real fetch() calls
and hands them to the generated server.lua. It adds no logic of its own beyond
unpacking the JSON body into the bridge's argv.

  python3 promo/showcase/nui_backend.py [port]
"""
import json
import subprocess
import sys
from http.server import BaseHTTPRequestHandler, HTTPServer

ROOT = "/home/user/rpforge"
# Which body fields each endpoint forwards, in the order client.lua passes them.
ARGS = {
    "searchCitizens": ["query"],
    "searchVehicle": ["plate"],
    "createReport": ["title", "description", "involved", "charges"],
    "serveWarrant": ["id"],
    "listReports": [],
    "listWarrants": [],
    "close": [],
}


class Handler(BaseHTTPRequestHandler):
    def do_POST(self):
        endpoint = self.path.strip("/")
        if endpoint not in ARGS:
            self.send_error(404)
            return
        raw = self.rfile.read(int(self.headers.get("Content-Length") or 0))
        body = json.loads(raw or b"{}")
        src = str(body.get("__src", 1))  # which officer is at the terminal
        argv = [str(body.get(k, "")) for k in ARGS[endpoint]]

        out = subprocess.run(
            ["lua5.4", f"{ROOT}/promo/showcase/nui_bridge.lua", src, endpoint, *argv],
            capture_output=True, text=True, env={"RPFORGE_ROOT": ROOT, "PATH": "/usr/bin:/bin"},
        )
        if out.returncode != 0:
            sys.stderr.write(out.stderr)
            self.send_error(500)
            return

        payload = out.stdout.encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)

    def log_message(self, *a):
        pass


if __name__ == "__main__":
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 8799
    HTTPServer(("127.0.0.1", port), Handler).serve_forever()
