# hdr01 的 Vulkan 交换链深度与缓冲区释放

2026-12-25，Pixel 7 panther，OpenHarmony 7.0.0.39、6.1.162，[hdr01](hdr-linear01.md)，启动 e9782723-faa7-460c-846d-5485c27b3bd4。沿用[上轮 HLG 节奏测试](hdr-pacing.md)的 1080×2292 A2B10G10R10 场景、默认 VSync 调度与 GPU 配置。只改变 DevProbe 测试窗口申请的交换链图像数。系统库和其他 HAP 不变。

## 复测

在仓库根目录准备好上轮的 SPIR-V，设置 serial 为本机 HDC 目标。先确认开发机处于睡眠、无已安装的 DevProbe、无活动跟踪或待保存的 trace。使用新输出目录。构建和签名各自输出的末行为 HAP 路径。

```bash
WITH_VULKAN=1 HDR_PROBE=1 PACE_PROBE=1 SHADER_DIR="$PWD/out/p2-present" bash tools/devprobe/build.sh
bash tools/devprobe/sdk-sign.sh "$unsigned"
src=tools/graphics/present
mkdir -p out/p2-release
bash "$src/queue.sh" "$serial" "$signed" out/p2-release/depth2 \
    steady-hlg wake-hlg3 steady-hlg5 wake-hlg steady-hlg3 wake-hlg5 \
    wake-hlg5 steady-hlg3 wake-hlg steady-hlg5 wake-hlg3 steady-hlg
python3 "$src/queue_check.py" out/p2-release/depth2 --matrix
PACE_COMPARE=depth PACE_PANEL=1 bash "$src/pacing.sh" "$serial" "$signed" out/p2-release/plain
python3 "$src/pacing.py" out/p2-release/plain --depth --panel
```

本地证据在 `out/p2-release/`。签名 HAP 的 SHA-256 为 `4e01cce4ece98f0334c9e67e39bacf2beb84ceeab0dd3be93bfd89c99c4d3fc2`。每次采集保留 render.log、drm.log、frame.jpeg。depth2/queues.json 保存逐帧队列事件及分组，plain/summary.json 保存关闭 HiTrace 的对照。早期 depth1 未记录消费序号，只用于核对请求和释放，不参与下表。

## 归因方法

每次完成 480 帧。唤醒场景先运行到第 121 帧，息屏两秒，唤醒后显式拉回原进程。每个场景两次，取第 121 至 360 帧，在两个 120 帧段内各统计 119 个提交返回间隔。合计每组 476 个间隔，长帧阈值为大于 25 ms。DPU 统计同时间窗内相邻 DECON_FRAMEDONE 间隔，分母随完成次数变化。它不能标识具体 HAP 帧或证明面板显示了每一帧。

在手机端对 graphic 跟踪按 RenderService 进程和线程过滤，保留队列号、序号、操作和单调时间。要求每帧的 Vulkan 取图和呈现调用分别完整包含一个 RequestBuffer 和 FlushBuffer，且全程唯一匹配同一队列。每组匹配 480 帧。按 FlushBuffer 的序号查找消费和下一次释放，排除中途重复提交、序号歧义、跟踪覆盖与进程变化。统计均使用函数入口时间，ReleaseBuffer 进入后才会加锁、归还缓冲区并通知等待者，不能把入口当作线程唤醒时刻。

## 开启 HiTrace 的结果

12 次均完成，TE 为 60.21–60.23 Hz。表中三个耗时为独立计算的中位数，单位 ms。“取图慢”栏为请求内出现同序号释放次数 / Vulkan 取图超过 10 ms 次数。

| 场景 | 图像数 | 提交至消费 | 消费至释放 | 提交至释放 | 取图慢 | 提交 P95 ms | 提交长帧率 | DPU P95 ms | DPU 长间隔 |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 常规 | 4 | 17.28 | 32.46 | 50.87 | 52/53 | 35.49 | 18.3% | 33.28 | 106/466 |
| 常规 | 3 | 15.04 | 23.47 | 38.82 | 52/53 | 33.51 | 17.4% | 33.25 | 79/478 |
| 常规 | 5 | 44.41 | 33.29 | 78.93 | 47/49 | 33.84 | 16.2% | 33.30 | 90/469 |
| 唤醒 | 4 | 17.48 | 32.08 | 50.50 | 48/49 | 34.97 | 15.3% | 33.29 | 85/476 |
| 唤醒 | 3 | 14.95 | 20.72 | 35.67 | 29/29 | 32.74 | 13.4% | 33.23 | 61/479 |
| 唤醒 | 5 | 31.42 | 31.58 | 63.25 | 26/28 | 33.36 | 11.3% | 33.23 | 59/476 |

- 2,880 帧均匹配到消费序号，未见这些帧的 DropBuffer。第八次在跟踪截止时另有一个未闭合操作，中心窗口内的配对完整。未观测到 DropBuffer 不能证明每帧都扫出。
- 261 次慢取图中 254 次的请求内出现同序号释放。从请求入口到释放入口中位 20.20 ms，之后到请求返回中位 0.39 ms。结合 graphic_surface 的 buffer_queue.cpp 中 ReuseBufferForBlockMode 等待和 ReleaseBuffer 归还空闲槽位的路径，优先排查缓冲区何时可复用。另七次不能这样解释。
- 释放线程为 RSUniRenderThre（1210）2,848 次和 render_service（1038）32 次。后续核对发现显示事件与 HiTrace 时间戳有固定偏移，撤回原先按最近显示完成事件计算的释放相位。上表 DPU 间隔在显示控制器自身时间域内计算，窗口边缘可能偏移一帧。
- 五图像的提交长帧率较低，但常规场景多出的占用时间主要发生在合成器取图前。三图像的收益主要在消费之后。三图像常规长帧数两次分别为 25 和 58，样本波动明显。

## 关闭 HiTrace 复测

保留 GPU、TE 和 DPU 采样。原始八次均完成，但最后一次常规四图像 TE 相邻计数差 3，间隔 49.912 ms。保留原数据，去掉 `--panel` 仅统计应用得到 plain/summary.json，四图像常规 P95 32.00 ms、57/476 长帧。硬件对照用同一 HAP 补采一次 `capture.sh "$serial" "$out" steady 64 4 hlg`（PACE_PANEL=1、PACE_SAMPLE=1），在 retry/ 下引用前七次，补采作为第八次。使用 `pacing.py out/p2-release/retry --depth --panel` 生成 retry/summary.json。下表使用补采后的完整配对，TE 60.22–60.23 Hz。

| 场景 | 图像数 | 提交 P95 ms | 提交长帧率 | DPU P95 ms | DPU 长间隔 | 两次渲染首帧 ms | show 至首帧 ms | RSS KiB |
|---|---:|---:|---:|---:|---:|---|---|---|
| 常规 | 4 | 32.92 | 13.9% | 33.23 | 61/475 | 52、82 | — | 233616、231740 |
| 常规 | 3 | 33.13 | 14.5% | 33.25 | 65/478 | 67、72 | — | 233812、231640 |
| 唤醒 | 4 | 32.40 | 12.8% | 33.21 | 53/472 | 59、100 | 59、100 | 234264、233432 |
| 唤醒 | 3 | 33.02 | 14.5% | 33.22 | 66/479 | 104、105 | 105、106 | 234284、234320 |

**保留四图像默认值。** 关闭跟踪后三图像没有稳定改善提交或显示长间隔。五图像未做关闭跟踪复验。下一步同步记录合成任务开始、提交和释放栅栏完成时间，区分合成排队与等待硬件完成。以上首帧从渲染开始计，不能代替应用冷启动时间。

两轮及补采均通过五档灰阶和末帧 48 字节 HLG 载荷校验。DRM 仍为 RX24、8 bpc，面板 HDR 和 90 Hz 未通过。end-retry.log 记录测试结束时启动 ID 未变、RS 1038、HDC 1071、桌面 1800、wlan0 up，未检出本时段 cppcrash、jscrash 或 GPU reset。DevProbe 已卸载，临时跟踪目录已清理，trace_clock 为 local、追踪开关和标签为 0、GPU 下限 202000，手机恢复睡眠。

## 显示栅栏复测

2026-12-25，同一启动、同一签名 HAP、四图像。启用 graphic 和 sync 跟踪，设备端过滤 DMA 事件，不保存 timeline 名称。跟踪前后须无其他事件开启。沿用上述构建方法，执行以下命令。

```bash
bash "$src/queue.sh" "$serial" "$signed" out/p2-release/sync2 steady-hlg wake-hlg wake-hlg steady-hlg
python3 "$src/fence_check.py" out/p2-release/sync2
```

四次均完成 480 帧及灰阶、HLG 载荷、队列和 TE 完整性检查。结果在 sync2/fences.json。取中心窗口内相邻 Exynos signaled 事件，要求同 context、序号连续、其间只有一次对应 init 和一对 Mali wait_start、wait_end。用 Mali 的 context、seqno 找到同一栅栏的 signaled。仅适用于这里观察到的串行事件序列，不能识别具体 HAP 图像的释放栅栏。

| 顺序 | 场景 | 超过 25 ms | 其中创建下一个显示栅栏已超过 16.667 ms | 帧开始与信号时间戳中位差 µs |
|---|---|---:|---:|---:|
| 1 | 常规 | 41 | 33 | 8401 |
| 2 | 唤醒 | 31 | 28 | 8402 |
| 3 | 唤醒 | 47 | 41 | 8402 |
| 4 | 常规 | 32 | 22 | 8403 |

940 个间隔的 P95 为 33.257 ms，151 个超过 25 ms。长间隔中，从上个信号到本次 init 的中位时间为 18.686 ms，init 到 Mali 等待开始为 90 µs，等待本身为 2 µs，等待返回到本次显示信号为 14.360 ms。分项中位数不能直接相加。全部等待 P95 为 6 µs，最长 1.460 ms。

**150/151 个长间隔在 init 时所等的 Mali 栅栏已完成，130 个甚至在上个显示信号时已完成。** 对这一负载，下一步应检查合成任务入队至显示提交之间的调度，以及是否重复等待刷新周期。此结果不能排除更早的 GPU 依赖。跟踪有额外开销，不用于宣称性能提升。

DECON_FRAMESTART 与显示信号按整段间隔序列唯一匹配，各轮扣除中位差后最大残差不超过 365 µs。该差值只说明两条事件流不能直接按最近时间归因，来源尚未确认。上述等待分解全程使用 HiTrace mono。sync2/end.log 确认手机恢复睡眠，HDC 和桌面进程不变，测试包已卸载，跟踪关闭、时钟恢复 local，未发现本时段新增崩溃或 GPU reset。

## hdr01 上滑后的 SDR 队列

2026-12-25，同一 e9782723 启动，使用[提前取图对照包](vulkan-present.md#hdr01-十位-sdr-取图与显示完成)的常规模式，四图像。上滑后 250 ms 检查原窗口，尽早启动跟踪。沿用本页的跟踪前置条件。

```bash
src=tools/graphics/present
bash "$src/queue.sh" "$serial" "$signed" out/p2-release/sdr1 swipe-37 swipe-64 swipe-64 swipe-37
python3 "$src/queue_check.py" out/p2-release/sdr1
```

四轮均恢复窗口、通过颜色和灰阶检查。每种格式完整匹配 480 次请求与提交，均无队列丢弃。RGBA8 取图超过 10 ms 为 0 次，10 位 SDR 为 59 次，全部在 RequestBuffer 期间观察到同一序号的 ReleaseBuffer 入口。59 次请求的中位时长为 22.214 ms，请求入口到释放入口中位为 21.778 ms，释放入口至请求返回中位为 0.301 ms。RGBA8 与 10 位从提交到释放入口的中位时长为 38.372 和 58.666 ms，DPU 完成间隔 P95 为 16.760 和 33.244 ms。记录见 sdr1/queues.json。

用 fence_check.analyze 分轮复核，第 2 轮 10 位 235 个显示栅栏间隔中 49 个超过 25 ms，49 个在创建显示栅栏时 Mali 信号已到。第 4 轮 RGBA8 为 1/238。第 1、3 轮未通过独立显示时钟唯一匹配，不合并推断。已定位慢取图时等待缓冲区归还，仍需区分消费、合成、提交及释放线程等待。退出后跟踪关闭、时钟恢复 local、测试包卸载、息屏。

### SDR 显示提交与旧缓冲区复核

复用上节四轮 hdr01 同机记录，执行 `python3 tools/graphics/present/fence_check.py out/p2-release/sdr1 --sdr`，结果为 sdr-fences.json。原始逐帧匹配在第 1、3 轮失败的原因是各多一个 DECON_FRAMESTART（10335492843 和 10381440606 µs）。两处均有对应 DONE_US，但与上一个帧开始之间没有 ATOMIC_FLUSH。新增模式单列这两次扫描，不推断其画面内容。按相邻帧开始之间恰有一次 ATOMIC_FLUSH 的序列匹配全部显示信号，保持原先的唯一性和误差阈值。四轮最大残差依次为 63、250、228、67 µs。原始 DPU 完成间隔统计不变。

| 格式 | 相邻 Exynos 信号间隔 P95 | 超过 25 ms |
|---|---:|---:|
| RGBA8 | 16.781 ms | 4/475 |
| 10 位 SDR | 33.266 ms | 94/475 |

10 位的 94 个长间隔中，显示提交所等待的 Mali 栅栏全部在显示栅栏初始化前发出信号，92 个在上一次显示信号前就绪。75 个从上次显示信号到下一次初始化已超过 16.667 ms。长间隔内驱动等待 Mali 栅栏的中位耗时 2 µs，最大 8 µs。只覆盖该显示提交的等待，不排除上游 GPU 开销。

按同一队列和序号回溯每次慢取图上一次使用的缓冲区，要求上次释放入口与本次等待期间的释放入口时间完全相同。59/59 次均已由 1038 线程进入消费流程，中位提前 43.832 ms，随后由线程 1210（同一启动下 /proc/1038/task/1210/comm 为 RSUniRenderThre）进入释放。58 次对应前 4 帧，1 次前 5 帧。该记录不能说明线程一直在执行或阻塞，也不能把两组事件逐个对应。后续跟踪消费后到释放前的合成工作和调度。

### SDR 释放线程调度

2026-12-25，hdr01，沿用 e9782723 启动、上节 f62e50ea 签名包和上滑复测流程。增加独立 tracefs 实例，只跟踪 RenderService 1038 下唯一的 RSUniRenderThre 1210 的调入、调出、唤醒，使用 mono 时间戳。结束时关闭实例并移除，主跟踪时钟恢复 local，开关和标签均为 0，测试包已卸载，恢复息屏。

```bash
d=out/p2-release/rss1
RENDER_SCHED=1 bash tools/graphics/present/queue.sh "$serial" "$signed" "$d" swipe-37 swipe-64 swipe-64 swipe-37
python3 -m tools.graphics.present.render_sched "$d" >"$d/sched.json"
```

四轮调度记录 2739、2448、2722、3751 条，均未覆盖。按线程切换划分 CPU 运行、已就绪等待 CPU、睡眠三类。唤醒事件不能将正在运行的线程切出。区间从消费入口到同一缓冲区的释放入口，只统计由 1210 释放且有消费记录的样本。不同缓冲区的持有期可以重叠，下表不代表整机 CPU 占用。时间为中位数，括号内为各状态累计时间占对应窗口总时长的比例。

| 区间 | 样本 | 运行 ms | 就绪 ms | 睡眠 ms |
|---|---:|---:|---:|---:|
| RGBA8 持有期 | 477 | 5.889（29.18%） | 1.433（6.80%） | 13.386（64.01%） |
| 10 位 SDR 持有期 | 475 | 22.829（64.43%） | 0.829（2.53%） | 8.243（33.04%） |
| 10 位 SDR 慢请求入口到旧缓冲区释放入口 | 65 | 14.362（77.63%） | 0.424（1.86%） | 3.986（20.51%） |

RGBA8 无超过 10 ms 的取图。10 位共 66 次，65 次在请求内按队列、序号和时间唯一匹配到 1210 的释放入口。第 2 轮第 148 帧取图 11.955 ms，RequestBuffer 仅 16 µs，无对应释放，单列在 other。就绪排队时间只占小部分，下一步拆分渲染线程上执行的合成操作。调度记录不能确定具体函数，也不能证明 CPU 时间全部用于当前缓冲区。

### SDR 渲染线程用户态采样

2026-12-25，hdr01 e9782723，沿用上节签名包与跟踪前置条件。仅采样 RSUniRenderThre，用户态任务时钟周期 1 ms，9 秒，CLOCK_MONOTONIC。记录执行位置和链接寄存器对应的库名及文件偏移，不采集栈内容。只统计 DevPace 的两个 VSync 段所在窗口。先导 pc1 仅有执行位置，正式 pc2 有调用位置。采样有开销，样本数不能换算为复制次数、数据量或精确帧耗时。

```bash
d=out/p2-release/pc2
RENDER_PROFILE=1 RENDER_SCHED=1 bash tools/graphics/present/queue.sh "$serial" "$signed" "$d" swipe-37 swipe-64 swipe-64 swipe-37
python3 -m tools.graphics.present.render_profile "$d"
```

真机系统 libc 和 Skia 的 SHA-256 见 pc2/libraries.sha256，分析器校验两者。服务器 out/panther/packages/phone/system/lib/ld-musl-aarch64.so.1 的 memcpy 与 memmove 共用地址，memcpy 的文件偏移范围 [0x9d7c0,0x9d9fc)。Skia 匹配 out/panther/diag162.ahotwpad/libskia_canvaskit.z.so，未剥离版本同 Build ID e1dc490da4d693cab9379ea9b397f69c。可执行段虚址减文件偏移为 0x1000。LR 文件偏移 0x2b4280、0x403a0c 加 0x1000 减 4 后，用 llvm-addr2line -f -C -i 解析调用点 0x2b527c、0x404a08。

| 格式 | 窗口内样本 | GrVkGpu::uploadTexDataOptimal 经 SkRectMemcpy | MakeRasterCopyPriv 经 SkData::MakeWithCopy | 其他复制 |
|---|---:|---:|---:|---:|
| RGBA8 | 1236 | 0 | 0 | 7 |
| 10 位 SDR | 2959 | 830 | 737 | 6 |

10 位两处共 1567 个样本（52.96%），分别在 GrVkGpu.cpp:1065、SkImage_RasterFactories.cpp:172。performance/panther/native-vk/rs/video.h 的 DrawPantherTexture 只接受 RGBA、RGBX、BGRA、BGRX 8888，10 位走位图回退，与采样吻合。下一步需验证 A2B10G10R10 DMA-BUF 的直接采样及 Skia 色彩类型，保持保护内容、生产者和释放栅栏及导入失败回退。此轮未改变渲染实现。测试包已卸载，跟踪恢复 local 和关闭状态，HDC、渲染进程未变。

### 十位线性纹理直接导入

2026-12-25，hdr01，启动 e9782723，OHOS 7.0.0.39，6.1.162。新增 pantherSample1010102 接口，独立于原 pantherSample。只用于输入，按 DRM 线性单平面、VK_FORMAT_A2B10G10R10_UNORM_PACK32 和 kRGBA_1010102_SkColorType 导入，沿用 DMA-BUF 复制文件描述符、内存类型检查和 Ganesh 释放回调。

使用 SDK 23。第三个参数是服务器 clean/.build/openharmony 下 third_party/skia/m133 的 include、src 头文件、modules/skcms 及 out/panther/diag162.ahotwpad 下 gpu.ninja 和 libskia_canvaskit.z.so 的本机同路径副本。第四个参数为已有的 libc++ 头文件、产品库和 hilog 内部头文件树。脚本验证 Skia 与设备哈希，测试二进制仅在临时目录运行。

```bash
bash performance/panther/native-vk/gan/ten_probe.sh "$serial" out/p2-gan10/retest out/p2-gan10 out/p2-fcodec/ohos
```

独立进程执行 1080×2292、行跨度 4352 字节，每帧变更三色梯度，交替使用不透明和预乘透明度（四档），叠加绿色底。源缓冲区 CPU 写入前后以 DMA_BUF_IOCTL_SYNC 同步，绘制后同步等待 GPU 完成，再读回目的缓冲区。8 帧全部像素的 RGB 通道与理论值最大差 1/255，输出 alpha 均为 255。长度不足和非四字节对齐的行跨度被拒绝，原 RGBA8 绘制、导入与读回通过。alpha.log 和 retest/run.log 结果一致，二进制 SHA-256 为 a981aef6c2975bc95544fab02e91defcfb394da3811cc32648422acf8683a8f9。

未接入 RenderService，未验证异步生产者与释放栅栏、HDR 色彩管理或应用性能收益。系统 libpanther_vk.so 仍为 2f566cd1 前缀，渲染服务 1038、HDC 1071 保持，内核日志未见 GPU reset。

## RenderService 10 位 SDR 候选构建

沿用 hdr01 同机基线。上节独立进程验证后，把导入分支接入 DrawPantherTexture。仅接受带 0079 元数据页标记、HW_RENDER、16 像素对齐行跨度、容量足够的 RGBA_1010102，要求输入 CM_SRGB_FULL、输出 sRGB。HDR 键 3–6、元数据读取失败、旧库缺符号或导入失败均回退，受保护内容仍由上层直接跳过。保留原有 acquire fence 等待。

服务器从 clean/.build/openharmony/out/panther 新建 rs10.XXXXXXXX 子目录，仅复制仓库 performance/panther/native-vk/rs/video.h 和 tools/graphics/present/build_rs10.py 到该目录。在 out/panther 执行以下命令，d 为新目录的相对路径。

```bash
python3 "$d/build_rs10.py" >"$d/build.log" 2>&1
sha256sum "$d/video.h" "$d/librender_service.z.so"
```

脚本限定已有 rsOwner.Hdm4lPrl 和 rsSnap.5pGEXOGM 输入，复用原任务截图对象，重新编译 rs_base_render_engine.cpp 并链接。该流程依赖已有对象。Mac 侧沿用上节头文件和库目录，在仓库根目录执行。

```bash
bash performance/panther/native-vk/gan/ten_probe.sh --library out/p2-rs10/check out/p2-gan10 out/p2-fcodec/ohos
python3 -m unittest discover -s tests -p test_rs10.py
```

| 文件 | SHA-256 |
|---|---|
| 真机 librender_service.z.so，与 rsSnap 相同 | 9ec332279e63d59a25d854e551464a04afe81ae38a307ac10f6f47f02b2127fc |
| video.h，上传前后相同 | a8e26da313b6a8fe05b8a4e40a5a1beec2ff4a56cd9a8cbe5185a199ffb1050d |
| rs10.RSvXteEN/librender_service.z.so，取回前后相同 | a41f466ee458318c53e50337726bd538ef935aa675189ac137aeaf81d3f80546 |
| 真机 libpanther_vk.so | 2f566cd1cd6f52a4cfce266967641143e23ba89abb886f93c05968699e99a310 |
| 本地 libpanther_vk.so，两次构建逐字节相同 | 3621f825e96f043338f746343a9a3f69d9eb1c3bc67da6af9adf7100abaa9737 |

SDK 23 llvm-readelf -d 和 llvm-nm -D 对比结果保存在 out/p2-rs10 下的 .deps、.imports、.exports 文件。两库 SONAME、NEEDED 和原导出均保留。Vulkan 仅新增 pantherSample1010102，显式保留 startSkia 可见性。渲染库仅新增 MetadataHelper::GetColorSpaceType 引用，已在真机 RenderService 映射的 /system/lib64/chipset-sdk-sp/libsurface.z.so 核实同名符号。主机桩测试覆盖新旧库和异常分支。仍待真机确认分支命中、画面、栅栏与帧时间。

## 10 位交换链离屏导入与颜色分流

同一台 hdr01、同一启动。使用 SDK 23，沿用上节 Vulkan 候选。第三个路径参数为本地保留目录结构的 OpenHarmony 产品头文件树，包含 out/panther/rsOwner.Hdm4lPrl/rs/rs_base_render_engine.ninja 及其头文件依赖。第四个路径还需 out/panther/commonlibrary/c_utils/libutils.z.so。着色器使用 out/p2-present 下已有的 vert.inc、frag.inc。

```bash
bash tools/graphics/present/rs10_queue.sh "$serial" out/p2-rs10/repeat \
  out/p2-rs10/tree out/p2-fcodec/ohos out/p2-gan10 out/p2-rs10/check/libpanther_vk.so
```

真机独立进程通过 Vulkan 交换链写入 NativeImage，等待队列空闲后获取缓冲区，执行同进程 IPC Parcel 写入和读回。探针从 video.h 提取 PantherLinearSdr10 原函数，用真实 SurfaceBuffer 和 MetadataHelper 测试，目标色域设为 sRGB。dladdr 核实 pantherSample1010102 来自临时目录的候选库。每轮三种色域各 32 帧，usage 0x308、行跨度 4352 字节，结果如下。

| 输入 | 色彩值 | Parcel 后键 | 两轮直接导入命中 | 像素验证 |
|---|---|---|---|---|
| sRGB | 0x230201 | 1 | 64/64 | 全帧 RGB 最大误差 0，alpha 均为 255 |
| PQ | 0x240404 | 1、3、4 | 0/64 | 仅验证排除 |
| HLG | 0x240504 | 1、3、4 | 0/64 | 仅验证排除 |

sRGB 每帧用候选库导入至 Skia，绘制并同步读回 1080×2292 RGBA8，逐像素检查五条灰阶及第 30 帧变化的矩形。日志在 out/p2-rs10/parcel.log 和 repeat/run.log，探针 SHA-256 为 d2889bb04bf6be9f691212869d08668db3de26c35ee6fef19ac376f2d2f39fe4。另有未序列化的预检 run1.log，其键列表还包含 12。临时目录已清理，系统两库哈希不变，RenderService 1038、HDC 1071 未重启，内核日志未见 GPU reset。

本项未加载候选 RenderService，未覆盖跨进程异步栅栏、实际输出色域选择、HDR 回退绘制、桌面上屏及帧时间收益。
