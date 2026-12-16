# Robot Station RBM

[中文](README.md) · **English**

A browser-based workstation for the **29-degree-of-freedom Unitree G1**. It brings together SONIC and PICO teleoperation setup, device monitoring, three camera streams, data collection, playback, and format conversion.

[Quick preview](#quick-preview-without-a-robot) · [Full deployment](#ubuntu-workstation-deployment) · [Feature status](#features-and-current-status) · [API and development](#api-and-development) · [Documentation](#documentation)

> This is a development release. The web console and offline data pipeline have been verified. Physical robot motion, head camera wiring, and PICO tracking still require on-site acceptance testing. Trained-model validation, server-side state-machine execution and the full SONIC/XR bundle are pending. Updated December 16, 2026.

![Robot management and service controls](docs/references/service-lifecycle-20261020/services-restarted.png)

## Ubuntu Desktop v0.1.0

[Download amd64 .deb](https://github.com/Curry-ZHR/Robot_Station_RBM/releases/download/v0.1.0/robot-station_0.1.0_amd64.deb) · [Release and checksum](https://github.com/Curry-ZHR/Robot_Station_RBM/releases/tag/v0.1.0)

Double-click the package, confirm installation, then open Robot Station from the app menu or visit [localhost](http://127.0.0.1:18081/). Includes local system checks, synthetic UI rehearsal and browser-only playback of local MP4 / LeRobot v2.1 videos. The desktop service does not enable hardware, recording or inference. SONIC, XR and model assets are separate. The development service below uses port 9999.

## Quick Preview Without a Robot

You need **Python 3.10+** and a modern browser with WebGL support. The frontend dependencies are bundled, and the preview runs without npm or a GPU.

```bash
git clone https://github.com/Curry-ZHR/Robot_Station_RBM.git
cd Robot_Station_RBM
python3 -m http.server 18080 --bind 127.0.0.1 --directory apps/static
```

Explore the startup wizard, the 29-joint model, three demo streams, data collection and playback, and a local state-machine dry run. Press `Ctrl+C` in the terminal to stop the server. [Open the preview](http://127.0.0.1:18080/?preview=1#startup)

You can also extract the ZIP and run the same Python command from the project root. [Download the main branch as a ZIP](https://github.com/Curry-ZHR/Robot_Station_RBM/archive/refs/heads/main.zip)

**Keep `?preview=1` in the URL.** Preview mode uses synthetic battery, pose, video, and task data. It sends no commands to devices and writes no production recordings. Removing the parameter makes the page try to reach an execution backend that the static server cannot provide. Open the preview URL through the server.

## Features and Current Status

| Feature | Implemented | Verification status |
| --- | --- | --- |
| Diagnostics and startup | GPU, Docker, model, storage, and network checks, plus guided software setup | Verified on the RTX 4070 workstation. Software setup does not initiate physical robot motion. |
| Robot management | Camera connections, exporter status, and a data collection entry point | The collection task manages the exporter. |
| SONIC teleoperation | SONIC container controls, XRoboToolkit PC Service and Unity lifecycle controls, and separate simulation and physical-robot views | Controller start and stop, runtime feedback, and isolated simulation are integrated. PICO and the physical robot still require on-site acceptance testing. |
| Robot status | Named joint feedback, active control source, and DDS battery management system (BMS) subscription | The SDK adapter is in place. Live feedback, the BMS topic, and firmware still require on-site verification. |
| Whole-body control | G1 29-joint sliders, 3D model, pose library, and smooth target tracking in MuJoCo | Verified in simulation. Direct commands to the physical robot require local calibration and authorization. |
| Three-camera pipeline | G1 onboard ZMQ streams are repackaged as ROS 2 Domain 99 messages on the RTX 4070 workstation and relayed over local ZMQ for web previews and recording | The complete three-stream requirement is implemented. Both wrist D405 cameras are online. The G1 currently does not detect the head camera, so live-stream acceptance is pending. |
| Data collection | Official SONIC exporter with episode start, save, discard, and session completion | The actual exporter completed an end-to-end run with synthetic inputs. Collection from physical devices still requires acceptance testing. |
| Data playback | Three video streams, state and action plots, an episode list, and manual ratings | Verified. Automatic recording quality scoring is deferred. |
| Data conversion | Export from native SONIC LeRobot v2.1 to HDF5, or save a validated LeRobot v2.1 copy | Offline tests are complete. Automatic conversion to LeRobot v3 or an ACT-specific format is outside the current scope. |
| Inference page | Local or authorized remote GR00T RTC endpoint, synthetic or recorded observations, SONIC decoding and fixed-base MuJoCo feedback | A controlled test peer completed one of the last three cross-host runs. Two runs stopped at the 160 ms deadline. Trained weights and physical execution remain unverified. |
| State machine | Node and edge editing, validation, JSON import and export, and a local dry run | Server-side node execution is pending. |
| Persistent operation | `run.sh` and `stop.sh`, a systemd user service, logging, and process recovery | Deployed on the RTX 4070 workstation. Desktop is a separate offline package. Full hardware deployment is pending. |

The green **Connecting** indicator in the lower-left corner confirms that the browser can reach the workstation backend. G1 connectivity, battery, cameras, PICO, and the controller each have their own status. When live feedback is unavailable, the production console reports the relevant device as unknown or offline.

## Architecture and Deployment Roles

```text
Browser ── HTTP ───────── RTX 4070 workstation / Robot Station
                           ├── Web console, diagnostics, collection, playback, conversion
G1 cameras ── onboard ZMQ ─┤── ROS 2 Domain 99 → local ZMQ → preview and recording
PICO ── XRoboToolkit ──────┤── Body tracking and SONIC teleoperation
G1 ── wired / Unitree DDS ─┤── State and BMS subscriptions, authorized motion commands
                           └── Task-model integration (planned on HPC / 4090 / 4070)
```

The verified deployment runs SONIC on the workstation and uses Unitree DDS to communicate with the G1. Future deployment plans include hosting models on HPC, RTX 4090, or RTX 4070 systems, coordinating them from the workstation, and adding a G1-side executor that can receive motion tokens. An unmodified G1 will not interpret arbitrary motion tokens. [Compute and execution roles](handoff_distribution.md)

## Ubuntu Workstation Deployment

### Requirements

The full deployment targets **Ubuntu 22.04 x86_64, Python 3.10, and ROS 2 Humble**. It has been verified on an RTX 4070 workstation. Other operating systems and GPUs still require installation acceptance testing. For a browser-only preview, use the quick preview above.

| Component | Purpose |
| --- | --- |
| Configured `sonic_deploy`, `.venv_teleop`, models, and build artifacts | SONIC integration and the Python environment for the default persistent service |
| Docker, NVIDIA drivers, and the corresponding container runtime | Runs the SONIC container |
| Unitree SDK and DDS runtime dependencies | G1 state, battery, and direct joint integration |
| XRoboToolkit PC Service, SDK, Unity client, and PICO | Body tracking and Unity visualization |
| G1 onboard camera service and ZMQ, with optional ROS 2 Humble and `cv_bridge` | Connects the three cameras or provides a fallback ROS bridge |
| `uv`, `ffmpeg` and `ffprobe`, and `tmux` | Separate collection environment, video processing, and SONIC process management |
| systemd user service and user lingering | Starts the workstation console at boot |

**A clean workstation needs a separately provisioned SONIC container image, model weights, full XR installers, and runtime virtual environments for a full hardware deployment.** The data tools use recordings you provide or collect. See the packaging work planned for clean installations. [Distribution plan](docs/distribution_plan.md)

Recommended workspace layout

```text
workspace/
├── robot_station/       # This repository. The checkout directory name is flexible.
└── sonic_deploy/        # A separately prepared, compatible SONIC deployment
    ├── .venv_teleop/
    ├── gear_sonic/
    ├── gear_sonic_deploy/
    └── outputs/         # Source recordings and converted datasets
```

### Install Workstation Support Components

Run the scripts you need from the repository root. Install SONIC, ROS, and the Unitree SDK separately.

```bash
export SONIC_REPO_ROOT=/absolute/path/to/sonic_deploy

# Collection requires compatible SONIC source, the teleop environment, and uv.
bash scripts/install_collection.sh

# Offline conversion uses a separate Python environment.
bash scripts/install_conversion.sh

# The ROS image bridge requires system ROS 2 Humble, cv_bridge, and related packages.
bash scripts/install_ros2_camera.sh

# The XR lifecycle extension requires a compatible SONIC launcher and XR runtime.
bash scripts/install_xrobotoolkit_lifecycle.sh "$SONIC_REPO_ROOT"

# Add a loopback binding option to the SONIC PICO Manager through the input proxy.
python3 integrations/sonic/install_controller_input.py "$SONIC_REPO_ROOT"
```

The XR installer backs up existing files and refuses to overwrite files with incompatible or unrelated changes. [Integration notes](integrations/sonic/README.md)

### Start, Stop, and Enable Autostart

Run these commands in a compatible environment.

```bash
export SONIC_REPO_ROOT=/absolute/path/to/sonic_deploy
./run.sh
./run.sh status
./run.sh logs
```

The service listens on `0.0.0.0:9999` by default. Robot control and motion require separate actions after the console starts. [Local console](http://127.0.0.1:9999/) · [Console on the existing G1 subnet](http://192.168.123.100:9999/)

The first run installs and enables the `robot-station.service` user service. Enabling user lingering may require local sudo authorization. At boot, the supervisor restores the console and the read-only connections allowed by the configuration. The service records the absolute path to SONIC when installed. Run the installer again after moving the deployment.

```bash
./stop.sh                       # Stop the console and its managed tasks, keeping autostart enabled.
./run.sh restart
./run.sh disable-autostart       # Disable autostart and leave the current service running.
```

Use the **SONIC Teleoperation** page to manage external SONIC controllers, Docker, and XR processes separately from `stop.sh`. The console only allows Docker stop operations for idle containers owned by this project. Stopping XR closes the corresponding PC Service and Unity processes. Starting XR again from the console restores the PC Service. Open Unity separately through the existing `3d` entry point. For a physical emergency stop, use the robot's hardware emergency stop.

Remote operations on the LAN require an operation key generated by the workstation. Local access and access through an SSH tunnel use local permissions. Keep keys, sessions, and physical-robot calibration authorizations out of Git. Keep this service on a trusted LAN.

### Network and Connection Configuration

- The workstation's wired interface can use `192.168.123.100/24` to communicate with the G1 at `192.168.123.164`. Check for address conflicts first.
- Connect the workstation's other interface to the PICO LAN. Across VLANs, configure reachable routes and DDS discovery in addition to matching the ROS domain.
- The RTX 4070 workstation repackages the three-camera ZMQ frames from the G1 into `ROS_DOMAIN_ID=99`, a domain defined by the workstation for images. Configure it separately from the Unitree DDS default domain, **0**.
- The default topics are `/camera/{head,left_wrist,right_wrist}/image_raw`, with the `CompressedImage` message type. All three streams in the same batch share a timestamp. The bridge publishes only complete, current, synchronized batches without duplicates or frames from other batches.
- When replacing a G1, normally only `g1_zmq_ros2.endpoint` and the relevant `camera_keys` mappings need to change. The web console, recorder, and Domain 99 use the same configuration as before.
- Use **Connections and Diagnostics** in the console to configure interfaces, topics, message types, QoS, and addresses. [Example runtime configuration](apps/console-runtime.example.json)

The default public host is `192.168.123.100`. When changing the workstation IP, update `ROBOT_STATION_PUBLIC_HOST` in `~/.config/systemd/user/robot-station.service`, run `systemctl --user daemon-reload`, and restart. Rerunning the installer restores the template value. The systemd service uses `ROBOT_STATION_PUBLIC_HOST` for this setting independently of `DATA_PLATFORM_HOST`.

## Data Formats

The official **SONIC VLA collection pipeline produces LeRobot v2.1** with Parquet files in `data/`, MP4 files in `videos/`, and JSON, JSONL, and modality descriptions in `meta/`. State and action vectors can include hand joints and have 43 dimensions, while web-based body control uses 29. Map joints explicitly when working across the two layouts.

**Data Conversion** reads completed, intact datasets and writes a separate output while preserving the source.

- **HDF5** uses the project-specific `sonic-hdf5-v1` layout, with one file per episode. It can preserve the MP4 bytes or decode them to RGB. ACT and Robomimic use their own layouts.
- **LeRobot** saves a complete, validated v2.1 copy, preserving source fields, hand data, and discard flags. The copy stays in v2.1.

[Data collection, playback, and conversion conventions](docs/data_collection_console.md)

## Local and remote GR00T inference

Open `/#inference` in simulation mode on a running workstation. Select GR00T, choose local or remote, enter the endpoint and task, then check the connection. Local means the workstation. The static preview does not contact model servers.

Use the same protected `RS_RTC_TOKEN` on both machines. Set `RS_RTC_MODEL` on the workstation to match the server model ID. For remote use, authorize the exact IPv4 and port in `RS_RTC_ALLOWED_TARGETS` and pass the server's trusted interface address to `apps/rtc_policy.py --bind`. The default is loopback on port 5550. Use a trusted network because the protocol does not encrypt data. See the [deployment guide and test results](docs/rtc.md). Model weights and external runtimes are separate dependencies.

## API and Development

The console uses **OpenAPI 3.1 and console API 1.11.0**, with 37 paths and 54 schemas. The frontend uses native ES modules and Three.js. The backend uses a Python HTTP server and separate worker processes.

- The API specification and its generator are checked into the repository. [OpenAPI specification](apps/contracts/console-v1.openapi.json) · [Generator](apps/contracts/build_contract.py)
- The API prefix is `/api/v1/console`. Check capability fields, state snapshots, and `x-implementation` for the supported behavior.
- Write operations use authorization, same-origin CSRF protection, version checks, and idempotency. Manual control also uses a private lease and increasing sequence numbers.
- Physical-robot integration requires local calibration. Follow the on-site acceptance steps before enabling it. [Unitree SDK integration and on-site acceptance](docs/g1_sdk_adapter.md)

```text
apps/                   Current G1 console, API, adapters, workers, and tests
apps/static/            Frontend, models, demo assets, and bundled third-party libraries
apps/contracts/         API specification and generator source
integrations/sonic/     Reproducible XR lifecycle extension installation
scripts/                Support setup, ROS bridge, and systemd installation
docs/                   Operations, distribution plans, and redacted acceptance evidence
run.sh / stop.sh        Start and stop the current persistent workstation service
run_legacy_ros.sh       Historical ROS platform launcher
```

The root-level `frontend/`, `backend/`, `modules/`, and `ros_packages/` directories contain the historical platform. The current G1 workstation lives in `apps/`. Use the workstation commands above for a standard G1 deployment. The legacy launcher and hardware packages serve the historical platform.

Run the frontend tests with Node.js 22.7 or later.

```bash
node --test apps/tests/console.test.mjs apps/tests/console-viewer-metrics.test.mjs
```

The full backend suite requires the collection, conversion, ROS, and SDK test dependencies described above. Run the suite after preparing that environment.

```bash
cd apps
PYTHONPATH="$PWD:$PWD/tests" .venv_collection/bin/python -m unittest discover -s tests -v
```

The documented release passed **126 backend tests and 23 frontend tests**, including three frontend tests for FPS and pose update rate measurement. The SONIC controller completed six normal and abnormal shutdown scenarios using Docker, C++ TensorRT, and MuJoCo with synthetic inputs and loopback DDS. Verification also covered HTTP start, waiting for PICO, stop, and OpenAPI responses. See section 0T of the developer handoff for the detailed record. These checks used no physical robot motion. Calibrate the physical devices separately. [Controller acceptance](docs/references/sonic-controller-20261020/README.md) · [Developer handoff](HANDOFF.md) · [Service lifecycle acceptance](docs/references/service-lifecycle-20261020/README.md)

## Documentation

| Document | Coverage |
| --- | --- |
| [Installation SOP (draft)](INSTALLATION_SOP.md) | First-time setup order, environment checks, preview from source, and work pending for the final installer |
| [First-use SOP (draft)](FIRST_USE_SOP.md) | Web console checks, MuJoCo, PICO, camera recording and playback, and on-site acceptance |
| [Operations and maintenance](docs/station_operations.md) | Persistent service, logs, connection diagnostics, pose library, and operating procedures |
| [Backend integration](docs/data_collection_console.md) | API, ROS image bridge, collection, playback, conversion, and tests |
| [SONIC and XR service lifecycle](docs/service_lifecycle.md) | Stop behavior, blocking conditions, upgrade dependencies, and interfaces |
| [Unitree SDK adapter](docs/g1_sdk_adapter.md) | 29-joint mapping, on-site calibration, authorization, and physical-robot acceptance |
| [Dexterous hand adapters](docs/hand_adapters.md) | Current Dex1 status checks and three layers of requirements for integrating other hands |
| [Compute and execution roles](handoff_distribution.md) | Current responsibilities of HPC, RTX 4090, RTX 4070, and the G1, plus the target architecture |
| [Installer distribution plan](docs/distribution_plan.md) | `.deb` packaging, resource distribution, and clean-environment acceptance criteria |
| [Developer handoff](HANDOFF.md) | Latest progress, previous decisions, and outstanding work. Start with the latest section at the top. |

## Feedback and Third-Party Resources

When reporting an issue, include reproduction steps, system and component versions, and redacted errors. Keep operation keys, sessions, on-site authorizations, and private recordings out of reports. [GitHub Issues](https://github.com/Curry-ZHR/Robot_Station_RBM/issues)

The repository is licensed under Apache License 2.0. Bundled third-party resources and external dependencies, including SONIC, the Unitree SDK, and G1 models, retain their upstream terms. The vendor directory includes the notices for bundled Three.js and Lucide. [Apache License 2.0](LICENSE) · [Bundled third-party licenses](apps/static/vendor)

The controller documentation covers SONIC startup, feedback criteria, abnormal shutdown, and requirements for physical-robot acceptance. [SONIC controller backend](docs/sonic_controller.md)
