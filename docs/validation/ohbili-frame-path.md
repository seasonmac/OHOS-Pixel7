# OHBili 二次渲染版逐帧定位

Pixel 7，OpenHarmony 7.0.0.39，6.1.162，bus01，启动 6ad134d8。使用[同步对照](ohbili-gpu.md)中的静音 AAC 编号片、40 ms 音频请求和 glFinish。仅安装隔离测试包。测试片 24 秒，1080p30。以 50 ms 为长间隔门限。

## 采样位置

- ready 是播放器从已出队的 MFC 输出创建 Ticket 的时间，晚于硬解器实际完成解码。
- submit 和 return 包围 OH_VideoDecoder_RenderOutputBuffer。解码输出属性携带 PTS，据此计算 30 fps 帧编号。
- acquire 是二次渲染线程进入 draw 函数、开始获取图像的时刻。draw 是发起 glDrawArrays 前。swap 是 eglSwapBuffers 成功返回。按成功提交的先后顺序关联解码和二次渲染事件。只适用于单次连续播放，无 seek、重建或前后台切换。
- scan 取扫描面首次读到对应测试编号的时间。仅比较相邻且连续的编号，排除跨号间隔。读回使用 DRM 平面查询，有轮询延迟，无法直接得到物理面板发光时间。应用侧和读回侧均用 CLOCK_MONOTONIC。
- 诊断日志每十帧写一次。检查批次完整、序号递增、PTS 对齐、提交先于获取、绘制先于读回。按原流程额外验证音频位置、视频完成、MFC、渲染窗口和资源释放。

## 复测

按[音频测试](ohbili-aac.md)设置 IJK_ROOT、IJK_CACHE 和 d。准备 out/p1-live 中与手机匹配的 RS 客户端库并运行 sh tools/graphics/cadence-build.sh。原始面板和 RS 档位均为 90。使用新目录，调试签装后仅测试本轮安装的 DevProbe。

```bash
IJK_FRAME_TRACE=1 IJK_GPU_SYNC=finish IJK_PCM_BLOCK_MS=40 IJK_PCM_TRACE=1 IJK_CLOCK=1 VIDEO_CLIP="$d/clock.mp4" bash tools/video/ohbili-build.sh
# 签装后
dir=out/p2-sink/path
mkdir -p "$dir"
for r in 60a 90a 90b 60b; do
  IJK_PANEL_MODE=${r%?} bash tools/graphics/present/scan.sh "$serial" "$dir/$r" ijk
  bash tools/video/release.sh "$serial" >"$dir/$r/release.log"
done
for hz in 60 90; do
  python3 -m tools.video.check_frame_path --mode "$hz" "$dir/$hz"{a,b}/run.log
done
```

每轮退出恢复 90 档并息屏。path/a、path/b 是正式对照前的调试轮，没有记录 TE，不混入档位统计。

## 档位交叉测试

同一个签名包按 60、90、90、60 档顺序播放，每轮独立进程。档位通过 RS 与面板属性双重检查，实际频率按测试窗口内 TE 计数增量和设备 uptime 估计。间隔单位 ms，各列 P95 分别取同一阶段相邻连续视频编号的间隔。音频偏差另用 check_sink.py 取所有有效编号，与 PTS 配对的样本范围稍有不同。

| 请求档位 | 两轮 TE Hz | 连续对数 | ready P95 | submit P95 | swap P95 | scan P95 | scan 超 50 ms | 音频绝对偏差 P95 |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| 60 | 60.237 / 60.155 | 972 | 51.917 | 34.817 | 38.718 | 49.970 | 48 (4.94%) | 25.373 |
| 90 | 60.213 / 60.190 | 969 | 52.367 | 34.143 | 38.933 | 50.979 | 81 (8.36%) | 28.936 |

ready 到 submit 的中位数分别为 99.831、99.855 ms。硬解输出到达时间有波动，播放器缓存后，1941 对 submit 间隔均未超过 50 ms。在 129 对 scan 长间隔中，仅 5 对的 swap 间隔也超过 50 ms，113 对的 submit 和 swap 间隔均不超过 40 ms。应继续查看提交后的合成、实际呈现与观察工具的时序。

门限敏感性也很明显。按 45 ms 计，60 和 90 档分别有 115、137 对，按 55 ms 计则为 11、14 对。129 对长间隔中，96 对的后一编号首次读回时最大轮询间隔至少为 16.667 ms。这个量包含调度、ioctl 和读回开销，不能排除观测误差。没有证据证明强制 60 档能解决用户看到的卡顿。两档均未测到 90 Hz。

## 延后交换缓冲区的对照实验

两轮 90 档。沿用上述构建命令，加上 IJK_PACE_TEST=1，在 out/p2-sink/pace 下使用 90a、90b 目录。该选项只接受隔离计时测试和 glFinish。按档位测试中绘制开始至 swap 返回的 P95 约 9 ms，设置一个 10 ms 的实验提交时间点。每帧从 acquire 开始计时，绘制及同步结束后，若尚未达到该时间点才等待剩余部分，再执行 eglSwapBuffers。此对照增加缓冲区持有时间，没有更改 PTS、解码或音频逻辑。实际等待会受线程调度影响。

| 90 档方案 | swap 间隔 P95 ms | scan 间隔 P95 ms | scan 超 50 ms | 音频绝对偏差 P95 ms | draw 至 swap 中位 ms | 扫描结束 RSS 中位 KiB |
|---|---:|---:|---:|---:|---:|---:|
| 原时序 | 38.933 | 50.979 | 81/969 (8.36%) | 28.936 | 5.177 | 294114 |
| 延后交换 | 36.101 | 49.758 | 45/974 (4.62%) | 22.631 | 10.158 | 295598 |

延后交换的两轮 TE 分别为 60.237、60.178 Hz。超过 50 ms 的连续对分别 20、25 对，其中合计 33 对的观察间隔至少为 16.667 ms。交换间隔更均匀，但每帧绘制至交换耗时中位数增加约 5 ms。该组后测，轮数少，未控制刷新相位，未覆盖高帧率和拖动，暂不将固定等待用于正常播放。建议下一步用显示侧逐帧时间戳校核轮询误差，再验证与实际 VSync 对齐的提交策略。

八轮均通过 MFC 释放检查。最终 RS 和面板已恢复 90 档，设备息屏、wlan0 up、原两个 OHBili 应用在，测试包、扫描临时目录和跟踪实例均已清理，内核日志未匹配 GPU reset 或 Mali 故障。原始数据在上述各目录 run.log、release.log，单测见 out/p2-sink/path/unit.log。
