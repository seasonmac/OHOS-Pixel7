# hdr01 合成接收线程的 CPU 调度对照

2026-12-25，Pixel 7 panther，OpenHarmony 7.0.0.39、6.1.162，启动 e9782723。依据[发送和接收线程联合跟踪](hdr-submit.md#发送与接收端联合跟踪)，将提交前保护性休眠结束时的调度延迟按唤醒目标 CPU 分组。范围为所有能匹配到唤醒和切入的休眠，超过 10 ms 指唤醒事件至实际切入的时间差，不含原定休眠时间。

| 发送线程 nice | 目标 CPU 0–5 超时 / 样本 | 目标 CPU 6–7 超时 / 样本 |
|---|---:|---:|
| 0 | 3/339 | 87/424 |
| -10 | 0/400 | 47/418 |

目标 CPU 不一定是最终执行的 CPU。按 out/p2-release/inherit1/submit.json 的 runs[].wakes 筛选 stage=sleep，按 target 和 priority 分组，检查 wait > 10000。该相关性本身不能证明具体核心、频率或调度策略是根因。

## 同机验证

保持发送端 nice 0、GPU 下限 202000、VSync 默认调度和 5.6 ms 提交保护不变。使用同一签名四图像 HLG DevProbe，哈希及构建方法见[队列对照](hdr-queue.md)。默认六个 composer_host 的 OS_IPC 线程均可使用 CPU 0–7（ff）。实验仅在采样期间限制这六个线程使用 CPU 0–5（3f），每轮校验进程、线程集合、起止掩码和退出时恢复，其他线程保持原配置。采样期间不打开内核跟踪。需要八核心在线、USB HDC、无其他使用者操作、手机休眠且无已安装的 DevProbe。

```bash
src=tools/graphics/present
PACE_COMPARE=mask bash "$src/pacing.sh" "$serial" "$signed" out/p2-release/mask1
python3 "$src/pacing.py" out/p2-release/mask1 --mask --panel
PACE_COMPARE=mask-reverse bash "$src/pacing.sh" "$serial" "$signed" out/p2-release/mask2
python3 "$src/pacing.py" out/p2-release/mask2 --mask-reverse --panel
```

每套常规和唤醒各四次，每次 480 帧。每个组合两次合并 476 个应用提交间隔。显示间隔按对应窗口内相邻 DECON_FRAMEDONE 单独计数。长间隔阈值均为 25 ms。启动或拉回时调整尚未稳定，首帧仅作记录。

## 结果

每格按 ff → 3f 列示。原始记录在 out/p2-release/{mask1,mask2} 各子目录的 render.log、drm.log、frame.jpeg，汇总为各自的 summary.json。相同启动 ID、RenderService 1038、Launcher 1800、composer_host 913，IPC 线程号 1436、1457、2556、3344、940、941。

| 顺序 | 场景 | 应用 P95 ms | 应用长间隔 / 476 | 显示 P95 ms | 显示长间隔 | 渲染首帧 ms | RSS KiB 范围 |
|---|---|---|---|---|---|---|---|
| 原 | 常规 | 33.23 → 31.84 | 63 → 43 | 33.25 → 33.12 | 64/472 → 33/479 | 69、72 → 57、84 | 231580–233628 |
| 原 | 唤醒 | 32.84 → 30.88 | 60 → 36 | 33.22 → 33.14 | 62/474 → 30/480 | 81、53 → 71、46 | 233364–234436 |
| 反 | 常规 | 32.50 → 29.94 | 60 → 36 | 33.25 → 33.19 | 57/473 → 39/474 | 75、53 → 50、75 | 231856–232204 |
| 反 | 唤醒 | 32.25 → 30.02 | 55 → 32 | 33.23 → 33.15 | 51/475 → 34/474 | 52、80 → 76、82 | 234440–234724 |

16 次均完成，末帧灰阶和 HLG 载荷校验通过，TE 60.22–60.24 Hz。合计应用长间隔从 238/1904（12.5%）降到 147/1904（7.7%），显示长间隔从 234/1894（12.4%）降到 136/1907（7.1%）。两种顺序均有改善，显示 P95 仍接近两个刷新周期。该结果仅覆盖四图像 Vulkan HLG 负载，不推断其他 HAP 收益。退出后各轮均校验恢复 ff。未修改系统默认值。

## 桌面和视频对照

同一启动、同六个线程。按 ff、3f、3f、ff 顺序，分别允许 CPU 0–7 和 0–5。每组结束恢复 ff，前后检查线程集合。使用已有 out/p1-live/mode 和签名静音 1080p30 AVC DevProbe，HAP SHA-256 为 `8826edffe4be4a015510b567ffd814b10e5f935d7ffb60ff052d48e1c0381b18`。在仓库根目录用新输出目录复测。

```sh
LAUNCHER_MASK=1 bash tools/graphics/launcher.sh "$serial" out/p2-release/desk-mask2
python3 tools/graphics/launcher.py out/p2-release/desk-mask2 --mask >out/p2-release/desk-mask2/summary.json
VIDEO_MASK=1 bash tools/video/priority.sh "$serial" "$hap" out/p2-release/video-mask1
python3 -m tools.video.priority out/p2-release/video-mask1 --mask
```

desk-mask1 在滑动前未确认目标模式，退出并恢复，不计入数据。desk-mask2 增加有限次重读，每组六次滑动，亮度 2521。系统 90 Hz 档，面板 TE 60.23 Hz，未验证 90 Hz 实际输出。长间隔阈值取实测周期的 1.5 倍。

| 掩码 | DPU 长间隔 | DPU P95 ms | 合成 P95 ms | 桌面 RSS KiB |
|---|---|---|---|---|
| ff | 8/237 | 16.999 | 16.934 | 283568–284884 |
| 3f | 2/244 | 16.748 | 16.758 | 283560–285400 |
| 3f | 2/244 | 16.798 | 16.772 | 284156–284944 |
| ff | 6/241 | 16.867 | 16.890 | 282452–285208 |

桌面长间隔从 14/478（2.93%）降到 4/488（0.82%）。视频四轮均从 2 秒推进到 13 秒，两次截图色块不同，MFC 解码中断 29.98–30.07 Hz，TE 60.22 Hz，应用 RSS 193940–194480 KiB。视频显示间隔超过 50 ms 的次数从 4/578 降到 0/580，中位 33.211 → 33.214 ms，P95 49.794 → 49.746 ms。各轮 render.log、截图和 release.log 在 video-mask1 的分组目录。已确认解码实例归零、测试包卸载、线程恢复。

视频 P95 基本不变，少量短片样本不足以判定持续播放收益。静音片不验音画同步。维持默认调度，实际应用和重启后表现待测。
