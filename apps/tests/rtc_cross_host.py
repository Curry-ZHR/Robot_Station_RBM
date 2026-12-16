"""Run on a second machine with an existing SSH connection to an isolated test workstation."""
import argparse
import ipaddress
import json
import os
from pathlib import Path
import secrets
import shlex
import subprocess
import sys

parser=argparse.ArgumentParser(description=__doc__)
parser.add_argument("peer_ip",type=ipaddress.IPv4Address,help="This machine's private, reachable IPv4")
parser.add_argument("ssh_target",help="Existing SSH alias or user@workstation")
parser.add_argument("apps",help="Absolute Robot Station apps directory on workstation")
parser.add_argument("--sonic",required=True)
parser.add_argument("--groot",required=True)
args=parser.parse_args()
ip=str(args.peer_ip)
if any((args.peer_ip.is_unspecified,args.peer_ip.is_multicast,args.peer_ip.is_loopback,
        args.peer_ip.is_link_local,args.peer_ip.is_global,args.ssh_target.startswith("-"))):
    parser.error("Choose a trusted private interface and existing SSH destination")
token=secrets.token_hex(24)+"\n"
script=Path(__file__).with_name("rtc_peer.py")
with subprocess.Popen([sys.executable,"-B",str(script),ip],stdin=subprocess.PIPE,
                      stdout=subprocess.PIPE,text=True) as peer:
    try:
        peer.stdin.write(token)
        peer.stdin.flush()
        port=int(peer.stdout.readline())
        command=f"""set -eu
cd {shlex.quote(args.apps)}
export SONIC={shlex.quote(args.sonic)} GROOT={shlex.quote(args.groot)}
export PYTHONPATH="$PWD:$PWD/tests:$PWD/.runtime/rtc/deps:$SONIC:$GROOT"
export CUDA_VISIBLE_DEVICES="" OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1
export NO_ALBUMENTATIONS_UPDATE=1 HF_HUB_OFFLINE=1 PYTHONDONTWRITEBYTECODE=1
"$GROOT/.venv/bin/python" tests/rtc_e2e.py remote {ip} {port}"""
        ssh=["ssh","-o","BatchMode=yes","-o","StrictHostKeyChecking=yes"]
        if os.getenv("RS_SOCK"):
            ssh.extend(["-S",os.environ["RS_SOCK"]])
        result=subprocess.run([*ssh,args.ssh_target,command],input=token,text=True,
                              stdout=subprocess.PIPE,timeout=75)
        print(result.stdout.splitlines()[0] if result.stdout else "No test report")
        result.check_returncode()
        receipt=json.loads(peer.stdout.readline())
        ids=json.loads(result.stdout.splitlines()[-1])["ids"]
        assert receipt["ids"]==ids and len(set(ids))==12
        print("Verified 12 matching request IDs on both machines")
    finally:
        if peer.poll() is None:
            peer.terminate()
