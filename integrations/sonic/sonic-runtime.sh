#!/usr/bin/env bash
# Persistent SONIC container. Starting it never starts robot control or PICO.
set -euo pipefail

DEPLOY_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
REPO_ROOT="$(cd "$DEPLOY_ROOT/.." && pwd)"
CONTAINER="${SONIC_CONTAINER:-sonic-4070}"
IMAGE="${SONIC_IMAGE:-g1-deploy-dev:latest}"
NETWORK="${SONIC_NETWORK:-host}"
TENSORRT_DIR="${SONIC_TENSORRT_ROOT:-${TensorRT_ROOT:-$HOME/TensorRT}}"
HOST_UID="$(id -u)"
HOST_GID="$(id -g)"

fail() { printf 'ERROR: %s\n' "$*" >&2; exit 1; }
exists() { docker container inspect "$CONTAINER" >/dev/null 2>&1; }
running() { [[ "$(docker inspect --format '{{.State.Running}}' "$CONTAINER")" == true ]]; }

check_owner() {
  [[ "$(docker inspect --format '{{ index .Config.Labels "io.robot-station.sonic-runtime" }}' "$CONTAINER")" == 1 ]] || fail "Container $CONTAINER is not owned by this entry point; choose another SONIC_CONTAINER."
  [[ "$(docker inspect --format '{{ index .Config.Labels "io.robot-station.sonic-root" }}' "$CONTAINER")" == "$REPO_ROOT" ]] || fail "Container points to another checkout; choose another SONIC_CONTAINER."
}

start_container() {
  [[ "$NETWORK" == host || "$NETWORK" == none ]] || fail 'SONIC_NETWORK must be host or none.'
  [[ -f "$TENSORRT_DIR/include/NvInfer.h" && -e "$TENSORRT_DIR/lib/libnvinfer.so" ]] || fail "TensorRT headers/libraries not found under $TENSORRT_DIR."
  TENSORRT_DIR="$(realpath "$TENSORRT_DIR")"
  local image_id
  image_id="$(docker image inspect --format '{{.Id}}' "$IMAGE")" || fail "Image $IMAGE is not installed."
  if exists; then
    check_owner
    [[ "$(docker inspect --format '{{.Image}}' "$CONTAINER")" == "$image_id" ]] || fail 'Image changed; retain the existing container and choose another SONIC_CONTAINER.'
    [[ "$(docker inspect --format '{{.HostConfig.NetworkMode}}' "$CONTAINER")" == "$NETWORK" ]] || fail 'Network mode differs; choose another SONIC_CONTAINER.'
    [[ "$(docker inspect --format '{{ index .Config.Labels "io.robot-station.sonic-tensorrt" }}' "$CONTAINER")" == "$TENSORRT_DIR" ]] || fail 'TensorRT mount differs; choose another SONIC_CONTAINER.'
    running || docker start "$CONTAINER"
  else
    docker run --detach --init --name "$CONTAINER" \
      --label io.robot-station.sonic-runtime=1 \
      --label "io.robot-station.sonic-root=$REPO_ROOT" \
      --label "io.robot-station.sonic-tensorrt=$TENSORRT_DIR" \
      --network "$NETWORK" --gpus all \
      --user "$HOST_UID:$HOST_GID" \
      --ulimit core=0 --ulimit memlock=-1:-1 --ulimit rtprio=99:99 \
      --mount "type=bind,src=$DEPLOY_ROOT,dst=/workspace/g1_deploy" \
      --mount "type=bind,src=$REPO_ROOT/gear_sonic,dst=/workspace/gear_sonic,readonly" \
      --mount "type=bind,src=$TENSORRT_DIR,dst=/opt/TensorRT,readonly" \
      --env HOME=/tmp/sonic-home --env NVIDIA_DRIVER_CAPABILITIES=compute,utility \
      --env HAS_ROS2=1 --env ROS_LOCALHOST_ONLY=1 \
      --workdir /workspace/g1_deploy --entrypoint /bin/bash \
      "$IMAGE" -lc 'exec sleep infinity'
  fi
  # Unitree SDK uses getpwuid(); a numeric UID alone is insufficient.
  docker exec --user 0 --env "SONIC_UID=$HOST_UID" --env "SONIC_GID=$HOST_GID" \
    "$CONTAINER" bash -lc '
      set -e
      getent group "$SONIC_GID" >/dev/null || groupadd --gid "$SONIC_GID" "sonic$SONIC_GID"
      getent passwd "$SONIC_UID" >/dev/null || useradd --uid "$SONIC_UID" --gid "$SONIC_GID" --no-create-home --home-dir /tmp/sonic-home --shell /bin/bash "sonic$SONIC_UID"
      install -d -o "$SONIC_UID" -g "$SONIC_GID" /tmp/sonic-home
    '
  printf 'Container %s ready (network=%s). Robot control and PICO remain operator-started.\n' "$CONTAINER" "$NETWORK"
}

require_running() {
  exists || fail "Container is absent. Run $0 start first."
  check_owner
  running || fail "Container is stopped. Run $0 start first."
}

exec_in_container() {
  local terminal=()
  if [[ -t 0 && -t 1 ]]; then terminal=(-it); fi
  docker exec "${terminal[@]}" "$CONTAINER" bash -lc 'source /opt/ros/humble/setup.bash; exec "$@"' bash "$@"
}

case "${1:-status}" in
  start) start_container ;;
  status)
    if exists; then
      check_owner
      docker inspect --format 'name={{.Name}} state={{.State.Status}} network={{.HostConfig.NetworkMode}} image={{.Image}}' "$CONTAINER"
    else
      printf 'Container %s is not created.\n' "$CONTAINER"
    fi
    ;;
  build)
    start_container
    jobs="${SONIC_BUILD_JOBS:-2}"
    [[ "$jobs" =~ ^[1-9][0-9]*$ ]] || fail 'SONIC_BUILD_JOBS must be a positive integer.'
    exec_in_container test -f /usr/src/googletest/CMakeLists.txt
    exec_in_container cmake -S /workspace/g1_deploy -B /workspace/g1_deploy/build \
      -DCMAKE_BUILD_TYPE=Release -DFETCHCONTENT_SOURCE_DIR_GOOGLETEST=/usr/src/googletest
    exec_in_container cmake --build /workspace/g1_deploy/build --target g1_deploy_onnx_ref --parallel "$jobs"
    ;;
  check)
    require_running
    exec_in_container bash -c '
      set -e
      nvidia-smi --query-gpu=name,driver_version --format=csv,noheader
      test -f /opt/TensorRT/include/NvInfer.h
      test -e /opt/TensorRT/lib/libnvinfer.so
      test -e /opt/onnxruntime/lib/libonnxruntime.so
      test -x target/release/g1_deploy_onnx_ref
      libraries=$(ldd target/release/g1_deploy_onnx_ref)
      if [[ "$libraries" == *"not found"* ]]; then printf "%s\n" "$libraries"; exit 1; fi
      ./target/release/g1_deploy_onnx_ref --help >/dev/null
      printf "GPU, native libraries and control executable: OK\n"
    '
    ;;
  shell)
    require_running
    docker exec -it "$CONTAINER" bash -lc 'source /opt/ros/humble/setup.bash; exec bash -i'
    ;;
  exec)
    shift
    [[ "$#" -gt 0 ]] || fail 'exec requires a command.'
    require_running
    exec_in_container "$@"
    ;;
  stop)
    if exists; then
      check_owner
      if running; then docker stop --timeout 15 "$CONTAINER"; fi
    fi
    ;;
  help|-h|--help)
    printf 'Usage: %s {status|start|build|check|shell|exec COMMAND...|stop}\n' "$0"
    printf 'Defaults: SONIC_CONTAINER=sonic-4070 SONIC_IMAGE=g1-deploy-dev:latest SONIC_NETWORK=host\n'
    printf 'start creates/reuses a persistent container only. It never starts robot control.\n'
    ;;
  *) fail 'Unknown command. Use --help.' ;;
esac
