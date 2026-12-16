#!/usr/bin/env bash
# Start the project-local XRoboToolkit service and Unity 3D client.
set -euo pipefail
PROJECT_ROOT="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
exec python3 "$PROJECT_ROOT/gear_sonic/utils/teleop/xrobotoolkit_runtime.py" "$@"
