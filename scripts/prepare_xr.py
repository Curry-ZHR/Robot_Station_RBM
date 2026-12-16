"""Extract the verified PC Service/Unity payload without running package hooks."""
import argparse
import hashlib
import os
from pathlib import Path
import subprocess
import tempfile

SHA = "61961067eb4b41f81ed7cae35f4690dbb0ddfefb329a12b24e0b90ebc46ada91"


def extract(sonic, package):
    external = sonic.resolve() / "external_dependencies"
    if not external.is_dir() or external.is_symlink():
        raise ValueError("Missing SONIC external_dependencies directory")
    target = external / "XRoboToolkit-PC-Service-runtime"
    if target.exists() or target.is_symlink():
        raise ValueError(f"Refusing to replace {target}. Use run_xrobotoolkit.sh check.")
    hasher = hashlib.sha256()
    with package.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            hasher.update(chunk)
        if hasher.hexdigest() != SHA:
            raise ValueError("PC Service checksum mismatch. Expected Ubuntu 22.04 amd64 v1.0.0.")
        stream.seek(0)
        stage = Path(tempfile.mkdtemp(prefix=".xr-", dir=external))
        subprocess.run(["dpkg-deb", "--extract", "-", str(stage)], stdin=stream, check=True)
    root = stage / "opt/apps/roboticsservice"
    for name in ("RoboticsServiceProcess", "SDKDemo/RobotUnityDemo/RobotLinuxDemo.x86_64"):
        if not os.access(root / name, os.X_OK):
            raise ValueError("Missing executable: " + name)
    root.rename(target)
    for folder in (stage/"opt/apps", stage/"opt", stage):
        if not any(folder.iterdir()):
            folder.rmdir()
    print(f"Extracted {target}. No system installation or service start.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("sonic", type=Path)
    parser.add_argument("package", type=Path)
    args = parser.parse_args()
    try:
        extract(args.sonic, args.package)
    except (OSError, ValueError, subprocess.CalledProcessError) as exc:
        parser.error(str(exc))
