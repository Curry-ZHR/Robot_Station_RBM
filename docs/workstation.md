# 在另一台 Ubuntu 开发机部署 Robot Station

从 [GitHub 首页](https://github.com/Curry-ZHR/Robot_Station_RBM) 进入本文即可开始。目标系统为 Ubuntu 22.04 x86_64。下文默认使用 Bash、普通用户和一个新工作目录。命令分阶段执行，某一步报错时先排查该步。保留原工作站及个人数据，不复制旧机器的虚拟环境、密钥、Docker 容器、TensorRT 缓存或真机授权。

| 目标 | 所需步骤 |
|---|---|
| 只看界面或回放本地视频 | [Desktop 安装指南](../packaging/desktop/GUIDE.md)，独立的 18081 服务 |
| 运行正式网页和 API | §1、§2、§3、§5，应用端口 9999 |
| SONIC 仿真与 PICO | 补齐 §4，再按 [首次使用](../FIRST_USE_SOP.md) 逐项检查 |
| 相机、采集、回放、转换 | §6。离线转换需要已有 SONIC 数据，录制另需实时设备 |
| 本机或远程 GR00T | §7。当前只向固定基座仿真输出，真实权重由模型提供方准备 |
| 迁移验收 | §8。单纯打开网页不能证明机器人、模型或相机正常 |

## 1. 准备系统和仓库

[Ubuntu 22.04](https://releases.ubuntu.com/22.04/) · [Git LFS](https://git-lfs.com/) · [uv 安装](https://docs.astral.sh/uv/getting-started/installation/) · [NVIDIA 驱动](https://www.nvidia.com/en-us/drivers/) · [Docker Engine](https://docs.docker.com/engine/install/ubuntu/) · [NVIDIA Container Toolkit](https://docs.nvidia.com/datacenter/cloud-native/container-toolkit/latest/install-guide.html) · [TensorRT 下载](https://developer.nvidia.com/tensorrt/download) · [ROS 2 Humble](https://docs.ros.org/en/humble/Installation/Ubuntu-Install-Debs.html)

先按上面 uv 官方文档安装 uv，验收用过 uv 0.11.32。GPU、Docker、NVIDIA Container Toolkit 和 TensorRT 在 §4 前准备。ROS 在 §6 前准备。驱动、Docker 权限和网络由本机管理员安排。开发机需能访问 GitHub、Git LFS、PyPI、Hugging Face、Ubuntu 和 NVIDIA 软件源。

```bash
sudo apt update
sudo apt install git git-lfs curl build-essential cmake python3-venv python3-dev ffmpeg tmux libgl1 libegl1 libglib2.0-0 libxkbcommon-x11-0 libxcb-xinerama0 libusb-1.0-0
export PATH="$HOME/.local/bin:$PATH"
uv --version
export WS="$HOME/robot-dev"
mkdir -p "$WS"
cd "$WS"
git clone https://github.com/Curry-ZHR/Robot_Station_RBM.git robot_station
export RS="$WS/robot_station"
export SONIC_REPO_ROOT="$WS/sonic_deploy"
export GROOT_ROOT="$WS/Isaac-GR00T"
cd "$RS"
python3 -B scripts/check_workstation.py --profile web
```

换终端后重新设置上面的 PATH、WS、RS、SONIC_REPO_ROOT 和 GROOT_ROOT。目录可以自定义，使用绝对路径。只需静态预览时运行 `python3 -m http.server 18080 --bind 127.0.0.1 --directory apps/static`，打开 [合成预演](http://127.0.0.1:18080/?preview=1#startup)，按 Ctrl+C 退出。

## 2. 获取匹配的 SONIC 并应用适配

使用 [NVlabs/GR00T-WholeBodyControl 固定提交](https://github.com/NVlabs/GR00T-WholeBodyControl/tree/4141c34280abb67c82e115342a8720f4a83d750d)。其中已包含 [Unitree Python SDK](https://github.com/NVlabs/GR00T-WholeBodyControl/tree/4141c34280abb67c82e115342a8720f4a83d750d/external_dependencies/unitree_sdk2_python) 和 [C++ SDK](https://github.com/NVlabs/GR00T-WholeBodyControl/tree/4141c34280abb67c82e115342a8720f4a83d750d/gear_sonic_deploy/thirdparty/unitree_sdk2)，不要混用另一份全局 SDK。

```bash
cd "$RS"
GIT_LFS_SKIP_SMUDGE=1 git clone --no-checkout https://github.com/NVlabs/GR00T-WholeBodyControl.git "$SONIC_REPO_ROOT"
git -C "$SONIC_REPO_ROOT" lfs install --local
GIT_LFS_SKIP_SMUDGE=1 git -C "$SONIC_REPO_ROOT" checkout --detach 4141c34280abb67c82e115342a8720f4a83d750d
git -C "$SONIC_REPO_ROOT" lfs pull
python3 -B scripts/prepare_sonic.py "$SONIC_REPO_ROOT"
python3 -B scripts/prepare_sonic.py "$SONIC_REPO_ROOT" --check
```

[适配器](../scripts/prepare_sonic.py) 核对版本、文件摘要和目录，补入 Docker 管理入口、XR 启动器及共享读取模块，适配 Manager、MuJoCo 单次 DDS 初始化和 TensorRT 10。原文件保存在 SONIC 的 `.local-backups/`。可重复执行，遇到不认识的修改会拒绝覆盖。不要在适配后执行上游旧的 `install_pico.sh`，它会重建环境并使用另一套 XR SDK。后续不要直接在此目录切换 SONIC 版本。

## 3. 配置 Python、XRoboToolkit 与 PICO

[XR SDK 源码 1.1.0](https://github.com/XR-Robotics/XRoboToolkit-PC-Service-Pybind/tree/8941e1dbbf4313fe83846f82984eaa8c992690bf) · [PC Service / Unity 1.0.0](https://github.com/XR-Robotics/XRoboToolkit-PC-Service/releases/tag/v1.0.0) · [PICO 客户端 1.1.1 SDK29](https://github.com/XR-Robotics/XRoboToolkit-Unity-Client/releases/download/v1.1.1/XRoboToolkit-PICO-1.1.1-SDK29.apk) · [头显使用说明](https://github.com/XR-Robotics/XRoboToolkit-Unity-Client#feature-instructions)

```bash
cd "$RS"
git clone https://github.com/XR-Robotics/XRoboToolkit-PC-Service-Pybind.git "$WS/xr-sdk"
git -C "$WS/xr-sdk" checkout --detach 8941e1dbbf4313fe83846f82984eaa8c992690bf
bash scripts/install_teleop.sh "$WS/xr-sdk"
curl -fL https://github.com/XR-Robotics/XRoboToolkit-PC-Service/releases/download/v1.0.0/XRoboToolkit_PC_Service_1.0.0_ubuntu_22.04_amd64.deb -o "$WS/xr-pc.deb"
python3 -B scripts/prepare_xr.py "$SONIC_REPO_ROOT" "$WS/xr-pc.deb"
bash "$SONIC_REPO_ROOT/run_xrobotoolkit.sh" check
```

安装脚本只为新目录创建 `.venv_teleop`，使用 Python 3.10、SONIC teleop/sim、MuJoCo、Unitree SDK2 Python、CycloneDDS 0.10.2 和 XR SDK。保留 SDK 源码目录供 editable 安装使用。使用 XRT 输入，不需要 CloudXR。XR 安装包 SHA-256 由脚本校验，解压到 SONIC 的 `external_dependencies/XRoboToolkit-PC-Service-runtime`，不执行厂商安装钩子。若该目录已存在，先运行 check；缺库按报错核对 Ubuntu 依赖，不要同时启动另一套系统 XR 服务。

PICO APK 的 SHA-256 为 `6089e1ce175cf3e292cea5919c2b97711151186ca39c4a5569786a12fc167eb2`。仅在现场按厂商方式安装到兼容头显。PICO 4 配腿部追踪器，连接开发机路由器侧 IP，在头显内完成校准和发送。Ubuntu 桌面需看 Unity 时执行 `bash "$SONIC_REPO_ROOT/run_xrobotoolkit.sh" 3d`。只检查依赖用 check。PC Service 就绪不表示头显已有追踪帧。

## 4. SONIC 模型、镜像与编译

参考 [SONIC 官方模型页](https://huggingface.co/nvidia/GEAR-SONIC)、[下载脚本](https://github.com/NVlabs/GR00T-WholeBodyControl/blob/4141c34280abb67c82e115342a8720f4a83d750d/download_from_hf.py) 和 [Dockerfile](https://github.com/NVlabs/GR00T-WholeBodyControl/blob/4141c34280abb67c82e115342a8720f4a83d750d/gear_sonic_deploy/docker/Dockerfile.ros2)。先遵守上游许可和访问要求。本项目用默认模型和 planner，请勿混搭 low_latency 文件。

参考组合是 Ubuntu 22.04、RTX 4070、TensorRT 10.13.3.9 Linux x86_64 CUDA 12.9 tar 版、容器 CUDA 12.4.1，ONNX Runtime 1.16.3 由上游镜像脚本安装。下载 TensorRT 并将含 include 和 lib 的实际目录设为 SONIC_TENSORRT_ROOT。自定义路径的用户每次新开终端也需设置。先确认普通用户可以运行 Docker 且容器可以访问 GPU。

```bash
cd "$RS"
export SONIC_TENSORRT_ROOT="$HOME/TensorRT-10.13.3.9"
test -f "$SONIC_TENSORRT_ROOT/include/NvInfer.h" && test -e "$SONIC_TENSORRT_ROOT/lib/libnvinfer.so"
nvidia-smi
docker info
"$SONIC_REPO_ROOT/.venv_teleop/bin/python" "$SONIC_REPO_ROOT/download_from_hf.py"
cd "$SONIC_REPO_ROOT/gear_sonic_deploy"
docker build -t g1-deploy-dev:latest -f docker/Dockerfile.ros2 .
bash docker/sonic-runtime.sh build
bash docker/sonic-runtime.sh check
cd "$RS"
python3 -B scripts/check_workstation.py --profile sonic
```

build 会创建或复用名为 `sonic-4070` 的待命容器并编译。这个固定名称适用于其他开发机。check 核对 GPU、库、二进制及帮助入口。两步均不发动作。若有同名容器且归属或镜像不一致，先由管理员检查，不能直接接管。镜像约 17.7 GB，另留出编译、模型、环境和录制空间。不要跨机器复制 .trt 引擎。

## 5. 首次配置与正式网页

首次启动前运行 `ip -br link`，将下面 eno1 换成**本机**实际机器人网卡，IP 换成相机发布端地址。此命令只生成工作台文件，不改主机网络。没有设备时也能先用现有网卡和模板地址完成软件验证，保持读数暂停。

```bash
cd "$RS"
ip -br link
python3 -B scripts/init_workstation.py --interface eno1 --camera-ip 192.168.123.164 --camera-port 15555
bash apps/run.sh
```

打开 [正式工作台](http://127.0.0.1:9999/#startup)，[健康检查](http://127.0.0.1:9999/healthz) 应返回 ok。此时可以检查页面和依赖，不要在缺少硬件时执行连接。前台方式用 Ctrl+C 退出，确认没有活动任务后再切换常驻服务。

初始化器用[配置模板](../apps/console-runtime.example.json)生成 `apps/.runtime/console/runtime-config.json`，清除标定确认并放置 `readonly-paused`。显式接入后主管进程才恢复相应读数。老工作台已有运行记录时脚本拒绝覆盖，请通过「连接与诊断」修改。管理密钥由本机服务自行生成。禁止上传 `.runtime`。

```bash
cd "$RS"
bash scripts/install_station_service.sh --print
./run.sh
./run.sh status
./run.sh logs
# 无活动任务时停止
./stop.sh
```

新装 systemd 用户服务默认只监听本机 9999。首次安装可能需要管理员批准用户驻留。已有同名服务时先用 `systemctl --user cat robot-station.service` 在本机核对路径，避免启动旧副本。优先用 SSH 隧道在 Mac 上访问，命令示例 `ssh -N -L 127.0.0.1:12947:127.0.0.1:9999 user@workstation`，再打开 [Mac 入口](http://127.0.0.1:12947/#startup)。隧道具有本机操作权限。

确需可信局域网访问时，在首次安装前设置 `export ROBOT_STATION_PUBLIC_HOST=192.168.123.100`，替换为工作站私网 IP。将监听所有 IPv4 接口，部分读取端点没有独立认证，禁止公网暴露。安装后再改目录、IP、TensorRT 或 GR00T 路径，在空闲维护窗口先停止，检查 --print，再执行 `bash scripts/install_station_service.sh --replace` 和 `./run.sh`。替换会备份原 unit，需核对自定义内容。操作授权、双网口和停止边界见[运维说明](station_operations.md)。

## 6. 三路相机、采集与转换

工作站按上面链接安装 ROS 2 Humble 后执行以下命令。无需把 ROS 安装进控制器 Python 环境。

```bash
cd "$RS"
sudo apt install ros-humble-cv-bridge ros-humble-sensor-msgs ros-humble-rmw-fastrtps-cpp python3-opencv
bash scripts/install_ros2_camera.sh
bash scripts/install_collection.sh
bash scripts/install_conversion.sh
python3 -B scripts/check_workstation.py --profile data
```

- [相机桥](../scripts/install_ros2_camera.sh) 用系统 Python 和 ROS。 [采集环境](../scripts/install_collection.sh) 用 [锁文件](../apps/requirements-collection.lock) 和 [LeRobot 固定提交](https://github.com/huggingface/lerobot/tree/a445d9c9da6bea99a8972daa4fe1fdd053d711d2)。[转换环境](../scripts/install_conversion.sh) 用 [独立依赖](../apps/requirements-conversion.txt)。原始数据放在 `$SONIC_REPO_ROOT/outputs/<数据集名>`，保留 meta、data、videos 结构。详见[数据格式及接入](data_collection_console.md)。
- 已有 G1 发送端时复用它，不重复开相机。ZMQ PUB 默认 15555，MessagePack 单包包含 images 和 timestamps 两张表，键为 ego_view、left_wrist、right_wrist。值分别是 JPEG 二进制和 Unix 秒时间戳。两端时钟应同步。三路必须齐全且新鲜。工作站封装为 ROS Domain 99，再到本机 ZMQ 5555。机器人 DDS Domain 0 独立。
- 已有 ROS 2 发布端可在连接配置中关闭 g1_zmq_ros2.enabled，保留 camera_source 为 ros2，按实际 topic、QoS 和消息类型调整。只有直接发布兼容的本机 ZMQ 时才改为 zmq。
- 原工作站配套的机载 onboard_capture.py 未随仓库分发。无此服务时，可选用下方[独立 USB 发布器](../integrations/camera/publish_usb.py)。该脚本只面向三路 Linux V4L2 彩色设备，不更改原 G1 系统。需要独立的相机主机和用户主动启动。原厂 SDK 专用设备须先提供兼容彩色流，D405 的深度、红外节点不能充当彩色节点。

仅在相机所在 Linux 电脑、获准使用相机并确认无其他程序占用时运行。将下面三个设备路径和绑定 IP 替换为实际值。使用现有发布器的读者跳过此段。

```bash
sudo apt install python3-opencv python3-zmq python3-msgpack v4l-utils
v4l2-ctl --list-devices
/usr/bin/python3 integrations/camera/publish_usb.py --bind 192.168.123.164 --port 15555 \
  --ego-view /dev/video0 --left-wrist /dev/video2 --right-wrist /dev/video4
```

Ctrl+C 关闭。优先选择稳定的 /dev/v4l/by-id 路径。视频传输没有加密，只用于可信隔离网络。软件时间为各路取帧时间，不代表硬件触发同步。不能用缺画面时的合成预演代替实际采集验收。

## 7. 可选的 GR00T 与 RTC

[Isaac-GR00T 固定提交](https://github.com/NVIDIA/Isaac-GR00T/tree/51d4c89f72fda44cbf77285c6a8114b52676b8a1) · [环境要求](https://github.com/NVIDIA/Isaac-GR00T/blob/51d4c89f72fda44cbf77285c6a8114b52676b8a1/README.md) · [本机及远程配置](rtc.md)

```bash
cd "$RS"
git clone https://github.com/NVIDIA/Isaac-GR00T.git "$GROOT_ROOT"
git -C "$GROOT_ROOT" checkout --detach 51d4c89f72fda44cbf77285c6a8114b52676b8a1
(cd "$GROOT_ROOT" && uv sync --locked --python 3.12)
bash apps/setup_rtc.sh
python3 -B scripts/check_workstation.py --profile rtc
```

工作站需要 GR00T 客户端依赖，即使推理机在远端。推理机使用同版本 GR00T 和本仓库 apps/rtc_policy.py；按 [RTC 指南](rtc.md) 配置监听 IP、端口、模型 ID、授权目标和两端共享凭据。自训 unitree_g1_sonic 检查点另备，通用基础模型不能代替已适配的动作头。没有权重可验证模拟策略。真实协议接受 prompt 和合成或已录观测，未接实时相机闭环，保留 160 ms 超时，控制输出限定在固定基座 MuJoCo。

## 8. 逐项验收

```bash
cd "$RS"
python3 -B scripts/check_workstation.py --profile all
TEST_SONIC_SOURCE="$SONIC_REPO_ROOT" python3 -B -m unittest discover -s apps/tests -p test_workstation_install.py
```

部分部署选择 web、sonic、data 或 rtc 单项检查，all 包含全部可选模块。静态检查会验证文件、关键摘要、模块位置、Docker 镜像、XR 链接库及 RTC 映射。它不会启动设备、控制程序或模型。请分别记录系统与驱动、首次编译结果、实际相机和 PICO 状态、采集回放转换、推理和停止结果。

已完成 §6 的开发者还可选择运行下面这组离线回归。第一条命令仅为转换环境补充契约测试依赖，已有 jsonschema 时可略过。用普通用户在仓库根目录运行。以下测试使用本地 SONIC Git 对象、临时目录和合成输入，不需要连接 G1。

```bash
cd "$RS"
uv pip install --python apps/.venv_conversion/bin/python -r apps/requirements-console-test.txt
TEST_SONIC_SOURCE="$SONIC_REPO_ROOT" PYTHONPATH=apps:apps/tests apps/.venv_conversion/bin/python -B -m unittest test_workstation_install test_console_runtime test_console_access test_sonic_control.FeedbackTests
PYTHONPATH=apps:apps/tests apps/.venv_ros2_camera/bin/python -B -m unittest test_g1_zmq_ros2_bridge test_ros2_camera_bridge
```

**验证边界**　已在原开发机验证固定上游文件的适配、XR 提取、环境检查和离线测试。全新第二台 GPU 电脑安装、PICO 追踪、真实三相机和真机运动需现场验收。12 GB 是目标，未承诺兼容所有 12 GB GPU。独立关节滑条初值、全局停止确认和手型选择仍有待修复的审查项。请勿据此进行无人值守真机操作。仅 Dex1 有后端适配。请先阅读 [控制器说明](sonic_controller.md) 和 [SDK 现场门槛](g1_sdk_adapter.md)。
