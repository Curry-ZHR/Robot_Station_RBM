# Robot Station 的 RTC 仿真验证

更新于 2026-12-16。适用于 Isaac-GR00T 51d4c89 的 unitree_g1_sonic 模态及 SONIC 994 输入、29 输出的 model_decoder.onnx。全程只向固定基座 MuJoCo 写入动作。没有 DDS、真实控制器动作端口或真机输出选项。

## 快速使用

新机安装、固定提交、Python 3.12 和路径变量请先看 [工作站安装第 7 节](workstation.md#7-可选的-gr00t-与-rtc)。本文中的原工作站路径请按实际目录替换。

1. 工作站需有同级 sonic_deploy、Isaac-GR00T 及其 .venv、SONIC 模型和头文件、uv 与 g++。从 Robot Station 根目录运行 `bash apps/setup_rtc.sh`。额外依赖放入 apps/.runtime/rtc/deps。更换 SONIC 时需重新生成映射并确认初始 token 匹配。
2. 在网页选择仿真模式，进入推理工作台。保留“模拟策略”，输入任务指令，点击“运行 12 个动作块”。无需启动真机、PC Service 或 G1 控制器。模拟策略只验证链路，不理解任务。
3. 数据集留空时使用合成 RGB 图像和当前 MuJoCo 身体状态。填写 SONIC outputs 下的 v2.1 数据集目录名和片段编号，可读取录制片段，需覆盖 0 至 4.4 秒。按最近帧匹配 400 ms 观测点，检查帧率、时间戳、片段编号和原始相机对应。回放为开环输入。应先确认录制数据可交给所选服务处理。
4. 观察请求耗时、执行频率、动作块数量、关节误差和限幅记录。12 块共 260 个物理反馈帧，约 5.2 秒，另计初始化。检查连接只探测协议和依赖。启动时重新确认，结束后关闭客户端。停止按钮终止本次隔离工作进程。
5. 每个任务的状态、日志和逐帧追踪位于 apps/.runtime/console/rtc 下。追踪包含本次请求编号、观测帧号、动作块序号、局部偏移、token、关节目标与反馈。任务指令保留在本地 request.json。该目录不纳入 Git，交付前注意数据权限和容量。

## 本机与另一台推理机

正式入口为工作台的 `/#inference`，选择仿真模式和 GR00T N1.7。Mac 上通过已有隧道打开 http://127.0.0.1:12947/#inference 时，“本地”仍指 4070。带 `?preview=1` 的页面只在浏览器内演练，不能发起模型请求。模拟策略单独列出，不会按 prompt 推理。真实服务未配置时会说明原因，不会自动切换到模拟。

### 1. 在推理机启动模型服务

使用已部署的 Isaac-GR00T 51d4c89 环境、对应 GPU 与本地训练好的 unitree_g1_sonic 检查点。将同版本的 `apps/rtc_policy.py`、`apps/rtc_target.py`、`apps/rtc_sim.py` 放在同一目录。已有的安全环境应为两端进程提供相同的非空 `RS_RTC_TOKEN`，不要填在网页、命令行、日志或仓库里。以下例子在项目根目录执行，替换路径、网卡 IP 和模型标识，两条启动命令二选一。

```bash
export GROOT="$HOME/workspace/Isaac-GR00T"
export PYTHONPATH="$GROOT${PYTHONPATH:+:$PYTHONPATH}"
export HF_HUB_OFFLINE=1
# 运行在 4070，默认只监听 127.0.0.1
"$GROOT/.venv/bin/python" apps/rtc_policy.py --checkpoint /path/to/g1-checkpoint --model-id g1-v1 --port 5550
# 运行在另一台推理机，显式绑定该机的内网 IPv4
"$GROOT/.venv/bin/python" apps/rtc_policy.py --checkpoint /path/to/g1-checkpoint --model-id g1-v1 --bind 10.0.0.9 --port 5550
```

需要工作站能访问目标 TCP 端口。服务拒绝 0.0.0.0、组播、链路本地等地址。仅在可信、隔离或已有加密保护的网络内使用，ZMQ 自身不加密图像、指令和认证信息，令牌也不能证明服务端身份。仅授权可信推理进程占用的端口。不要面向公网开放。普通 PolicyServer 缺少 rtc_status，需使用本项目扩展。每个服务一次只处理一个 RTC 序列。

### 2. 让 4070 工作台进程获得配置

| 服务环境变量 | 设置 |
| --- | --- |
| RS_RTC_MODEL | 与服务的 --model-id 完全相同，例如 g1-v1。本地和远端共用这一预期模型名 |
| RS_RTC_TOKEN | 通过现有安全环境注入，与服务端一致。不会作为网页参数或写入请求文件 |
| RS_RTC_PORT | 默认 5550。表单显式端口优先，范围 1 到 65535 |
| RS_RTC_ALLOWED_TARGETS | 本地不需要。远程需逐项授权数值 IPv4 和端口，例如 `10.0.0.9:5550,10.0.0.10:6001`。留空拒绝所有远程目标 |
| RS_RTC_RAW | 可选。任意一端设为 1 以禁用协商压缩 |

本机使用用户级 `robot-station.service`。将以下非敏感项交给该服务的环境配置，例如通过 `systemctl --user edit robot-station.service` 添加。令牌仍由已有的受保护环境提供。仅在普通终端 export 不会改变正在运行的服务。

```ini
[Service]
Environment=RS_RTC_MODEL=g1-v1
Environment=RS_RTC_PORT=5550
Environment=RS_RTC_ALLOWED_TARGETS=10.0.0.9:5550,10.0.0.10:6001
```

授权新地址时，把实际 IPv4 和端口追加到同一行并保留原有条目。确认没有控制、采集或其他活动任务，在维护窗口运行 `systemctl --user daemon-reload` 与 `systemctl --user restart robot-station.service` 使主管进程取得新环境。整站重启会影响其他后台组件。此处仅提供操作说明。本轮部署未配置这些变量或新凭据。

### 3. 在正式页操作

1. 选择本地或远程，填写端口。远程输入例如 `10.0.0.9` 或 `gpu.lab`，不带 URL、协议或路径。主机名须由 4070 唯一解析到授权的 IPv4。每个任务只解析一次，核对后锁定数值地址。IPv6 暂不支持。未授权时会阻止连接并提示授权方式。
2. 检查连接只发起握手，验证协议、服务类型、加载状态、模型名、相机和 RTC 参数，成功后关闭。切换地址后重新检查。运行时再次握手。最近任务面板显示实际目标、解析地址、请求 ID 和失败原因。
3. 填写任务指令，先用合成观测运行 12 块。仅在确认数据可传给目标后填写录制数据集和片段编号。成功只表示收到合规动作并执行完隔离仿真，不表明模型完成了语义任务。现场相机仅监看。停止会终止本次仿真及客户端进程，不关闭独立模型服务器。
4. 浏览器断开与推理服务断开是两回事。有限任务在 4070 上运行，关闭页面不会作为停止命令。需要中止时点击停止并核对状态。握手收发超时 2.5 秒，启动阶段含依赖加载、DNS 和录像预处理另有 45 秒等待上限，首块收发超时 2 秒、父进程等待上限 3 秒。首块校验后开始仿真计时，后续保留 160 ms 冻结窗口。断连、过期或非法动作会使任务失败，不自动重试或更换策略。

### 接口与兼容性

API 1.11.0 使用 `POST /api/v1/console/inference/commands`，沿用操作权限、CSRF、幂等键和版本检查。外层 mode 仅允许 sim。以下是 start 的 payload 示例。connect 可省略 task、dataset 和 episode，且不会发送观测。stop/disconnect 使用空对象。HTTP 202 仅表示已接收。轮询 snapshot.model 查看状态，ready 仅代表本次探测通过，completed 需结合 mock、fixture 判断服务类型。supports_targets 表示后端已支持目标字段，remote_configured 表示两项模型环境已存在，remote_allowed 仅说明已配置有效授权列表，不保证当前地址一定获准。

```json
{"provider":"groot","action_schema":"sonic-rtc-v1","location":"remote","host":"gpu.lab","port":5550,"task":"拿起蓝色积木","dataset":"","episode":0}
```

旧请求缺少 location、host 和 port 时仍用本机回环与 RS_RTC_PORT。provider=mock 不接受地址。两种 GR00T 目标都经过 console_inference.Inference → rtc_worker.policy_loop → 官方 PolicyClient，使用同一 ZMQ REQ/REP 与 MsgPack 协议。rtc_status 和 get_action 复用同一个客户端。task 去除首尾空白后以 `observation.language["annotation.human.task_description"] = [[task]]` 发送，附上 video 和 state，options 携带 run、seq、request_id 和 config。服务端 RTCPolicy 还原观测并调用 native_action。回复的动作及元数据进入 verify、validate_chunk 和逐帧仿真。

新服务可在 rtc_status 声明 `video_encodings=["zlib-rgb-v1"]`。仅协商成功且压缩有效时，客户端在 options 标记 video_encoding 并将每路 RGB 替为无损 zlib 字节。服务端按固定尺寸限长解压，校验后传入 GR00T。旧 RTC 服务未声明该能力、旧客户端未发标记，或任一端禁用时，使用原始 ndarray。动作编码不变。回退只需任一端设置 RS_RTC_RAW=1 并重新加载该进程。旧版服务仍只绑定回环，直接远程监听需更新服务端或沿用已有私有隧道。

- 官方 G1 配置默认只使用 ego_view。模拟策略测试三路 RGB。真实模型使用检查点声明的视角，腕部命名根据声明匹配。输入为 uint8 [1,1,480,640,3]、分组 float32 状态和嵌套任务文本。处理器负责归一化与解码。
- 仅支持绝对 SONIC 动作。输出为 float32 [1,40,64] 和两组 [1,40,7]。手部只校验和封包，未模拟抓取。动作通过 SONIC v4 内存包、真实 ONNX CPU 解码器与官方关节映射送入固定基座模拟器。每帧积分 10 次，每次 2 ms。固定基座无法验证平衡或步态。
- 模型服务缓存上一块归一化动作，向 N1.7 原生 action head 传递 40 帧预测、20 帧重叠、8 帧冻结、3.0 渐变率。首块完成后启动仿真时钟。每 20 帧异步请求，重叠前 8 帧继续消费旧块，检查冻结前缀后从新块第 9 帧开始。任务序号、请求编号、数值或维度错误、160 ms 超时、执行落后一个周期、无反馈即停止。不会持续重放最后一帧。时间预算是当前仿真参数，待按真实模型延迟评估。

## 回归

从项目根目录执行。仅运行合成测试和本地回环，模型头测试替换学习层，未加载训练权重。

```bash
node --test apps/tests/*.mjs
cd apps
PYTHONPATH=.:tests .venv_conversion/bin/python -m unittest test_console_runtime test_console_access test_dataset_conversion
PYTHONPATH=.:tests .venv_collection/bin/python -m unittest test_collection_pipeline.CollectionPipelineTests.test_http_record_save_discard_recovery_playback_and_hdf5
export GROOT="$HOME/workspace/Isaac-GR00T" SONIC="$HOME/workspace/sonic_deploy"
PYTHONPATH="$PWD:$PWD/.runtime/rtc/deps:$SONIC:$GROOT" CUDA_VISIBLE_DEVICES="" NO_ALBUMENTATIONS_UPDATE=1 "$GROOT/.venv/bin/python" tests/rtc_checks.py
```

## 验证记录

2026-12-16 在 RTX 4070 上完成下表检查。原始录制未被写入。没有加载已训练的 G1 任务权重。

| 验证范围 | 实际结果 | 边界 |
| --- | --- | --- |
| 转换与服务 | 后端 34 个测试通过，含 17 个转换测试。前端 27 个测试通过 | 合成片段，真机样本仍待确认 |
| 采集与回放 | 官方导出器使用独立回环合成输入，完成保存、舍弃、服务恢复、三路视频检查与 HDF5 转换。第 0 段输入 RTC 跑完 3 块共 80 帧 | 该短片按 5 fps 录制，测试使用 chunks=3 |
| RTC 测试 | 8 项通过，其中包含官方 N1.7 动作头 CPU 冻结与渐变、乱序、非法动作、缺失相机、超时、取消及反馈异常 | 学习层用固定输出替代，未验收训练效果 |
| 重启后 HTTP 测试 | Mac 通过 12947 提交模拟任务，返回 202，最终 completed。12 个独立请求，260 条连续反馈，各含 64 维 token、29 维目标与实测值。执行 49.95 Hz，最大帧间隔 27.29 ms | 模拟策略含 35 ms 固定延迟。模型请求均值 47.43 ms，范围 45.45 至 49.50 ms。此值不预测真模型延迟 |
| 动作偏差 | 46 帧发生限幅，累计 55 个关节样本，峰值误差 0.9431 rad，末帧最大误差 0.1117 rad | 需检查固定基座约束、解码器初始 token 与 PD 参数。不能据此部署真机 |
| 显卡 | Ubuntu 22.04，内核 6.8.0-149，NVIDIA 580.196.07，容器可见 GPU。PyTorch BF16 512×512 矩阵运算正确 | 不代表 12 GB 显存足够装载完整 N1.7 |

首次同进程测试曾因调度阻塞而停止，最终使用独立进程完成策略通信。重启后的运行编号为 `10db86eba0cb49adab4084a085398605`，追踪目录为 `apps/.runtime/console/rtc/ad2595136a1a4a2dad25c3b01b469461/`。该目录只存在于验证机。

## 1.11.0 受控回归与跨机验收

在 4070 的 apps 目录中使用现有依赖，运行以下回环回归。HTTP 入口使用临时假驱动、独立状态目录及内存令牌，不依赖正式站点配置。跨机测试脚本只在指定的第二台机器上临时启动假服务，并通过已有 SSH 连接调用 4070 上的隔离测试，不改网络设置。第二台机器需要现成 Python、numpy、msgpack、pyzmq。请将示例路径与 IP 换成实际值。

```bash
export SONIC="$HOME/workspace/sonic_deploy" GROOT="$HOME/workspace/Isaac-GR00T"
export PYTHONPATH="$PWD:$PWD/tests:$PWD/.runtime/rtc/deps:$SONIC:$GROOT"
export CUDA_VISIBLE_DEVICES="" HF_HUB_OFFLINE=1 NO_ALBUMENTATIONS_UPDATE=1
"$GROOT/.venv/bin/python" tests/rtc_checks.py
for c in local legacy probe auth mock nan late drop unreachable stop builtin; do
  "$GROOT/.venv/bin/python" tests/rtc_e2e.py "$c" || break
done
# 以下一条在第二台机器上的项目根目录执行
python3 apps/tests/rtc_cross_host.py 10.0.0.9 user@workstation /workspace/robot_station/apps --sonic /workspace/sonic_deploy --groot /workspace/Isaac-GR00T
```

2026-12-16 的验证结果如下。

- 27 个前端测试、14 个控制台测试、12 个 RTC 检查及 11 个隔离 HTTP 场景通过。包含官方 PolicyClient 和 PolicyServer 的原始与无损压缩往返、实际 Gr00tPolicy 观测校验和 VLA 文本转换，学习层及处理器使用替身。旧服务缺少压缩能力及旧请求缺少地址字段均验证通过。NaN、认证失败和错误服务类型未执行动作。第二块断连或延迟时在 28 帧后停止。
- 跨机从 4070 到 Mac，使用合成画面、分组状态和中英文任务。最初单路原始 RGB 首块约 1002 ms，第二块超时。三路压缩测试有成功也有超时，最后三次分别执行 28、260、148 帧，只有中间一次完成。完成的一次 12 块耗时 98.19 至 135.16 ms，均值 116.49 ms，仿真 49.93 Hz。两端 12 个请求 ID 完全一致，逐帧核对返回的 token 和 29 维仿真反馈。未放宽 160 ms 安全停止。
- 此测试只有有限的 5.2 秒仿真和合成图像。自然图像压缩比、实际推理延迟、长时间运行、真实权重、现场相机和 G1 均未验收。当前链路未达到跨机稳定运行要求。
