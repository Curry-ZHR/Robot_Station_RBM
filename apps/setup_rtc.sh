#!/usr/bin/env bash
set -eu
cd "$(dirname "$0")"
sonic="${SONIC_REPO_ROOT:-${SONIC_ROOT:-$(dirname "$(dirname "$PWD")")/sonic_deploy}}"
groot="${GROOT_ROOT:-$(dirname "$sonic")/Isaac-GR00T}"
[[ -x "$groot/.venv/bin/python" && -f "$sonic/gear_sonic_deploy/src/g1/g1_deploy_onnx_ref/include/policy_parameters.hpp" ]] || {
  echo 'Check SONIC_REPO_ROOT and GROOT_ROOT. See docs/workstation.md.' >&2; exit 1;
}
command -v uv >/dev/null || export PATH="$HOME/.local/bin:$PATH"
mkdir -p .runtime/rtc
if [ ! -d .runtime/rtc/deps ]; then
  uv pip install --python "$groot/.venv/bin/python" --target .runtime/rtc/deps --no-deps \
    onnxruntime==1.23.2 mujoco==3.3.7 glfw==2.11.1 PyOpenGL==4.0.0 absl-py==2.5.1 etils==1.15.0 flatbuffers==26.12.11
fi
g++ -std=c++17 -I"$sonic/gear_sonic_deploy/src/g1/g1_deploy_onnx_ref/include" rtc_parameters.cpp -o .runtime/rtc/parameters
.runtime/rtc/parameters > .runtime/rtc/parameters.json
PYTHONPATH=".runtime/rtc/deps:$sonic:$groot" "$groot/.venv/bin/python" -c 'import mujoco, onnxruntime, cv2, pyarrow, zmq'
