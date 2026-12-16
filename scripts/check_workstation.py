"""Static deployment checks. No device discovery, model execution or service changes."""
import argparse
import json
import os
from pathlib import Path
import platform
import shutil
import subprocess
import sys

sys.dont_write_bytecode = True
from prepare_sonic import plan, digest

ROOT = Path(__file__).resolve().parents[1]
GROOT_REV = "51d4c89f72fda44cbf77285c6a8114b52676b8a1"
MODELS = {
    "policy/release/model_decoder.onnx": "c7241a123eaa36b5d64bad19540efde93cac1ad443bd4572fd12ca99898118ed",
    "policy/release/model_encoder.onnx": "013ab0287236aa2721e13f1e936d699db982302d0de0bfcdae76d5c3245362d3",
    "policy/release/observation_config.yaml": "466d05947c78af6c76388adfb86e3a2a77b2a1d921a64883ed3d085ebf58de1b",
    "planner/target_vel/V2/planner_sonic.onnx": "39b553e197f62f077975ba38512bc04781a3fc37c2af7c6756e04629f760edea",
}


def command(args):
    result = subprocess.run(args, capture_output=True, text=True, timeout=12, check=True)
    return result.stdout.strip()


def modules(python, names, extra=None):
    # Locate top-level modules without importing native libraries or opening a device.
    script = """import importlib.util, sys
sys.path[:0] = sys.argv[2:]
print(' '.join(x for x in sys.argv[1].split() if importlib.util.find_spec(x) is None))"""
    missing = command([python, "-IB", "-c", script, names, *(extra or [])])
    if missing:
        raise ValueError("missing modules: " + missing)
    return True


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--profile", choices=("web", "sonic", "data", "rtc", "all"), default="web")
    parser.add_argument("--sonic", type=Path, default=os.getenv("SONIC_REPO_ROOT", ROOT.parent/"sonic_deploy"))
    args = parser.parse_args()
    sonic = args.sonic.resolve()
    app = ROOT / "apps"
    deploy = sonic / "gear_sonic_deploy"
    failures = []

    def check(label, test, hint):
        try:
            if test():
                print("[OK]", label)
                return
        except (OSError, subprocess.SubprocessError, ValueError, KeyError) as exc:
            label += " (" + str(exc)[:220] + ")"
        failures.append(label)
        print("[MISSING]", label, "→", hint)

    check("G1 web assets", lambda: len(json.loads((app/"static/assets/g1/profile.json").read_text())["body_joints"]) == 29
          and len(list((app/"static/assets/g1/meshes").glob("*.STL"))) >= 29
          and all((app/f"static/assets/preview/{view}.mp4").is_file() for view in ("head", "left_wrist", "right_wrist"))
          and all((app/"static"/file).is_file() for file in ("index.html", "console.js", "vendor/three.module.js")),
          "Check the Robot Station checkout")
    if args.profile != "web":
        check("Linux amd64", lambda: platform.system() == "Linux" and platform.machine() == "x86_64", "Ubuntu 22.04 amd64")
        check("Python >= 3.10", lambda: sys.version_info >= (3, 10), "docs/workstation.md §1")
        check("SONIC source and seven integrations", lambda: not plan(sonic), "scripts/prepare_sonic.py (§2)")
        check("Git LFS assets", lambda: all((sonic/path).stat().st_size > 1024 for path in (
            "gear_sonic_deploy/g1/meshes/head_link.STL", "gear_sonic/data/assets/robot_description/meshes/g1/head_link.STL",
            "gear_sonic_deploy/thirdparty/unitree_sdk2/lib/x86_64/libunitree_sdk2.a",
            "external_dependencies/unitree_sdk2_python/unitree_sdk2py/utils/lib/crc_amd64.so")), "git lfs pull (§2)")
        check("Teleop environment", lambda: modules(sonic/".venv_teleop/bin/python",
              "gear_sonic xrobotoolkit_sdk unitree_sdk2py cyclonedds numpy torch cv2 zmq msgpack msgpack_numpy mujoco pinocchio tyro"),
              "scripts/install_teleop.sh (§3)")
    if args.profile in ("sonic", "rtc", "all"):
        for name, expected in MODELS.items():
            check(name, lambda: digest((deploy / name).read_bytes()) == expected, "Check default SONIC release (§4)")
    if args.profile in ("sonic", "all"):
        trt = Path(os.getenv("SONIC_TENSORRT_ROOT") or os.getenv("TensorRT_ROOT") or Path.home()/"TensorRT")
        check("TensorRT headers + library", lambda: (trt/"include/NvInfer.h").is_file() and (trt/"lib/libnvinfer.so").exists(), "§4")
        check("SONIC Docker image", lambda: bool(command(["docker","image","inspect","--format","{{.Id}}","g1-deploy-dev:latest"])), "§4")
        check("Controller executable", lambda: os.access(deploy/"target/release/g1_deploy_onnx_ref", os.X_OK), "§4 build")
        check("PC Service + Unity native libraries", lambda: bool(command(["bash",sonic/"run_xrobotoolkit.sh","check"])), "§3")
    if args.profile in ("data", "all"):
        check("Recording", lambda: modules(app/".venv_collection/bin/python","lerobot gear_sonic av torch pyarrow"), "scripts/install_collection.sh")
        check("Conversion", lambda: modules(app/".venv_conversion/bin/python","h5py numpy pyarrow"), "scripts/install_conversion.sh")
        check("Video utilities", lambda: all(shutil.which(x) for x in ("ffmpeg","ffprobe")), "§1")
        check("Camera bridge", lambda: modules(app/".venv_ros2_camera/bin/python","zmq cv2 msgpack msgpack_numpy")
              and all(any(Path("/opt/ros/humble").glob(f"**/{m}/__init__.py")) for m in ("rclpy","sensor_msgs","cv_bridge")),
              "scripts/install_ros2_camera.sh (§6)")
    if args.profile in ("rtc", "all"):
        groot = Path(os.getenv("GROOT_ROOT", sonic.parent/"Isaac-GR00T"))
        rtc = app/".runtime/rtc"
        check("Isaac-GR00T revision", lambda: command(["git","-C",groot,"rev-parse","HEAD"]) == GROOT_REV, "§7")
        check("RTC environment", lambda: modules(groot/".venv/bin/python", "onnxruntime mujoco zmq cv2 pyarrow gr00t", [rtc/"deps", groot]), "apps/setup_rtc.sh")
        check("RTC mapping", lambda: [len(x) for x in json.loads((rtc/"parameters.json").read_text())] == [29]*4, "apps/setup_rtc.sh")
    print(f"{args.profile}: {len(failures)} failed. Static checks only. No device, model or live inference validation.")
    return int(bool(failures))


if __name__ == "__main__":
    sys.exit(main())
