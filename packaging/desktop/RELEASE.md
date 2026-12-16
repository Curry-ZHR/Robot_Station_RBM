## Ubuntu 桌面初版 · Desktop 0.1.0

下载 **robot-station_0.1.0_amd64.deb**，双击安装，在应用菜单打开 **Robot Station**。也可在安装后访问 http://127.0.0.1:18081/ 。Assets 中的 GUIDE.md 是中文安装说明，SHA256SUMS 用于校验。

- Ubuntu 22.04 / 24.04 amd64 桌面，systemd、Python 3.10+、现代浏览器。缺少系统依赖时需要联网。
- 本机环境与资源自检、11 页合成预演、G1 三维模型、浏览器本地 1–3 路 MP4 和 LeRobot v2.1 视频回放。
- 仅限本机，开机自启独立网页服务。不会启动模型或机器人。开发应用源码基于 Console API 1.11.0。
- 不含 SONIC 容器、权重、XRoboToolkit 等第三方环境。桌面服务不提供物理仿真、真机控制、采集、转换或模型推理。完整三件套和 12 GB 验收仍在后续计划中。

**English** — Install the amd64 .deb on Ubuntu Desktop and open Robot Station from the app menu. Includes local diagnostics, an interactive synthetic console and browser-only playback of up to three local MP4 files. No hardware or model execution. SONIC, XR and model assets are separate. System dependencies may require network access.
