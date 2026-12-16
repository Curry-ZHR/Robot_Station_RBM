# 交付范围与验收

2026-12-16 更新。交付物是 [Robot_Station_RBM 仓库](https://github.com/Curry-ZHR/Robot_Station_RBM) 一个链接。开发机从 main 分支和固定上游版本独立搭建，不再要求把 SONIC、XRoboToolkit 和 Robot Station 合并为单个安装包。统一离线包和后续 .deb 版本不再是交付前置条件，也无需为此催办。

- [开发机部署指南](workstation.md) 提供全部安装入口、源代码适配、必要外部资源、路径、自检、常驻服务与验证边界。
- [Desktop 0.1.0](../packaging/desktop/GUIDE.md) 保留为可选离线体验。校验记录见 [HANDOFF](../HANDOFF.md) 第 0L 节。
- 不随库提供模型凭据、第三方二进制环境、私有训练权重、个人采集数据、设备标定或机器人运动授权。用户从上游按许可获取。已有机载相机发布服务可继续使用，标准 V4L2 彩色输入有独立替代入口。
- 维护者更新时应核对 [脚本](../scripts/prepare_sonic.py) 中的提交与文件摘要，执行 [验证命令](workstation.md#8-逐项验收)，更新中英文 README 和版本记录。

当前已验证软件移植步骤和隔离测试。仍需在第二台全新开发机验收依赖解析、Docker 构建、GPU 适配和首次启动。12 GB 显存、PICO、相机、实机控制与真实策略性能须按目标设备独立验证。暂不将任何预演结果当作真机安全验收。

[旧计划存档](https://github.com/Curry-ZHR/Robot_Station_RBM/blob/73a3fb07e9ba2e738d711623ca638b35b134ca2d/docs/distribution_plan.md)
