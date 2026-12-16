"""Apply Robot Station's reviewed integration to a pinned SONIC source tree.

Only known source files are changed. No package installs, network, devices or services.
"""
import argparse
import hashlib
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
from datetime import datetime, timezone

SOURCE = Path(__file__).resolve().parents[1] / "integrations/sonic"
sys.path.insert(0, str(SOURCE))
from install_controller_input import OFFICIAL, TRACKED, bind_patch, tracking_patch

REV = "4141c34280abb67c82e115342a8720f4a83d750d"
SIM = "gear_sonic/scripts/run_sim_loop.py"
TRT = "gear_sonic_deploy/cmake/FindTensorRT.cmake"
MANAGER = "gear_sonic/scripts/pico_manager_thread_server.py"
PATCHES = {
    MANAGER: (OFFICIAL, TRACKED),
    SIM: ("6e79b61d43e94b81997a417f175971c3cb1d35bc2f361fb6d5f29ece27c3a40b",
          "3c03ae085a0ea0dc73d5dc539e5aca5dd55f7b14c79f05e64b3e5c9bb1aceeed"),
    TRT: ("93263aafe228c0fb0861c1b2df682d0c622e7fbb0baa94c8d328846a1f1f05c1",
          "13f9ad6aa200124629d61622816b998a1fb3919133717b5984ebd90a4eb72eb9"),
}
ADDITIONS = ("gear_sonic/utils/teleop/xrobotoolkit_runtime.py",
             "gear_sonic/utils/teleop/station_tracking.py",
             "gear_sonic_deploy/docker/sonic-runtime.sh", "run_xrobotoolkit.sh")


def digest(data):
    return hashlib.sha256(data).hexdigest()


def transform(name, text):
    if name == MANAGER:
        from install_controller_input import project_runtime
        return tracking_patch(bind_patch(project_runtime(text)))
    if name == SIM:
        return text.replace("SimulatorFactory, init_channel", "SimulatorFactory").replace(
            "init_channel(config=self.config)", "# BaseSimulator initializes DDS once before creating its bridge.")
    return text.replace("# - trt::nvparsers\n", "").replace("nvonnxparser nvparsers)", "nvonnxparser)").replace(
        "ENV TensorRT_ROOT\n  )", "ENV TensorRT_ROOT\n    PATH_SUFFIXES lib lib64\n  )").rstrip() + "\n"


def plan(root):
    rev = subprocess.check_output(["git", "-C", str(root), "rev-parse", "HEAD"], text=True).strip()
    if rev != REV:
        raise ValueError(f"Expected SONIC {REV}, found {rev}. Use a separate checkout.")
    changes = {}
    for name in (*PATCHES, *ADDITIONS):
        path = root / name
        if path.resolve() != path or not path.parent.is_dir():
            raise ValueError(f"Missing directory or unsupported symlink: {path}")
        old = path.read_bytes() if path.exists() else None
        if name in PATCHES:
            before, after = PATCHES[name]
            if old is not None and digest(old) == after:
                continue
            if old is None or digest(old) != before:
                raise ValueError(f"Unrecognized local change: {path}")
            new = transform(name, old.decode()).encode()
            if digest(new) != after:
                raise ValueError(f"Patched result did not match reviewed source: {name}")
        else:
            new = (SOURCE / path.name).read_bytes()
            if old is not None and old != new:
                raise ValueError(f"Refusing to overwrite {path}")
            if old == new and (not name.endswith(".sh") or os.access(path, os.X_OK)):
                continue
        if name.endswith(".py"):
            compile(new, str(path), "exec")
        changes[path] = (old, new)
    return changes


def prepare(root, check=False):
    root = root.resolve()
    changes = plan(root)
    for path in changes:
        print("Pending:", path.relative_to(root))
    if not changes:
        print("SONIC integration matches the reviewed version.")
        return 0
    if check:
        return 1
    backup = root / ".local-backups" / ("robot-station-" + datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S-%f"))
    if backup.resolve() != backup:
        raise ValueError("Backup directory is a symlink")
    backup.mkdir(parents=True, exist_ok=False)
    print("Original files:", backup)
    for path, (old, new) in changes.items():
        if old is not None:
            copy = backup / path.relative_to(root)
            copy.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(path, copy)
        with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as tmp:
            tmp.write(new)
        os.chmod(tmp.name, 0o755 if path.suffix == ".sh" else (path.stat().st_mode & 0o777 if old is not None else 0o644))
        if path.resolve() != path or (path.read_bytes() if path.exists() else None) != old:
            raise ValueError(f"Target changed during installation: {path}")
        os.replace(tmp.name, path)
    return prepare(root, True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("sonic", type=Path)
    parser.add_argument("--check", action="store_true", help="Read-only; exit 1 if changes are needed")
    args = parser.parse_args()
    try:
        sys.exit(prepare(args.sonic, args.check))
    except (ValueError, OSError, subprocess.CalledProcessError) as exc:
        sys.exit(f"Cannot prepare SONIC: {exc}")
