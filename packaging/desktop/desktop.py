"""Local desktop entry point. No control runtime, data directory or external network."""
from __future__ import annotations

import argparse
import json
import mimetypes
from pathlib import Path
import platform
import shutil
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parent
STATIC = ROOT / "developer/apps/static"
VERSION = (ROOT / "VERSION").read_text().strip()
SERVICE = "robot-station-desktop"


def diagnostics():
    assets = STATIC / "assets"
    joints = json.loads((assets / "g1/profile.json").read_text())["body_joints"]
    videos = ("head", "left_wrist", "right_wrist")
    return {
        "ok": True, "service": SERVICE, "version": VERSION, "control": False,
        "os": platform.freedesktop_os_release().get("PRETTY_NAME", "Linux"),
        "arch": platform.machine(), "python": platform.python_version(),
        "disk_gib": round(shutil.disk_usage(ROOT).free / 2**30, 1),
        "joints": len(joints), "meshes": len(list((assets / "g1/meshes").glob("*.STL"))),
        "videos": sum((assets / f"preview/{name}.mp4").is_file() for name in videos),
    }


class Desktop(BaseHTTPRequestHandler):
    def end_headers(self):
        self.send_header("Cache-Control", "no-cache")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Cross-Origin-Resource-Policy", "same-origin")
        self.send_header("Content-Security-Policy", "default-src 'self'; connect-src 'self'; "
                         "frame-ancestors 'none'; object-src 'none'; base-uri 'none'; "
                         "script-src 'self' 'unsafe-inline'; style-src 'self' 'unsafe-inline'; "
                         "media-src 'self' blob:; img-src 'self' data: blob:")
        super().end_headers()

    def do_POST(self):
        self.send_error(405, "Desktop is read-only")

    def do_GET(self):
        port = self.server.server_port
        if self.headers.get("Host") not in {f"127.0.0.1:{port}", f"localhost:{port}"}:
            return self.send_error(403)
        path = urlsplit(self.path).path
        if path == "/healthz":
            data = json.dumps(diagnostics()).encode()
            mime = "application/json"
        else:
            if path in ("/", "/desktop.js", "/desktop.css", "/icon.svg", "/console.js"):
                target = ROOT / "web" / (path[1:] or "index.html")
            else:
                target = (STATIC / path.lstrip("/")).resolve()
                if not target.is_relative_to(STATIC) or not target.is_file():
                    return self.send_error(404)
            data = target.read_bytes()
            mime = {".js": "text/javascript", ".mp4": "video/mp4", ".svg": "image/svg+xml",
                    ".css": "text/css"}.get(target.suffix, mimetypes.guess_type(target.name)[0])
        self.send_response(200)
        self.send_header("Content-Type", mime or "application/octet-stream")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(data)

    do_HEAD = do_GET


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, default=18081)
    args = parser.parse_args()
    with ThreadingHTTPServer(("127.0.0.1", args.port), Desktop) as server:
        print(f"Robot Station Desktop {VERSION} http://127.0.0.1:{server.server_port}/", flush=True)
        server.serve_forever()
