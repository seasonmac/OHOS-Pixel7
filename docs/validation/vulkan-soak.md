# Pixel 7 连续绘制与 Wi-Fi 联合验证

2026-12-25，panther，OpenHarmony 7.0.0.39，6.1.162，bus01，启动 6ad134d8。开发用 DevProbe 调试 HAP，OpenHarmony SDK 23。独立测试包，保留现有应用和数据。

## 方法

沿用[帧号检测](vulkan-present.md#bus01-扫描输出与交换链深度)。同一进程、同一 XComponent、Mali-G710、1080×2292、RGBA8 UNORM、四图像 FIFO 交换链。每帧等待 OH_NativeVSync，执行 acquire、绘制、submit、present 和 fence 等待。每 480 帧循环一次图案。仅测试包的 Present 页面设置窗口常亮，不改变系统亮屏超时。电池读数无效或达到本测试自设的 40°C 停止条件时终止。未调整频率和散热策略。

每 300 帧用单调时钟统计 present 成功返回的间隔。第一段 299 个，此后每段 300 个，包含跨段间隔。每段的 P95 取排序后最小的覆盖 95% 观测值的样本。每 12 段取一次这些 P95 的中位数，反映约一分钟内的变化。没有保存每一帧的应用时间，不能据此计算全程单个 P95。长帧按严格大于 25 ms 和 50 ms 计数，分母为 17999。首帧从渲染线程开始计至首次 present 返回。

每隔约五秒核对窗口焦点和进程，在约 200 ms 内读取 DRM 扫描输出中发生变化的 FB。逐次检查互补编号、红绿蓝黄四个色区各一点和帧完成计数。色区每通道允许偏离目标至多 15。中间窗口必须读到至少四个递进编号，结尾允许停留在最后一帧。只记录检测结果，不留截图。RSS 为测试进程，total_gpu_mem 为设备全局 GPU 计数。抽样无法排除窗口之间的瞬时异常，也没有覆盖后台恢复、长时间高负载游戏或视频解码。

## 复测

使用已有着色器和[临时包签装流程](vulkan-present.md#复测)，确认无其他 DevProbe，使用新目录。先执行 bash tools/wifi/build.sh 生成网关查询工具。定时检查内核日志的 GPU 错误匹配数。测试前后检查启动 ID。短测只观察两个窗口，不能用作完整结果。

```bash
d=out/p2-soak
mkdir -p "$d"
export SHADER_DIR="$PWD/out/p2-present"
VK_SOAK=1 SCAN_IDS=1 WITH_VULKAN=1 bash tools/devprobe/build.sh
# 签装本次产物后，确保设备息屏
bash tools/graphics/present/scan.sh "$serial" "$d/pilot" pilot
bash tools/graphics/present/scan.sh "$serial" "$d/steady" soak
python3 tools/graphics/present/soak.py "$d/steady/run.log"
```

在另一终端等绘制稳定后、开始两分钟内运行以下第一条命令。每次通过 wlan0 请求现有 IPv4 网关的 ICMP 应答后停一秒。不保存 IP、网络名称和 MAC 地址。最后验证网关和 Wi-Fi 服务进程保持不变。两项任务均结束后执行第二条命令，核对进程和设备运行时间范围。其后卸载测试包，核对息屏、HDC 和 Wi-Fi。

```bash
bash tools/wifi/under-load.sh "$serial" out/p2-soak/wlan.log
python3 tools/wifi/under_load.py out/p2-soak/wlan.log out/p2-soak/steady/run.log
```

## bus01 实测

一次连续绘制，PID 17878，首次提交返回 70.079 ms，18000 帧全部提交，耗时 299.027 秒。17999 个间隔中 41 个超过 25 ms（0.228%），0 个超过 50 ms，最慢 41.611 ms。以下为每 12 个分段 P95 的中位数，未观察到随时间持续上升的趋势。

| 帧范围 | 1–3600 | 3601–7200 | 7201–10800 | 10801–14400 | 14401–18000 |
|---|---:|---:|---:|---:|---:|
| P95 中位数 ms | 19.367 | 19.533 | 19.486 | 19.467 | 19.416 |

62 个窗口共取得 780 次有效编号与四点颜色，末帧编号 240，与 18000 帧按 480 帧循环的余数相符。第一至最后一次读图的控制器完成计数增加 17888，含末帧停留时间约 59.75 次/秒。结束时 NativeVSync 周期 16.5734 ms。面板报告 90 档，未验证实际 90 Hz 输出。

| 指标 | 首次 | 峰值 | 末次 |
|---|---:|---:|---:|
| 进程 RSS KiB | 239636 | 239964 | 239960 |
| 系统 GPU 计数 bytes | 378728448 | 389328896 | 378728448 |
| 电池温度 °C | 26.5 | 27.8 | 27.8 |

退出后全局 GPU 计数为 333410304 bytes，与启动前相同。内核环形日志中 Mali 或 GPU 后跟 fault、hang、reset、timeout 的匹配数在运行中与结束后均为 0。启动 ID 未变，独立测试包已卸载，恢复息屏，HDC 可用，wlan0 up。仅覆盖此次五分钟负载，不排除更长时间、其他渲染路径或其他应用的泄漏和重置。

绘制期间的 120 次网关探测覆盖 126.87 秒，120 次响应，0 次超时。中位数 11 ms，P95 为 64 ms，最大 91 ms。carrier_changes 保持为 0，Wi-Fi 管理进程和网关地址未变。未测试公网应用、漫游和外部 AP 断电。

本地记录位于 out/p2-soak。steady/run.log 为正式记录，pilot/run.log 为短测，wlan.log 为网关样本，build.log 和 default.log 分别为持续模式和默认模式的编译记录，unit.log 为回归测试。
