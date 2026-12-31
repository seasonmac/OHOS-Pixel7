# hdr01 合成请求与线程调度

2026-12-25，Pixel 7 panther，OpenHarmony 7.0.0.39、6.1.162，启动 e9782723-faa7-460c-846d-5485c27b3bd4。沿用[四图像 HLG 测试](hdr-queue.md)的签名 DevProbe、默认 VSync 和 GPU 配置。RenderService 1038，发送线程 CompThread_0 1438，composer_host 913。前一阶段观察到大多数显示长间隔中等待的 Mali 栅栏在创建显示栅栏时已完成，本轮检查提交前的时序。

## 复测与证据

按上文构建、签名，手机睡眠且未安装 DevProbe。仓库根目录执行，每次使用新的输出目录。submit3 需要内核 tracefs 实例，prio1 需要能调整线程 nice 的开发权限。后者仅在采样子进程存续期间对目标线程操作，运行时请勿拔线或强制结束脚本。

```bash
src=tools/graphics/present
PACE_COMPARE=submit bash "$src/pacing.sh" "$serial" "$signed" out/p2-release/submit3
python3 -m tools.graphics.present.submit_check out/p2-release/submit3
PACE_COMPARE=priority bash "$src/pacing.sh" "$serial" "$signed" out/p2-release/prio1
python3 "$src/pacing.py" out/p2-release/prio1 --priority --panel
```

本机 out/p2-release/ 下各轮保留 render.log、drm.log、frame.jpeg、安装和卸载记录。submit1 和 submit3 各有四次 480 帧运行，顺序为常规、唤醒、唤醒、常规。submit1 未附带 CPU 信息。submit2 在运行期间编辑脚本，导致首轮取证未完成，已卸载测试包并排除此组。两组有效数据分别见 submit.json。

## 首个错过的刷新点

内核独立实例使用 local 时钟。复用[桌面跟踪](launcher-bus01.md)的接收线程、发送线程、Binder 事务号以及系统调用配对。检查事件数、线程身份、连续提交及 ATOMIC_FLUSH 在原子调用内。HAP 单调时钟窗口两端各内缩 30 ms，避免直接按异源时钟进行逐帧配对。以相邻 DECON_FRAMESTART 超过 25 ms 为长间隔，取上一次开始后 8 至 25 ms 的首个 TE 判断状态。同一次提交可能出现两次开始，分别观察到 3 次、1 次重复，未据此推断额外的 Binder 请求。跟踪有开销，仅用于定位。

| 采样 | 长间隔 | P95 ms | 尚未发送 | 等待接收 | 接收后准备 | 提交前休眠调用 | 已进入原子提交 |
|---|---:|---:|---:|---:|---:|---:|---:|
| submit1 | 117/942 | 33.236 | 45 | 3 | 3 | 51 | 15 |
| submit3 | 136/928 | 33.247 | 40 | 2 | 3 | 67 | 24 |

- 118 次在 clock_nanosleep 内跨过 TE，其中 103 次线程已经唤醒但尚未获得 CPU。相同条件下发送端另有 36 次、等待接收阶段有 4 次。休眠调用总耗时包含调度延迟。仓库的 5.6 ms 保护时间从前一次阻塞提交返回开始计算，不是要求每帧固定睡满 5.6 ms。
- submit3 中休眠与发送端跨 TE 的唤醒至运行中位耗时分别为 12.264、14.140 ms。74 次跨 TE 调度等待中，唤醒优先级均为 120，64 次目标 CPU 为 6 或 7。能匹配到切入优先级的 72 次也均为 120。全部 22317 条唤醒和切入记录中，261 条切入缺少附加 CPU 字段，保留时间，优先级按未知处理。空闲时接收线程 3344 的静态优先级为 98，不能据此判断提交时的优先级。

## 发送线程优先级对照

不启用内核跟踪，分别按原顺序与反向顺序交错运行。两套均使用四图像和相同的签名 HAP。常规启动或显式恢复后，在 36 次遥测采样前后核对 CompThread_0 的普通调度策略和线程号，对照为 nice 0，实验为 nice -10。每次都检查恢复为 0。首帧可能早于调整生效，仅作记录。没有改变 GPU 下限、实时调度策略或驱动保护时间。反向命令为

```bash
PACE_COMPARE=priority-reverse bash "$src/pacing.sh" "$serial" "$signed" out/p2-release/prio2
python3 "$src/pacing.py" out/p2-release/prio2 --priority-reverse --panel
```

下表均按默认值 → 实验值排列。每格应用统计为两次各 238 个间隔合并，显示统计按相同窗口内的 DECON_FRAMEDONE 单独计数，长间隔阈值均为大于 25 ms。分轮数据和 36 次遥测见本地 prio1、prio2 目录，summary.json 包括首帧时间和 RSS。

| 顺序 | 场景 | 应用 P95 ms | 应用长帧率 | 显示 P95 ms | 显示长间隔 | 首帧 ms | RSS KiB 范围 |
|---|---|---|---|---|---|---|---|
| 原 | 常规 | 34.37 → 32.32 | 19.3% → 11.8% | 33.29 → 33.22 | 94/478 → 52/474 | 66、105 → 84、57 | 231520–231880 |
| 原 | 唤醒 | 33.28 → 30.96 | 12.4% → 8.2% | 33.23 → 33.21 | 54/476 → 39/470 | 86、54 → 78、75 | 234100–234512 |
| 反 | 常规 | 33.00 → 33.18 | 11.8% → 14.5% | 33.24 → 33.24 | 70/464 → 65/474 | 109、63 → 73、65 | 231044–233008 |
| 反 | 唤醒 | 33.13 → 32.72 | 15.8% → 12.8% | 33.24 → 33.22 | 68/478 → 52/476 | 77、96 → 59、35 | 234216–235060 |

**结论**　合并两套，显示长间隔由 286/1896（15.1%）降至 208/1894（11.0%），应用长帧由 282/1904（14.8%）降至 225/1904（11.8%）。反向常规组的应用长帧率上升，显示 P95 始终在 33 ms 左右。TE 仍为 60.22–60.23 Hz。仅在这一 HAP 的唤醒场景观察到两套应用和显示长间隔率同向下降。保留系统默认值，在扩大到桌面和视频前，应检查改变发送线程优先级后，接收端休眠唤醒的实际优先级和调度延迟是否也改变。

16 次四图像运行均完成灰阶、HLG 载荷和优先级恢复校验，DRM 仍为 RX24、8 bpc。submit-end.log 记录最终发送线程 policy 0、prio 120，GPU 下限 202000，跟踪开关为 0，无残留实例，DevProbe 已卸载。启动 ID、HDC、RenderService 和桌面进程未变，手机已恢复睡眠，检查时未见本小时新增 cppcrash、jscrash 或 GPU reset。

## 发送与接收端联合跟踪

同一 hdr01 启动 e9782723，签名 HAP SHA-256 为 `4e01cce4ece98f0334c9e67e39bacf2beb84ceeab0dd3be93bfd89c99c4d3fc2`。在独立 tracefs 实例启动后才进入优先级采样子进程，在停止跟踪前先恢复线程。保持原有交错顺序，常规和唤醒各四次，每次 480 帧。每次核对启动、服务、发送线程、末帧灰阶和 HLG 载荷。按相同的窗口和交易配对规则，统计所有可确定唤醒与切入时刻的事件，包含正常帧。

```bash
PACE_COMPARE=inheritance bash tools/graphics/present/pacing.sh "$serial" "$signed" out/p2-release/inherit1
python3 -m tools.graphics.present.submit_check out/p2-release/inherit1 --inheritance
LAUNCHER_PRIORITY=1 bash tools/graphics/launcher.sh "$serial" out/p2-release/desk2
python3 tools/graphics/launcher.py out/p2-release/desk2 --priority >out/p2-release/desk2/summary.json
```

| 观测阶段 | 默认事件数 | 调整后事件数 | 唤醒到运行中位数 µs | P95 µs | 超过 10 ms 次数 |
|---|---:|---:|---:|---:|---:|
| 发送线程 | 2090 | 1871 | 68 → 46 | 1337 → 594 | 61 → 33 |
| 接收请求 | 919 | 937 | 10 → 9 | 25 → 100 | 0 → 3 |
| 接收线程提交前休眠 | 763 | 818 | 4360 → 3047 | 13149 → 10184 | 90 → 47 |

原始记录和汇总见 inherit1 各轮 render.log 与 submit.json。调度切换解析允许前一线程的优先级为负，本轮无缺失附加字段。上表默认组每个唤醒和切入的优先级均为 120，实验组均为 110。与发送线程同时变化的接收端优先级在实际事务中可观测，不能由此推断接收线程空闲时的策略。传递后接收请求阶段 P95 增大，休眠后的调度等待仍有长尾。首个错过的 TE 位于休眠唤醒到实际运行之间的次数由 90 降至 40。开启跟踪时长间隔为 181/918 → 96/933，不能与未跟踪组直接合并。

### 桌面滑动

先按[桌面测试说明](launcher-bus01.md)准备 mode 工具。保持 90 档、亮度 2521，跟踪关闭。按默认、调整、调整、默认顺序分别执行六次相同的交替滑动。desk1 使用了与旧亲和性测试重名的试验编号，第二组启动前退出并恢复，不纳入比较。修正编号后完整数据在 desk2/summary.json。四组 Launcher PID 1800、RenderService PID 1038 均未改变，TE 实测 60.23–60.24 Hz。长间隔阈值为 1.5 倍实测刷新周期。

| 组别 | nice | 显示 P95 ms | 显示长间隔 | 合成提交 P95 ms | 桌面 RSS KiB |
|---|---:|---:|---:|---:|---:|
| a90 | 0 | 16.779 | 4/243 | 16.791 | 282476–283788 |
| n90 | -10 | 16.833 | 4/242 | 16.736 | 282080–284052 |
| m90 | -10 | 16.774 | 3/243 | 16.812 | 283128–284360 |
| c90 | 0 | 16.824 | 5/243 | 16.752 | 282556–284892 |

默认 9/486，调整后 7/485，差异只有两个间隔。没有充分证据认为桌面滑动改善。

### 1080p30 静音 AVC

按[硬解测试步骤](video-mfc.md)准备带 24 秒本地 H.264 片源的专用 DevProbe。确认无其他播放任务、无同名安装且手机休眠。每轮单独启动播放器，确认前台焦点，采样两端检查进度、截图色块、解码器日志、设备节点和中断，退出后核对资源释放。

```bash
bash tools/video/priority.sh "$serial" "$signed_avc" out/p2-release/video1
python3 -m tools.video.priority out/p2-release/video1
```

测试包 SHA-256 为 `8826edffe4be4a015510b567ffd814b10e5f935d7ffb60ff052d48e1c0381b18`。video1/summary.json 记录四次均从第 2 秒红色推进至第 13 秒黄色，av_codec_service 928 持有 /dev/video6，H264 硬解 1920×1080，中断增速 29.91–30.01 次/秒。每轮退出均释放解码器。TE 60.22–60.23 Hz。以第二至倒数第二次遥测之间的相邻显示完成事件统计。片源为 30 fps，长间隔阈值取 50 ms。

| nice | 显示中位数 ms | P95 ms | 最大 ms | 超过 50 ms | 两次末次 RSS KiB |
|---|---:|---:|---:|---:|---|
| 0 | 33.209 | 49.806 | 66.329 | 2/582 | 194336、193756 |
| -10 | 33.212 | 49.807 | 50.153 | 1/582 | 194412、194356 |

显示事件不标识独立的视频帧。静音片源无法验证音画同步，本轮也未覆盖 OHBili 网络播放。视频 P95 几乎相同，结合桌面结果，维持原有系统优先级。后续优先调查提交前保护性休眠唤醒后未及时运行的原因，不直接删除防止重叠提交的保护。

收尾记录见 out/p2-release/inherit-end.log。发送线程恢复 policy 0、prio 120，GPU 下限 202000，未残留跟踪实例或本次临时目录。HDC 1071、桌面 1800、RenderService 1038 不变，Wi-Fi 在线，测试包已卸载，MFC 实例数归零，手机恢复睡眠。筛查未发现本轮新增 cppcrash、jscrash 或 GPU reset。
