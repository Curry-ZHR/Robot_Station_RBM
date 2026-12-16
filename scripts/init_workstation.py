"""Create first-use camera configuration without opening a network connection."""
import argparse
import ipaddress
import json
import re
from pathlib import Path
import sys

sys.dont_write_bytecode = True
APP = Path(__file__).resolve().parents[1] / "apps"
sys.path.insert(0, str(APP))
from console_driver import SystemDriver
from console_support import ConsoleError


def initialize(app, interface, address, port):
    directory = app / ".runtime/console"
    if directory.exists() and any(directory.iterdir()):
        raise ValueError("Existing console state. Use Connections in the UI instead of overwriting it.")
    if not re.fullmatch(r"[A-Za-z0-9_.:-]{1,15}", interface) or interface == "lo":
        raise ValueError("Invalid G1 interface")
    if not 1 <= port <= 65535:
        raise ValueError("Invalid camera port")
    document = json.loads((app / "console-runtime.example.json").read_text())
    source = ipaddress.IPv4Address(address)
    if not any(source in ipaddress.ip_network(net) for net in ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16", "127.0.0.0/8")):
        raise ValueError("Use a private LAN or loopback address")
    real = document["real"]
    real["interface"] = interface
    real["g1_zmq_ros2"]["endpoint"] = f"tcp://{source}:{port}"
    for mode in ("sim", "real"):
        document[mode]["pico_calibration_confirmed"] = False
    # Use the same validation as the web API. The initial supervisor stays passive.
    driver = SystemDriver(app.parent, directory, app)
    for mode in ("sim", "real"):
        driver.config(mode, document=document)
    (directory / "readonly-paused").touch(exist_ok=False)
    with driver.config_path.open("x") as handle:
        json.dump(document, handle, indent=2)
    return driver.config_path


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--interface", required=True, help="G1 wired network interface")
    p.add_argument("--camera-ip", required=True)
    p.add_argument("--camera-port", type=int, default=15555)
    args = p.parse_args()
    try:
        if args.interface == "lo" or args.interface not in {x.name for x in Path("/sys/class/net").iterdir()}:
            raise ValueError("Choose an existing non-loopback NIC from ip -br link")
        print("Created:", initialize(APP, args.interface, args.camera_ip, args.camera_port))
        print("No service started. Automatic readers paused until explicit connection.")
    except (OSError, ValueError, ConsoleError) as exc:
        p.error(str(exc))
