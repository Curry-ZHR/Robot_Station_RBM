# Robot Station 安装入口

| 需求 | 下载和操作 | 成功标志 |
|---|---|---|
| 在新开发机运行源码 | [Ubuntu 22.04 开发机逐步部署](docs/workstation.md) | 正式网页 9999、健康检查和所选模块的依赖检查通过 |
| 体验界面或播放本地 MP4 | [Ubuntu Desktop 0.1.0](packaging/desktop/GUIDE.md) | 本机 18081 打开离线首页 |
| 在 Mac、Windows 或 Linux 上试界面 | [Python 静态预览](README.md#快速预览无需机器人) | 18080 地址带 preview=1，界面显示合成预演 |
| 接入已有开发机 | [本机、SSH 隧道或私网访问](docs/workstation.md#5-首次配置与正式网页) | 正式页面能读取对应工作台快照 |

首次开发部署按 [工作站指南](docs/workstation.md) 从 §1 执行，按需选择 §4、§6 和 §7。各步含固定上游版本、安装脚本、实际文件位置和验证命令。无需安装桌面包，也不需要原 4070 的 HOME 目录。

安装后看 [首次使用 SOP](FIRST_USE_SOP.md)。检查软件依赖与真机联调分开验收。不要用旧机器的授权或凭据在新机器接管机器人。

[历史一体包方案](https://github.com/Curry-ZHR/Robot_Station_RBM/blob/73a3fb07e9ba2e738d711623ca638b35b134ca2d/INSTALLATION_SOP.md) 仅供追溯，已退出当前交付范围。
