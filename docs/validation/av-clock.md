# 静音 OHAudio 时钟与 Vulkan 扫描输出

2026-12-25，Pixel 7，bus01，启动 6ad134d8，OpenHarmony 7.0.0.39，6.1.162。使用独立 DevProbe 调试 HAP。在同一进程中通过 OHAudio 写入全零 S16LE 双声道 PCM，48 kHz。没有访问麦克风或更改音量。Vulkan 使用 Mali-G710、RGBA8、四图像 FIFO 交换链、1080×2292，每次等待 OH_NativeVSync，绘制 480 帧。显示编号与观察时刻沿用[扫描输出实验](vulkan-present.md#bus01-扫描输出与交换链深度)。

## 测量范围

将第一个视频编号定义为 0 秒，第 n 个编号的目标时间为 (n−1)/60 秒。每 12 帧读取一次 OH_AudioRenderer_GetTimestamp，结束后再读一次，共 41 次。音频和扫描输出均按 CLOCK_MONOTONIC 计时。在观察到该编号的时刻，对其前后两次音频位置做线性插值，换算为秒，减去该帧目标时间。正值代表音频时钟领先。排除首秒和最后半秒，每轮要求在编号 61–450 中至少读到 360 种、时钟严格递增、无欠载且音频流释放成功。

该值受驱动位置估计、采样间隔、扫描输出观察延迟和名义 60 fps 时间轴影响。计时器和色条都属于诊断 HAP。不能推断扬声器实际发声时刻、物理屏幕发光时间、蓝牙耳机延迟或 OHBili 与系统媒体播放器同步程度。六帧延后只用于此场景，未写入系统音频策略。

## 复测

在子仓根目录沿用[着色器与临时 HAP 签装流程](vulkan-present.md#复测)。确保设备上无其他同名 DevProbe，测试前息屏，每组签装对应包，每次更换前卸载本次临时包。将下表三项参数按行设置，输出到新目录。各组依次进行，每轮使用独立进程。

| 组 | AUDIO_DELAY_FRAMES | AUDIO_OVERLAP | AUDIO_ASYNC | 行为 |
|---|---:|---:|---:|---|
| base | 0 | 0 | 0 | 首次请求 VSync 前启动 |
| shift | 6 | 0 | 0 | 提交第六帧后启动再请求 VSync |
| overlap | 6 | 1 | 0 | 提交第六帧后先请求 VSync 再同步启动 |
| async | 6 | 1 | 1 | 请求 VSync 后在独立线程启动，在首次读位置或销毁前等待线程结束 |
| early | 2 | 1 | 1 | 将独立线程的启动点提前到第二帧提交后 |

```bash
export SHADER_DIR="$PWD/out/p2-present"
export AUDIO_DELAY_FRAMES=6 AUDIO_OVERLAP=1 AUDIO_ASYNC=1
d=out/p2-av/async
mkdir -p "$d"
AV_CLOCK=1 SCAN_IDS=1 WITH_VULKAN=1 bash tools/devprobe/build.sh
# 签装本轮独立测试包后
for v in a b c; do
  bash tools/graphics/present/scan.sh "$serial" "$d/$v"
  sleep 1
done
python3 tools/graphics/present/av_sync.py "$AUDIO_DELAY_FRAMES" "$d"/{a,b,c}/run.log
```

## 实测

每组汇总 3 次有效运行，每轮 479 个提交间隔，合计 1437 个。位置偏差按观察到的合格编号合并计算。首帧是渲染线程开始到首次 present 返回，RSS 在绘制后采集，均取三轮中位数。时间单位 ms。

| 组 | 有效编号 | 偏差中位数 | 绝对偏差 P95 | 提交间隔 P95 | 超过 25 ms | 首帧 | RSS KiB |
|---|---:|---:|---:|---:|---:|---:|---:|
| base | 1142 | +98.749 | 132.833 | 19.445 | 4 | 112.073 | 242780 |
| shift | 1148 | +10.079 | 35.518 | 19.629 | 9 | 85.379 | 243228 |
| overlap | 1134 | −5.673 | 23.904 | 18.953 | 8 | 105.402 | 242908 |
| async | 1145 | −60.047 | 82.571 | 19.898 | 4 | 101.231 | 243052 |
| early | 1140 | +59.080 | 94.189 | 20.058 | 7 | 82.924 | 242492 |

shift 的第 6 至 7 帧间隔分别为 32.084、34.606、37.149 ms，overlap 对应为 26.015、37.395、32.140 ms。两组都在启动音频时遇到长帧。async 三轮对应为 19.516、22.453、16.161 ms，但同步偏差较大。提前异步启动后各轮偏差中位数为 +59.595、−3.606、+62.535 ms，波动明显。在本次试验中 overlap 的绝对偏差 P95 最小，超过 25 ms 的提交间隔从基线 0.28% 增至 0.56%。数据只支持开发时按场景选择，不将任何固定补偿设为产品默认值。

15 轮有效运行均有 41 次音频位置记录，未报告欠载，完成 480 帧并释放音频流。全程未打开采集接口。收尾核对 audio_host 仅持有 controlC0 和 pcmC0D5p，设备未提供 /proc/asound 下两个 PCM 的 sub0/status，未据此判定物理输出。启动 ID 未变，内核环形日志中 GPU 错误匹配数为零，测试包已卸载，设备息屏且 wlan0 up。

记录在 out/p2-av 下各组的 a、b、c 目录 run.log。async/a 在不同缓冲区重复读到编号 7，未通过严格递增检查，单独保留；该组使用 b、c、d。编译记录在各组 build.log，单测为 unit.log。复测 async 时将上面的路径列表改为实际通过检查的三次运行并保留失败记录。
