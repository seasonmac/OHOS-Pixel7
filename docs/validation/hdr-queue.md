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
- 释放线程为 RSUniRenderThre（1210）2,848 次和 render_service（1038）32 次。各组释放入口至此前最近一次显示完成的时间差中位数为 3.84–4.98 ms。只按单调时钟取前后都有显示事件的样本，不据此推断硬件栅栏归属。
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
