# Robot Station Desktop 0.1.0 安装与首次使用

适用于 Ubuntu 22.04 / 24.04 桌面版、Intel 或 AMD 64 位处理器（amd64）、systemd、Python 3.10 以上及现代浏览器。建议 Chromium 或 Chrome。无需 GPU、机器人、Git、Docker 或 AI 助手。Mac 和 Windows 不能直接安装此包。

## 下载和安装

1. 在 Ubuntu 电脑上打开 [GitHub Release](https://github.com/Curry-ZHR/Robot_Station_RBM/releases/tag/v0.1.0)，展开 Assets。下载 [robot-station_0.1.0_amd64.deb](https://github.com/Curry-ZHR/Robot_Station_RBM/releases/download/v0.1.0/robot-station_0.1.0_amd64.deb)。Source code 是源码，安装不需要下载它。
2. 打开下载目录，双击 .deb，用「应用中心」或「软件安装」打开，点击安装，按 Ubuntu 提示输入自己的管理员密码。缺少系统依赖时需要联网。若双击只显示压缩包，右键选择「打开方式」→「软件安装」，也可用下方命令。
3. 按 Super 键，搜索 **Robot Station** 并打开。默认浏览器应出现「从一次预演开始」。也可在本机直接访问 [桌面首页](http://127.0.0.1:18081/)。
4. 查看「本机自检」中的系统、磁盘、29 关节和 3 路演示资源。点击「打开工作台预演」，可切换全部 11 个页面。点击「返回桌面首页」回到播放器。所有设备状态和操作结果均为合成演示，不能用来判断机器人是否在线。
5. 试用个人录像时，在首页点「选择视频」选 1–3 个 MP4，或点「选择文件夹」选择一个含 videos/chunk-000/相机名/episode_000000.mp4 的 LeRobot v2.1 数据集。选择片段后点击播放。文件由浏览器读取，不上传、不改写。按相对时间对齐，取最短视频时长，未读取 Parquet 时间戳或关节曲线。

## 如果需要用命令安装

在文件管理器的下载目录中右键「在终端中打开」。可从同一版本下载 SHA256SUMS 后执行第一行核对完整性，显示 OK 才继续。校验文件不能替代发布者签名。

```bash
sha256sum -c SHA256SUMS
sudo apt install ./robot-station_0.1.0_amd64.deb
robot-station
```

## 启停与故障处理

系统开机自动启动独立的本机网页服务，浏览器按需打开。关闭浏览器不会停止服务。仅监听 127.0.0.1 的 18081 端口，不接管开发工作台的 9999、Docker、XR 或 G1。无需修改网络或防火墙。如果页面打不开，依次查看以下命令输出。

```bash
robot-station status
systemctl status robot-station-desktop --no-pager
journalctl -u robot-station-desktop -n 30 --no-pager
ss -ltn 'sport = :18081'
```

如果端口已被其他服务占用，请管理员确认冲突后再重启本服务。遇到视频无法播放，尝试浏览器支持的 H.264 MP4。模型画面空白时检查浏览器的 WebGL 支持。

| 操作 | 命令 |
|---|---|
| 重启 | `sudo systemctl restart robot-station-desktop` |
| 停止 | `sudo systemctl stop robot-station-desktop` |
| 关闭自启动并停止 | `sudo systemctl disable --now robot-station-desktop` |
| 恢复自启动并启动 | `sudo systemctl enable --now robot-station-desktop` |
| 卸载 | `sudo apt remove robot-station` |

升级时下载新版 .deb 并按相同步骤安装。回退时在旧包所在目录执行 `sudo apt install --allow-downgrades ./robot-station_0.1.0_amd64.deb`。外部录像和原开发目录均不归本包管理，卸载不会删除它们。浏览器的本地草稿会保留。请勿将数据存入 /usr/lib/robot-station。

## 与完整开发版的区别

桌面初版提供**真实本机环境与资源检查、本地视频回放、合成界面预演**。本机服务只读，没有操作密钥、设备接口或远程控制入口。包内 /usr/lib/robot-station/developer 保留工作台源码、服务脚本和适配代码供开发参考，运行时不会启动它们。不要以 root 身份运行开发版。

SONIC 容器、模型、MuJoCo、XRoboToolkit、PICO、Unitree SDK、ROS 2 和 GR00T 环境需另外部署。真机控制、实际采集、格式转换和模型推理不在本版桌面服务范围内。完整开发环境见 [项目文档](https://github.com/Curry-ZHR/Robot_Station_RBM#ubuntu-工作站部署)。12 GB 显存目标、实机安全验收、三件套离线安装和新手独立验收仍待完成。

[反馈问题](https://github.com/Curry-ZHR/Robot_Station_RBM/issues) 时请提供包版本和 Ubuntu 版本，删除任何凭据、私人地址和数据。
