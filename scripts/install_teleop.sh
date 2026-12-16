#!/usr/bin/env bash
# Fresh x86_64 development checkout only. No hardware or service startup.
set -euo pipefail
station="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
sonic="${SONIC_REPO_ROOT:-$(dirname "$station")/sonic_deploy}"
sdk="${1:?Pass the path to the pinned XRoboToolkit-PC-Service-Pybind checkout}"
[[ "$(uname -sm)" = "Linux x86_64" ]] || { echo 'Requires Ubuntu amd64.' >&2; exit 1; }
[[ "$(git -C "$sdk" rev-parse HEAD)" = 8941e1dbbf4313fe83846f82984eaa8c992690bf ]] || { echo 'Unexpected XR SDK revision.' >&2; exit 1; }
[[ -f "$sdk/pyproject.toml" && -f "$sonic/external_dependencies/unitree_sdk2_python/setup.py" ]]
python3 -B "$station/scripts/prepare_sonic.py" "$sonic" --check
envdir="$sonic/.venv_teleop"
if [[ -e "$envdir" || -L "$envdir" ]]; then
    echo "Existing $envdir left unchanged. Check the environment or use a fresh checkout." >&2
    exit 1
fi
command -v uv >/dev/null || export PATH="$HOME/.local/bin:$PATH"
uv venv "$envdir" --python 3.10
py="$envdir/bin/python"
uv pip install --python "$py" -e "$sonic/gear_sonic[teleop,sim]" \
  -e "$sonic/external_dependencies/unitree_sdk2_python" -e "$sdk" \
  "pin==2.7.0" "opencv-python==4.11.0.86" "mujoco==3.10.0" "pyzmq==27.1.0" \
  "tyro==1.0.15" huggingface_hub
"$py" -IB -c 'import gear_sonic, xrobotoolkit_sdk, unitree_sdk2py, cyclonedds, zmq, cv2, mujoco, pinocchio, torch; print("Teleop imports OK")'
