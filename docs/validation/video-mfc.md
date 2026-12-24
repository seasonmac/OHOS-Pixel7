# Pixel 7 应用内 AVC 硬解

2026-12-25，OpenHarmony 7.0.0.39，6.1.162，optical02，启动 81ef725f。独立 DevProbe 调试 HAP 使用 ArkUI Video，未修改 OHBili。片源是 1920×1080、30 fps、24 秒、720 帧的本地 H.264 SDR 文件，带 B 帧，只有视频轨。测试片 SHA-256 为 9a50768b536ed6ab720d9a1602687c2f81ee90d4e70d7f4524d639aad4f84453。每 4 秒改变背景，中间显示动态测试图。图像与日志在本地 out/p2-video。

## 复测步骤

需要带 libx264 的 ffmpeg、ffprobe，按 [DevProbe](../../tools/devprobe/README.md) 准备 SDK 及签名。先核对机型，无同名应用、无其他播放任务。保持原生竖屏和自动亮度关闭。使用新的片源路径和记录目录。

```bash
mkdir -p out/p2-video
bash tools/video/clip.sh out/p2-video/sample.mp4
VIDEO_CLIP="$PWD/out/p2-video/sample.mp4" bash tools/devprobe/build.sh
# 对最后一行的 unsigned HAP 签名并安装本次测试包
hdc -t "$serial" shell 'power-shell wakeup; sleep 1; aa start -b org.panther.devprobe -a EntryAbility --ps probe video; sleep 2'
bash tools/video/capture.sh "$serial" out/p2-video/new
python3 tools/video/check.py out/p2-video/new
bash tools/video/soak.sh "$serial" out/p2-video/new
# 可继续循环，完成后检查释放并卸载本次安装的包
bash tools/video/release.sh "$serial"
hdc -t "$serial" shell bm uninstall -n org.panther.devprobe
```

每轮采集前后检查测试窗口焦点。每张截图在视频区域左侧取 48×48 像素平均颜色，对照播放器整秒进度，允许下一秒跨段。颜色校验只判断阶段正确，不证明每一帧均已显示。MFC 中断仅作为硬件活动证据，不能直接等同实际帧率。切回前台后必须仍为同一 PID，存在暂停、恢复、常亮开关和播放进度记录。

## 结果

初版 avc1 画面正常，后台 keep failed。测试页改为在前台缓存窗口引用。修订版 avc2 的 7 张截图均与进度相符，av_codec_service 持有 /dev/video6，debugfs mfc_info 报告 DEC Normal, H264 Encoded Stream，分配尺寸 1920×1088，FCodec 打印 PantherMFC decoded 1920×1080。首段 21.21 秒内 MFC-0 中断从 3596 增至 4233，约 30.03 次/秒。未获取本次 OMX 名称的独立运行日志。

| 画面位置（秒） | 实测背景 | MFC 中断累计 | RSS KiB |
|---:|---|---:|---:|
| 2 | 红 | 3596 | 199976 |
| 6 | 绿 | 3724 | 199976 |
| 10 | 蓝 | 3850 | 199968 |
| 14 | 黄 | 3978 | 199968 |
| 18 | 品红 | 4105 | 199968 |
| 23 | 青 | 4233 | 199968 |
| 前台恢复后 7 | 绿 | 4498 | 201380 |

进程 5816 在 02:09:25.582 上报 keep=false 并暂停，02:09:28.887 上报 keep=true，02:09:28.905 恢复播放。未验证 OHBili 的 IJK 二次渲染、SA30、HEVC、HDR、在线断流恢复或音画同步。无声片无法测量音画偏差。

## 循环与退出

avc2/soak.log 记录 02:08:58.080 首次启动至 02:11:19.716 的进度，含一次约 3.3 秒后台暂停。24 秒片源回到零点 5 次，第六轮到达 18 秒。恢复后每 15 秒取样，6 次 RSS 为 201380、201380、201380、201380、201380、201408 KiB。首末间隔 75.40 秒，MFC-0 中断累计从 4983 增至 7290。采样期间进程未更换，没有播放错误。此窗口不足以排除长时泄漏。本次通过 HDC 采样，复测脚本 soak.sh 增加了 PID 核对与结束标记。

avc2/release.log 显示 force-stop 后立即检查有 1 个实例，第 1 秒检查时变为 0，原解码服务不再持有 video6。内核日志检查未见 MFC 或 Mali 的 fault、timeout、reset、hang。测试包卸载后计数 0，保持自动亮度关闭、手动 179，恢复息屏。未刷机。
