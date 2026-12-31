# OHBili 二次渲染版 GPU 同步对照

Pixel 7 panther，bus01，OpenHarmony 7.0.0.39，6.1.162，启动 6ad134d8。沿用 [OHAudio 时钟对照](ohbili-aac.md#ohaudio-位置与画面编号对照)的 24 秒 1080p30 编号 AVC 和 48 kHz 双声道静音 AAC。两组均使用 40 ms 回调、IJK、MFC、NativeImage、同一线性 DMA-BUF 导入和 GLES 外部纹理路径。未覆盖用户的 OHBili。

原实现 glDrawArrays 后调用 glFinish，等待 GPU 完成再交换输出。候选检查 EGL_ANDROID_native_fence_sync 和三个函数入口，在同一线程建立同步对象、glFlush、复制栅栏 fd、销毁同步对象。通过 OH_NativeImage_ReleaseNativeWindowBuffer 将 fd 交给系统关闭，以便解码器重用输入槽前等待 GPU。没有有效 fd 仍调用 glFinish。获取输入帧时原有的生产者栅栏等待保留。

每连续成功提交 120 帧记录一次两组耗时的 P95。起点均在 glDrawArrays 前，第一组止于 glFinish 返回或栅栏导出完成，第二组止于 eglSwapBuffers 返回。两者测量的是渲染线程耗时。不能据此直接推算屏幕帧率或 GPU 执行时长。每轮只统计日志中完整的窗口。扫描输出和音频位置另按上文算法统计。每轮还记录两次应用文件描述符数和其中的 sync_file 数。

## 复测

按 AAC 报告准备 IJK_ROOT、IJK_CACHE、d 和测试片。使用在设备上没有同名 DevProbe 的空闲时段，每组开始前单独签装测试包。两次启动间确认硬解释放，每组结束后卸载临时包。

```bash
mode=finish  # 候选改为 fence
IJK_GPU_SYNC="$mode" IJK_PCM_BLOCK_MS=40 IJK_PCM_TRACE=1 IJK_CLOCK=1 VIDEO_CLIP="$d/clock.mp4" bash tools/video/ohbili-build.sh
# 签装后
dir="out/p2-sink/$mode"
mkdir -p "$dir"
for r in a b; do
  bash tools/graphics/present/scan.sh "$serial" "$dir/$r" ijk
  bash tools/video/release.sh "$serial" >"$dir/$r/release.log"
done
python3 -m tools.video.check_gpu_sync "$mode" "$dir"/{a,b}/run.log
python3 -m tools.video.check_sink "$dir"/{a,b}/run.log
```

## 结果

先 finish 后 fence，各两轮。渲染线程耗时取每轮前五个完整窗口，共十个 P95 的中位数。第六个窗口只在候选两轮均记录到，未计入耗时对比。每组观察到 987 个画面编号，按轮内相邻编号计算 985 个间隔。长间隔定义为超过 50 ms。RSS 取两轮扫描结束时的中位数。

| 方式 | 到同步返回 ms | 到提交返回 ms | 编号间隔 P95 ms | 长间隔 | 音画绝对偏差 P95 ms | RSS KiB |
|---|---:|---:|---:|---:|---:|---:|
| glFinish | 7.873 | 9.845 | 50.716 | 69/985 (7.01%) | 23.873 | 294954 |
| 原生栅栏 | 6.473 | 9.181 | 51.333 | 80/985 (8.12%) | 27.401 | 295280 |

候选两轮均有 720 次导出成功，每轮扫描前后应用 fd 均 68 个，其中 sync_file 4 个。原方案分别为 64→64 和 63→64，sync_file 均 0。四轮均通过时钟、MFC、AAC、画面编号及硬解释放检查。短测未见逐帧泄漏，未核实每个生产者槽的等待过程。结束后设备息屏，临时包与跟踪实例均已清理，两个原应用仍在，wlan0 up，内核环形日志没有匹配的 GPU reset 或 Mali 故障。

**保留默认 glFinish。** 同步阶段中位统计量减少约 1.4 ms，至提交返回仅减少约 0.66 ms。长间隔和音画偏差均未改善，不能将同步等待认定为长帧的主要原因。下一步应对齐帧到达、解码输出、合成和实际扫描时刻。两轮样本无法推断长播放稳定性。

完整候选用 `IJK_GPU_SYNC=fence IJK_PCM_BLOCK_MS=40 bash tools/video/ohbili-build.sh` 构建。未签名文件在 out/p2-sink/fence-full/OHBili-SecondaryRender-40ms-fence-unsigned.hap，SHA-256 为 6b80b75887f495f1fc242090025628f078d561fece5639e36591b29376f0e0d9，HAR/HAP 检查通过，未安装。未启用 IJK_GPU_SYNC 时不应用渲染补丁。
