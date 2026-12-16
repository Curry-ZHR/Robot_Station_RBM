"""Smoke-test the extracted package with stdlib only and an ephemeral local port."""
import http.client
import json
from pathlib import Path
import re
import subprocess
import sys
import time

root = Path(sys.argv[1])
app = root / "usr/lib/robot-station"
for item in root.rglob("*"):
    assert not item.is_symlink(), item
    assert not item.name.startswith(("._", ".venv", ".env", ".git")), item
    assert item.name not in {".runtime", "outputs", "operation-key", "__pycache__"}, item
    assert item.suffix not in {".onnx", ".engine", ".pem", ".apk", ".key", ".pyc"}, item

proc = subprocess.Popen(["/usr/bin/python3", "-ISB", str(app / "desktop.py"), "--port", "0"],
                        stdout=subprocess.PIPE, text=True)
try:
    line = proc.stdout.readline().strip()
    assert "http://127.0.0.1:" in line, line
    port = int(line.rsplit(":", 1)[1][:-1])

    def request(path, status=200, method="GET", **headers):
        client = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
        client.request(method, path, headers=headers)
        response = client.getresponse()
        data = response.read()
        assert response.status == status, (path, response.status)
        client.close()
        return data

    info = json.loads(request("/healthz"))
    assert info["control"] is False and info["version"] == (app/"VERSION").read_text().strip()
    assert (info["joints"], info["videos"]) == (29, 3) and info["meshes"] > 29
    assert b"preview=1" in request("/")
    js = request("/console.js")
    assert b"preview: true" in js and b"location.assign('/')" in js
    for path in ["/desktop.js", "/desktop.css", "/icon.svg", "/index.html?preview=1",
                 "/assets/g1/profile.json", "/vendor/three.module.js", "/assets/preview/head.mp4"]:
        assert request(path)
    request("/", 403, Host="untrusted.invalid")
    for path in ["/api/v1/console/snapshot", "/../server.py", "/%2e%2e/server.py", "/.env"]:
        request(path, 404)
    request("/api/test", 405, "POST")
    print("Desktop tests passed", info)
finally:
    proc.terminate()
    proc.wait(timeout=5)
