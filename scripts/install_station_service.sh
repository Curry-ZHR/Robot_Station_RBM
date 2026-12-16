#!/usr/bin/env bash
set -euo pipefail
STATION_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
SONIC_ROOT="${SONIC_REPO_ROOT:-$(dirname "$STATION_ROOT")/sonic_deploy}"
PYTHON="$SONIC_ROOT/.venv_teleop/bin/python"
[[ -x "$PYTHON" && -f "$STATION_ROOT/apps/station_supervisor.py" ]] || { echo '缺少工作台或 SONIC Python 环境。' >&2; exit 1; }
target="$HOME/.config/systemd/user/robot-station.service"
python3 - "$target" "$STATION_ROOT" "$SONIC_ROOT" "${1:-}" <<'PYUNIT'
from pathlib import Path
import ipaddress
import os
import sys

target, root, sonic, option = sys.argv[1:]
if option not in ("", "--print", "--replace"):
    sys.exit("Usage: install_station_service.sh [--print | --replace]")
sonic = str(Path(sonic).resolve())
groot = str(Path(os.environ.get("GROOT_ROOT", Path(sonic).parent/"Isaac-GR00T")).resolve())
trt = str(Path(os.environ.get("SONIC_TENSORRT_ROOT") or os.environ.get("TensorRT_ROOT") or Path.home()/"TensorRT").absolute())
public = ipaddress.IPv4Address(os.environ.get("ROBOT_STATION_PUBLIC_HOST", "127.0.0.1"))
if public != ipaddress.IPv4Address("127.0.0.1") and not any(public in ipaddress.ip_network(n)
        for n in ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16")):
    sys.exit("Choose 127.0.0.1 or a private LAN IPv4 address.")
host = "127.0.0.1" if public.is_loopback else "0.0.0.0"
for value in (root, sonic, groot, trt):
    if any(ch in value for ch in ('\n', '\r', '"', '\\', '$', '%', ':', ',')):
        sys.exit("Choose simple absolute paths without shell/systemd or mount delimiters.")
unit = f"""[Unit]
Description=G1 Robot Station workbench (no robot motion on boot)
After=network.target
StartLimitIntervalSec=120
StartLimitBurst=10

[Service]
Type=simple
WorkingDirectory={root}
ExecStart="{sonic}/.venv_teleop/bin/python" -u "{root}/apps/station_supervisor.py" --sonic-root "{sonic}" --host {host} --port 9999
Environment=ROBOT_STATION_PUBLIC_HOST={public}
Environment="GROOT_ROOT={groot}"
Environment="SONIC_TENSORRT_ROOT={trt}"
Restart=on-failure
RestartSec=5
KillMode=mixed
TimeoutStopSec=120
UMask=0077

[Install]
WantedBy=default.target
"""
if option == "--print":
    print(unit, end="")
else:
    path = Path(target)
    if path.is_symlink():
        sys.exit("Refusing to replace a linked unit.")
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists() and path.read_text() != unit:
        if option != "--replace":
            sys.exit("Existing unit differs. Review --print and use --replace only after checking custom settings.")
        import tempfile
        with tempfile.NamedTemporaryFile(dir=path.parent, prefix=".station-backup-",delete=False) as backup:
            backup.write(path.read_bytes())
            print("Saved original unit:", backup.name)
    path.write_text(unit)
PYUNIT
if [[ "${1:-}" = --print ]]; then exit 0; fi
systemctl --user daemon-reload
systemctl --user enable robot-station.service
if [[ "$(loginctl show-user "$(id -un)" -p Linger --value)" != yes ]]; then
  echo '开机前台登录前启动服务需要启用用户驻留。'
  sudo loginctl enable-linger "$(id -un)"
fi
printf '%s\n' '自启动已配置。运行 ./run.sh 启动。'
