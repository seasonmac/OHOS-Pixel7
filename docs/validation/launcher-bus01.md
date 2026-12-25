# bus01 桌面滑动与刷新率

Pixel 7 panther，OpenHarmony 7.0.0.39、6.1.162，启动 6ad134d8。亮度节点各轮前后均为 2521。Launcher PID 1851，RenderService PID 987。18 次左右滑动均返回 No Error，滑动前后 EntryView 保持焦点。两次请求 90 Hz 的面板 TE 均约 60 Hz，**高刷新率未通过**。本次只验证滑动期间的输出节奏和焦点，未识别桌面页码、画面内容或实体触控响应。

| 组别 | 实测 TE Hz | 硬件间隔数 | P95 ms | 最长 ms | 硬件长间隔 | 合成器 P95 ms | 合成器长间隔 | Launcher RSS KiB |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| a90 | 60.23 | 242 | 16.829 | 49.918 | 4/242（1.65%） | 16.805 | 4/243（1.65%） | 285768–287088 |
| b60 | 60.22 | 244 | 16.728 | 33.333 | 3/244（1.23%） | 16.837 | 1/246（0.41%） | 286088–287352 |
| c90 | 60.24 | 243 | 16.745 | 33.223 | 3/243（1.23%） | 16.787 | 3/244（1.23%） | 286904–288552 |

a90 第 4 轮，硬件完成相对命令发起后 764489 到 814407 μs，合成器 751053 到 800991 μs，两者均出现约 50 ms 间隔。b60 第 2 轮，硬件完成从 1054552 到 1087761 μs，期间合成器记录 1052912、1069333、1085993 μs。第 3 轮从 850647 到 883980 μs 同样只有硬件侧出现长间隔。后续同步采集 ATOMIC_COMMIT、DECON_FRAMESTART 和栅栏时间，以区分合成后等待与硬件重复显示。两组 90 档之间已有波动，不能据此判定 60 档能改善卡顿。

## 复测

使用 SDK 23 和同版 librender_service_client.z.so 构建 mode 工具。手机需息屏、当前 90 档，允许启动桌面和注入双向滑动。脚本在临时目录校验工具，三组间恢复 90 档并息屏。结束后确认亮度 2521、面板 90、Wi-Fi up、HDC 可达，进程未重启。

```bash
sh tools/graphics/cadence-build.sh
bash tools/graphics/launcher.sh "$SERIAL" out/launcher-new
python3 tools/graphics/launcher.py out/launcher-new
```

本机原始日志在 out/p2-launcher/series1/{a90,b60,c90}.log，结果为同目录 summary.json。每组 6 次，纵坐标 1250，横坐标 850 和 200 交替，速度 1200。先导组 a.log 观察到命令启动延迟，因此正式三组固定取命令发出后 550–1250 ms，按轮独立计算窗口内相邻间隔，排除滑动间空闲时间。时间基准来自 /proc/uptime，起点精度 10 ms，不用来计算输入延迟。

每 200 ms 读取事件环最近 110 条 TE 和 DECON_FRAMEDONE，按时间戳去重并核对跨窗口的 TE 计数连续性。合成器使用 RenderService 的 composer fps 时间戳。两路独立统计，窗口边缘可能相差一帧。长间隔定义为超过该组平均 TE 周期的 1.5 倍，P95 取升序第 ceil(0.95×N) 项。硬件完成覆盖整个屏幕，无法据此证明每次都呈现了新的桌面内容。EntryView fps 在该版本未返回窗口级时间戳。

## 显示提交与硬件时序复测

同一 bus01 启动 6ad134d8，再跑两套 90、60、90，每组 6 次，共 36 次滑动。亮度仍为 2521，Launcher 和 RenderService PID 仍为 1851、987。使用上面的复测命令，新脚本只传回事件名称、时间戳和 TE 计数，不保存缓冲区标识。日志及 summary.json 在本机 out/p2-launcher/series2 和 series3。series3 加入 PIPELINE_V1 标志，缺少分段数据时拒绝降级为基础统计。

| 组别 | TE Hz | 开始至完成中位 μs | 开始至下次提交中位 μs | 完成前已有新提交 / 可配对区间 | 未配对 | 长间隔次数（开始 / DSIM 完成 / DECON 完成） |
|---|---:|---:|---:|---:|---:|---:|
| 2 a90 | 60.23 | 4975 | 6837 | 0/245 | 0 | 1 / 1 / 1 |
| 2 b60 | 60.24 | 9965 | 7190 | 213/241 | 1 | 3 / 3 / 4 |
| 2 c90 | 60.24 | 4981 | 6752 | 0/246 | 0 | 2 / 2 / 2 |
| 3 a90 | 60.23 | 4980 | 7131 | 0/240 | 1 | 6 / 6 / 6 |
| 3 b60 | 60.23 | 9973 | 6823 | 227/243 | 0 | 2 / 2 / 2 |
| 3 c90 | 60.23 | 4979 | 7078 | 0/247 | 0 | 2 / 2 / 2 |

配对只按时间相邻关系。相邻两次 DECON_FRAMESTART 之间恰有一个 ATOMIC_COMMIT 和一个 DECON_FRAMEDONE 才计入中位数及提交次序。长间隔对三条时间线分别统计。DECON 长间隔附带的 DSIM 次数要求两端各有一条偏差不超过 1 ms 的 DSIM 完成记录，无法对齐时返回空值。没有验证每帧的内容或追踪缓冲区归属。

17 个 DECON 完成长间隔的具体分布如下。

- 14 个区间只有一次硬件开始和一次 DSIM 完成，下一次 PREPARE_FB 在区间内首次 TE 之后 184–3787 μs 才出现。下一步优先对齐合成器提交入口、获取栅栏等待及内核准备缓冲区的时间。这里没有直接采集栅栏，无法认定某一处为根因。
- 2 个区间的 ATOMIC_FLUSH 早于首次 TE 779 和 19 μs，仍到下一周期才记录硬件开始。事件为软件记录时刻，不能直接推定面板建立时间。
- series2 b60 第 4 轮相对起点 1207544 μs 处，DECON 完成间隔 33047 μs，其间有两次硬件开始及两次 DSIM 完成。保留该长间隔，但不能据此认定少显示了一帧。

真机 /vendor/lib64/libdisplay_composer_vendor.z.so 的 SHA-256 为 `2adcd5eb6802eff8a50c8d04331d71634a6d5fd03e1882d5a234119eb72efc93`。本地只读副本校验一致。HdiDrmComposition::Apply 在 0x14e90–0x14e9c 使用 5600000 ns 常量，在 0x14ed4 调用 clock_nanosleep，在 0x14ef0 以 flags=0 调用 drmModeAtomicCommit，符合[仓库补丁](../../ports/phone/composer/hdi_drm_composition.cpp.patch)。等待基准是上次阻塞调用返回时间，不能等同于硬件开始时刻。60 档 440/484 个区间在完成之前已有新提交，90 档为 0/978。两档 TE 都约 60 Hz，但扫描耗时存在稳定差异。未证明提前提交造成异常，延长固定等待还可能错过 TE，本次未改系统参数或部署新库。收尾已恢复 90 档和休眠，HDC 可达，Wi-Fi up。

## 合成器线程与同步栅栏

同一启动和亮度，按上文准备 mode，使用以下命令复测。

```bash
COMPOSER_TRACE=1 bash tools/graphics/launcher.sh "$SERIAL" out/launcher-trace
python3 tools/graphics/composer_trace.py out/launcher-trace
```

默认不启用内核跟踪。启用时每组创建独立的 tracefs 实例，只选取 composer_host 现有线程。捕获 ioctl、ppoll、clock_nanosleep 和 dma_fence_wait_start/end，设备侧仅导出线程号、时间、事件类型、系统调用号及 ioctl 请求码。退出时关闭并删除本次实例。主机按线程配对调用，拒绝记录数不一致、调用重叠、时钟不符、一次准备记录对应不到唯一的原子提交或提交内没有唯一配对栅栏等待的样本组。时间窗口仍为每次滑动命令发出后 550–1250 ms。

本机 out/p2-launcher/series4 使用 mono 时钟，准备记录与调用入口常相差约 8.5 ms，多条落在调用区间外，整套排除。改用 local 时钟，按每次 PREPARE_FB 必须落入对应 DRM_IOCTL_MODE_ATOMIC 的实际调用区间校验。未为对齐而平移数据。保留原始日志和 timing.json。下表单位为微秒，休眠指同线程进入原子提交之前最近一次跟踪到的系统调用为 clock_nanosleep。栅栏仅指该原子提交内部观测到的 DMA 等待，不能代表渲染端的所有等待。

| 组别 | 提交次数 | 入口到准备 P95 | DMA 等待 P95 / 最大 | 休眠次数 | 休眠 P95 / 最大 | DECON 长间隔 |
|---|---:|---:|---:|---:|---:|---:|
| 5 a90 | 250 | 384 | 11 / 22 | 223 | 5907 / 13590 | 2/244 |
| 5 b60 | 246 | 527 | 10 / 64 | 227 | 5946 / 15672 | 5/241 |
| 5 c90 | 250 | 467 | 11 / 20 | 229 | 6061 / 17027 | 2/244 |
| 6 a90 | 252 | 370 | 10 / 107 | 236 | 5440 / 9852 | 3/246 |
| 6 b60 | 249 | 464 | 10 / 104 | 220 | 5682 / 13970 | 8/239 |
| 6 c90 | 248 | 499 | 12 / 378 | 214 | 6429 / 13521 | 4/243 |

series5 和 series6 共 36 次滑动，1495 次准备与提交配对。24 个长间隔中有 21 个仅包含一次硬件开始，另外 3 个保留为未分类。以长间隔内第一次 TE 为零点，timing.json 的 long 字段记录相对微秒数。21 个可分类区间内，匹配的提交中 DMA 等待最长 15 μs。

- 12 次同一线程最近的 BINDER_WRITE_READ 返回已经晚于 TE。该时间戳不能区分发起端晚、IPC 排队或接收线程晚获调度，尚未确认对应的 Binder 事务。
- 5 次紧邻提交的 clock_nanosleep 跨过 TE。series5 c90 第 1 轮在 TE 前 12190 μs 进入休眠，TE 后 4837 μs 才返回，随后 23 μs 进入提交。不能把整个调用时间视为定时器设定时长。wake_minus_estimated_deadline_us 按上一次原子调用退出后 5600 μs 估算，未直接测量定时器到期或线程唤醒时间。
- 其余 4 次在 TE 前已进入提交，缓冲区准备记录晚于 TE。series6 c90 第 3 轮入口提前 2275 μs，准备晚 1467 μs，需检查提交内部进入准备阶段前的调度。

跟踪本身有开销，两套只用于定位，不与未跟踪组直接比较性能。下次优先核对 Binder 发送和接收时刻、定时器到期至实际运行的间隔。未更改同步栅栏或 5.6 ms 等待策略。结束后确认全局 tracing_on 仍为 0，实例数恢复 0，composer_host 和 RenderService PID 仍为 967、987，90 档、休眠、HDC 和 Wi-Fi up。

## Binder 请求与线程调度

同一 bus01 启动 6ad134d8，亮度 2521。以下实验沿用上文滑动路径和取样窗口。第一套按 90、60、90 切档。第二套保持 90 档，只在中间一组临时限制 composer_host 的 6 个 OS_IPC 线程使用 CPU 4–7，前后两组均可用 CPU 0–7。只接受初始掩码 ff，在中间组末检查 f0，退出时恢复 ff 并回读。未改调度优先级或默认配置。

```bash
COMPOSER_TRACE=2 bash tools/graphics/launcher.sh "$SERIAL" out/launcher-ipc
python3 tools/graphics/composer_trace.py out/launcher-ipc
COMPOSER_TRACE=2 COMPOSER_AFFINITY_AB=1 bash tools/graphics/launcher.sh "$SERIAL" out/launcher-affinity
python3 tools/graphics/composer_trace.py out/launcher-affinity
```

跟踪指向 composer_host 的非回复 Binder 请求和该进程线程的接收、唤醒与运行事件。通过事务号配对发送和接收，再按线程取原子提交前最近一次 BINDER_WRITE_READ 中的唯一接收事件。只统计等待期间有一次唤醒且能找到随后首次切入的调度区间。6 次读取在采集前已进入，按该线程首次 ioctl 退出前唯一接收事件和已配对的发送记录识别，单列在 partial_reads。事务号证明了发送与接收关系，未解码 IPC 负载，不能由此确定接口方法或内容。初次试验 series7 因 tracefs 不接受多次分段写入同一过滤条件而终止，已清理实例并改为单次写入。有效数据在本机 out/p2-launcher/series8 和 series9 的日志及 timing.json。

| 组别 | 掩码 | 配对提交 | 发送到接收 P95 μs | Binder 唤醒到运行 P95 μs | 休眠唤醒到运行 P95 / 最长 μs | 硬件完成 P95 ms | 长间隔 |
|---|---|---:|---:|---:|---:|---:|---:|
| 8 a90 | ff | 247 | 868 | 823 | 2007 / 7892 | 16.791 | 6/242 |
| 8 b60 | ff | 244 | 613 | 595 | 2148 / 10450 | 16.803 | 7/239 |
| 8 c90 | ff | 248 | 1457 | 1387 | 2092 / 10236 | 16.826 | 4/242 |
| 9 a90 | ff | 248 | 1339 | 1309 | 2096 / 17452 | 16.802 | 6/240 |
| 9 b90 | f0 | 247 | 1233 | 1202 | 1668 / 27006 | 16.752 | 3/242 |
| 9 c90 | ff | 251 | 615 | 577 | 2370 / 13121 | 16.811 | 2/245 |

两套 1485 次提交匹配的发送进程均为 RenderService 987，接收进程为 composer_host 967。TE 为 60.22–60.25 Hz。28 个长间隔中，12 个对应请求在区间内首次 TE 之后才发送，1 个在 TE 前发送、TE 后接收，7 个在休眠唤醒后等待调度期间跨过 TE。剩余 8 个不作归因。TE 是观测参考点，不能假定它就是应用提交的截止时间。

限制 CPU 后，休眠唤醒到运行的 P95 降至 1668 μs，但最长等待达到 27006 μs，长间隔数仍高于恢复后的对照。具体在 9 b90 第 2 轮，线程提前 10477 μs 唤醒，直到 TE 后 16529 μs 才切入。该策略未显示稳定收益，不纳入镜像。下次从发送侧追踪 RenderService 线程提交前的执行与等待。收尾复核全部线程掩码 ff，跟踪实例数 0，全局 tracing_on 0，90 档、休眠、Wi-Fi up、HDC 正常。

## RenderService 发送线程及优先级对照

同一 bus01 启动 6ad134d8，Launcher 1851、RenderService 987、composer_host 967，亮度 2521。series10、11、12 各 18 次滑动，分别对齐 750、744、749 次提交。3 套共 2243 次提交对应的 Binder 请求均从 CompThread_0（TID 1485）发出。相邻两次提交请求之间均有一笔来自同线程、目标为 composer_host 的中间请求，未解码方法名和参数。series10 未采回复，只作发送线程核对。日志位于本机 out/p2-launcher/series10、series11、series12，分析结果为 timing.json。

```bash
COMPOSER_TRACE=3 bash tools/graphics/launcher.sh "$SERIAL" out/launcher-sender
python3 tools/graphics/composer_trace.py out/launcher-sender
COMPOSER_TRACE=3 SENDER_NICE_AB=1 bash tools/graphics/launcher.sh "$SERIAL" out/launcher-nice
python3 tools/graphics/composer_trace.py out/launcher-nice
```

第 3 档跟踪加入发送线程的 Binder 调用、futex、epoll、ppoll、休眠与调度事件。核对发送线程号和 BINDER_WRITE_READ 区间，按事务号匹配接收，再取同一接收线程在该调用内向发送线程发出的唯一回复。回复时间为内核发出回复事件的时间。发送线程调度间隔取相邻提交请求之间配对的 sched_wakeup 到首次切入，可能包含多次唤醒。60 档如缓冲区准备早于上一帧完成，要求同一 DRM 调用区间包含本次 ATOMIC_COMMIT 才接受关联。

| 组别 | nice | 提交数 | 中间请求发送至接收 / 接收至回复 / 回复至调用返回 P95（μs） | 发送线程唤醒到运行 P95（μs） | 硬件完成 P95（ms） | 长间隔 |
|---|---:|---:|---:|---:|---:|---:|
| 11 a90 | 0 | 248 | 1435 / 720 / 249 | 542 | 16.740 | 4/243 |
| 11 b60 | 0 | 251 | 1420 / 770 / 327 | 599 | 16.757 | 2/242 |
| 11 c90 | 0 | 245 | 4095 / 975 / 191 | 432 | 16.782 | 6/240 |
| 12 a90 | 0 | 249 | 1840 / 629 / 190 | 733 | 16.790 | 2/243 |
| 12 b90 | -5 | 250 | 1354 / 524 / 314 | 914 | 16.822 | 4/244 |
| 12 c90 | 0 | 250 | 2072 / 733 / 522 | 775 | 16.810 | 5/243 |

在 series11、12 的 23 个长间隔内，以首次 TE 为参考。11 次当时提交请求已发出，7 次发送线程仍处于 futex 系统调用（arm64 编号 98），3 次处于中间请求调用，2 次在跟踪的调用之外。7 次 futex 中有 6 次在 TE 前已唤醒，TE 后才切入。series11 a90 第 1 轮有一次提前 2130 μs 唤醒、之后 3099 μs 才运行。仅凭 futex 调用无法确定等待对象，不能将 7 次都算成锁竞争。

series12 全程请求 90 档，仅中间组临时将发送线程的普通调度 nice 从 0 调到 -5。调度等待 P95 高于两侧对照，硬件长间隔次数介于两侧之间，未证明有稳定收益，不改默认设置。TE 仍为 60.22–60.23 Hz。退出后复核 CompThread_0 为 policy 0、prio 120，跟踪实例数 0、全局 tracing_on 0，亮度 2521，90 档、休眠、HDC 与 Wi-Fi 正常。后续应对齐唤醒来源及 RenderService 向合成线程交付任务的时间，单独核实面板 TE 时序。
