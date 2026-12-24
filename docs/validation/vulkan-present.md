# Pixel 7 Vulkan 图形管线与提交节奏

2026-12-25，panther optical02，OpenHarmony 7.0.0.39，内核 6.1.162，启动 81ef725f。普通 DevProbe 调试 HAP，SDK 23，未增加应用权限。初版 120 帧探测与下列 480 帧对照分开，不混入统计。

## 真机结果

三次独立进程均在 Mali-G710 使用 XComponent、VK_OHOS_surface、FIFO 及 4 张 RGBA8 UNORM 交换链图像。每次绘制 480 帧，每帧使用顶点与片段着色器绘制全屏三角形，按画面位置生成四色区，中心标志按段内帧号从黑变白。每帧执行 acquire、draw、submit、present 和 fence 等待。应用区域为 1080×2292，系统截图为 1080×2400。三次完成后的截图各核对四个色区及白色中心，5 个 16×16 像素块逐通道误差均不超过 12。

| 记录 | 系统 VSync 周期 ms | 渲染线程开始到首次 present 返回 ms | 完成后进程 RSS KiB |
|---|---:|---:|---:|
| a1 | 16.62360 | 85.438 | 236656 |
| a2 | 16.60925 | 65.160 | 235864 |
| a3 | 16.58725 | 83.404 | 236448 |

每轮在同一交换链按 A、B、B、A 顺序各绘制 120 帧。A 直接提交，B 每帧先请求 OH_NativeVSync 回调。时间取 vkQueuePresentKHR 成功返回后的单调时钟。每段只统计内部 119 个间隔，P95 使用向上取整的第 95 百分位。单位为毫秒。

| 方式 | 间隔数 | 中位数 | P95 | 最大 | 小于 5 ms | 超过 25 ms | 超过 50 ms |
|---|---:|---:|---:|---:|---:|---:|---:|
| A | 714 | 7.824 | 16.000 | 20.742 | 300 | 0% | 0% |
| B | 714 | 16.614 | 19.319 | 23.715 | 0 | 0% | 0% |

VSync 减少密集提交，P95 增加 3.319 ms。A 的返回速度超过屏幕刷新速度，不能据此认定每次提交都显示在面板上。RS 在第一轮唤醒后仍报告 90 Hz，回调周期对应约 60 Hz。没有变更系统调度策略。时间不含应用拉起到渲染线程开始的开销，尚未测物理首帧和实际呈现丢帧。RSS 为进程快照，未分离两种策略的内存。

a3 完成后息屏再唤醒，锁屏窗口获焦。重新启动同一 Ability，PID 与窗口 ID 保持不变，确认焦点后 wake/frame.jpeg 再次通过五区检查。仅证明最终画面保留，未验证绘制中交换链重建。查看当时内核环形日志未发现 Mali/GPU fault、reset 或 hang。卸载测试包后计数为 0，恢复息屏，亮度 179，自动关闭。

## 复测

在仓库根目录执行。默认不打包原生库。需要 GLSLC 指向可用的 glslc，或预先设置 SHADER_DIR 为含 vert.inc 和 frag.inc 的绝对路径。本机 NDK 30 的 glslc 报 dyld missing symbol，本次使用服务器已有 NDK r23，在 Linux 用以下命令生成两个文件并取回 Mac。

```sh
for t in vert frag; do
  glslc -fshader-stage="$t" -mfmt=c - -o - < "tools/graphics/present/quad.$t" > "$t.inc"
done
```

```bash
WITH_VULKAN=1 bash tools/devprobe/build.sh
# 按 tools/devprobe/README.md 对本次输出签名，确认无同名包后安装
for run in a1 a2 a3; do
  bash tools/graphics/present/capture.sh "$serial" "out/p2-present/$run"
done
python3 tools/graphics/present/check.py out/p2-present/{a1,a2,a3}
```

使用新的输出目录。每轮会停止本次安装的 DevProbe，唤醒并以参数 `--ps probe present` 启动，仅在测试窗口获焦时取图。实测在 a1 与 a2 之间另做一次息屏唤醒。结束后卸载本次安装的包。日志和截图仅保存在本地 out/p2-present，各轮为 render.log、frame.jpeg，单元测试见 tests.log。
