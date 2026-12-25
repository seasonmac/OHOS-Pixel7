# Pixel 7 应用内 AVC 与 HEVC 硬解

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

## HEVC Main 8 位 SDR

2026-12-25，Pixel 7，OpenHarmony 7.0.0.39，6.1.162，fence01，启动 bde5e630。与上面的 AVC 使用同一组动态图案，HEVC hvc1 片源 SHA-256 为 4b10b1adbcbc364094b516cc3758bf4a4f24fa6978e8e4efae785e5e2e1147f5。

- **应用播放失败**。使用下方 HEVC 片源按前述步骤安装 DevProbe，拉起 video 页。04:28:34.255 AceVideo 返回 5400106，VID_DEC_ERR 提示 unsupported video decoder type video/hevc，未见首帧，MFC 实例为 0。已结束进程、卸载测试包并恢复息屏。原始记录在 out/p2-hevc/{start,error}.log。
- **独立硬解通过**。仅在探针的临时头文件中切换 V4L2 输入格式及 VCL NAL 判断。用 ffmpeg 将 MP4 转为 Annex B，按访问单元送入 /dev/video6。run1 的调试信息与帧输出交错，未计入。分离输出后 run2、run3、run4 均报告 HEVC 1920×1080，每轮 MFC-0 增加 733 次中断，解码 720 帧，释放后实例为 0。每帧按显示顺序取 24 个位置的 Y、U、V，与 ffmpeg 软件解码原 MP4 的 NV12 数据逐点一致。中断数不等于帧数。原始记录在 out/p2-hevc/run{2,3,4}/run.log。
- 该探针未验证全部像素、时间戳、Surface 显示、音画同步、Main10 或 HDR。现有 FCodec 仅注册 Exynos AVC。接入 HEVC 时还需验证能力匹配、解复用后参数集与帧输入、时间戳重排、暂停恢复、EOS 和 AVC 回归。

在仓库根目录执行，使用新的输出目录，先确认无其他解码任务。需要带 libx265 的 ffmpeg、API 23 Native SDK 和 USB HDC。

```bash
mkdir out/p2-hevc
VIDEO_CODEC=hevc bash tools/video/clip.sh out/p2-hevc/hevc.mp4
VIDEO_CLIP="$PWD/out/p2-hevc/hevc.mp4" bash tools/devprobe/build.sh
# 按上方应用步骤复测并释放解码器，再运行隔离探针
for n in 2 3 4; do bash tools/video/mfc.sh "$serial" out/p2-hevc/run$n || break; done
python3 tools/video/check_hevc.py out/p2-hevc/hevc.mp4 out/p2-hevc/run{2,3,4}
```

### HEVC 时间戳与解码器重建

同一台 fence01，启动 bde5e630。新增闭合 GOP 的 HEVC Main 无声片，SHA-256 为 8aad14dc1068a6648a64c538d570c8b9183394c7a2edef8aa4b3c784061f98ac。探针按 MP4 包顺序送入真实 PTS，允许 B 帧重排。帧号从 0 开始。三轮都在送入 383 个访问单元、收到 377 帧时销毁实例，随后从 12 秒关键帧 360 重新打开解码器并排空至 EOS。检查器把两个阶段分别和软件解码的显示序列比对，包含重叠的 360 至 376 帧。

| 本地 out/p2-hevc-seek 下的记录 | MFC-0 中断增量 | 每帧 24 个 YUV 采样点与 PTS 均匹配 | 硬件标记为零的帧号 | 退出后实例 |
|---|---:|---:|---|---:|
| run2/run.log | 762 | 737/737 | 3、363 | 0 |
| run3/run.log | 763 | 737/737 | 3、363 | 0 |
| run4/run.log | 764 | 737/737 | 3、363 | 0 |

两段的第 4 帧都丢失了硬件返回的输入标记。PantherMfc 已有的最小待输出 PTS 回退逻辑分别恢复为 100000 和 12100000 微秒，六次均正确。旧片连续解码回归见 out/p2-hevc/run5/run.log，720 帧采样一致。以上只覆盖独立解码器，应用层仍需验证跳转时丢弃预滚帧、Surface 显示、后台恢复和音画同步。ArkUI Video 的 HEVC 格式错误仍未修复。

```bash
mkdir out/p2-hevc-seek
VIDEO_CODEC=hevc-seek bash tools/video/clip.sh out/p2-hevc-seek/hevc.mp4
for n in 2 3 4; do MFC_RESUME=1 bash tools/video/mfc.sh "$serial" out/p2-hevc-seek/run$n || break; done
python3 tools/video/check_hevc.py --resume out/p2-hevc-seek/hevc.mp4 out/p2-hevc-seek/run{2,3,4}
```

### 原生 MP4 解封装与硬解

2026-12-25，Pixel 7，OpenHarmony 7.0.0.39，6.1.162，bus01，启动 6ad134d8。仓库 PantherMfc 默认 AVC，可按实例选择 HEVC，移除仅探针使用的临时补丁。手机直接读取 MP4。OH_AVSource 返回的配置和 OH_AVDemuxer 返回的首包均以 00000001 开始，可直接交给 MFC。电脑上的 FFmpeg 仅用于生成片源及独立校验。

使用上述闭合 GOP 的 HEVC 片和本文开头的 H.264 片。每轮先送入 383 包，收到 377 帧后关闭 MFC，保留原解封装器，调用 SeekToTime(12000, SEEK_MODE_PREVIOUS_SYNC)，重建 MFC 并重送配置。跳转后第一包 PTS 为 12000000 µs，输出 360 帧至 EOS。每帧比较 24 个 YUV 点和按 30 fps 向下取整的微秒 PTS，包含 17 帧重叠。硬件标记缺失的帧 3、363 均由最小待输出 PTS 正确恢复。

| 格式 | 本地记录 out/p2-hevc-seek 下各目录的 run.log | 配置字节 | 每轮采样及 PTS | 每轮 MFC-0 中断增量 |
|---|---|---:|---:|---:|
| HEVC Main | native2 至 native5 | 2424 | 737/737 | 763 |
| H.264 默认路径 | avc1 | 39 | 737/737 | 763 |

native1 未捕获活动实例且重复读取 EOS，排除。native2 至 native4 修正采样和 EOS 后通过。增加 AVC 选项后用最终版运行 native5 和 avc1。结束时解码实例为零，media_service PID 仍为 968。以下命令使用新目录和已核实的 USB 目标。

```bash
d=out/p2-native-mfc
mkdir "$d"
VIDEO_CODEC=hevc-seek bash tools/video/clip.sh "$d/hevc.mp4"
bash tools/video/clip.sh "$d/avc.mp4"
MFC_NATIVE=1 bash tools/video/mfc.sh "$serial" "$d/native"
MFC_NATIVE=1 MFC_CODEC=avc bash tools/video/mfc.sh "$serial" "$d/avc"
python3 tools/video/check_hevc.py --native "$d/hevc.mp4" "$d/native"
python3 tools/video/check_hevc.py --native-avc "$d/avc.mp4" "$d/avc"
```

仅覆盖单视频轨、SDR、同步帧跳转。探针直接调用仓库 MFC，未经过系统 FCodec 选择与 Surface。系统仍只注册 Exynos AVC，ArkUI Video 的 HEVC 错误仍待修复。下一步验证 FCodec 的 HEVC Main 能力匹配、初始化与刷新、格式变化以及 Surface 首帧，保留 AVC 回归。

### FCodec HEVC 候选库与 Surface

2026-12-25，Pixel 7，OpenHarmony 7.0.0.39，6.1.162，bus01，启动 6ad134d8。仓库 FCodec 增加 OMX.Exynos.HEVC.Decoder，仅公布 Main 8 位、最高 1920×1080、30 fps、Level 4。MFC 直接解码，无需 FFmpeg 软件 HEVC 解码器。显式 Main10 配置被拒，随后在同一实例配置 Main 成功。未测试未标明 profile 的 10 位输入。SA30 回放仍限原 AVC 路径。

隔离进程通过绝对路径加载候选库，调用 GetFCodecCapabilityList 和 CreateFCodecByName，使用异步回调送入带时间戳的 Annex B 测试数据。对 Surface 模式逐帧执行 RenderOutputBuffer、AcquireBuffer、等待有效栅栏、核对时间戳、读取 24 组 YUV、ReleaseBuffer。格式值 24，步幅 1920，分配 3112960 字节。每一帧与独立软件解码及 30 fps 四舍五入到微秒的 PTS 一致。包含一次 EOS、Stop、Release，结束后实例为 0。

| 最终构建日志，位于 out/p2-fcodec | 路径 | 采样和时间戳匹配 | MFC-0 中断增量 |
|---|---|---:|---:|
| run6.log | AVC Surface | 720/720 | 732 |
| run7.log | HEVC Surface，刷新并跳转 | 737/737 | 769 |
| run8.log | HEVC Surface 连续输出 | 720/720 | 732 |
| run9.log | HEVC 内存输出 | 720/720 | 732 |

run7 在送入 394 包、消费 377 帧时 Flush，清空客户端旧回调，重新 Start 并从帧 360 送至 EOS。重叠 17 帧均按预期重复。run4 也通过同一检查。早期 run2 错误等待无效栅栏而失败，run5 过早读取内核状态，均未计入。此处无窗口上屏、系统服务选码、ArkUI、音频或性能验收。候选 SHA-256 为 64c411fd0767031bbe19c51472145bb86b7575b64eac7052b5272d5efffe02cb。系统库仍为 bbd61bf5d1e94e34e4ed52cd0487af3458871df4f028db62de207b850f060a6d，media_service PID 968 不变。

#### 复测

使用含 out/panther 的 Linux 系统源码树本地副本，保留 fcodec.ninja 对应的头文件、静态库、动态库、系统 libc++ 头文件及 __config_site、打包后的 system/lib64 依赖。Mac 使用 SDK 23 编译器，脚本校验 ports/phone/sources.json 的原始及补丁后哈希。此本地构建用于隔离验证，正式构建沿用 ports/phone/build_components.py 和 stage.py，尚未在服务器重建或部署。准备前文 HEVC 闭合 GOP 和 AVC 片源，分别命名为 hevc.mp4 和 avc.mp4。

```bash
set -e
d=out/p2-fcodec-repeat
mkdir -p "$d/avc" "$d/hevc"
python3 tools/video/fcodec_build.py "$tree" "$d/bin"
for codec in hevc avc; do
    fmt=hevc
    if [ "$codec" = avc ]; then fmt=h264; fi
    ffmpeg -nostdin -v error -n -i "$codec.mp4" -map 0:v:0 -c copy -bsf:v "${fmt}_mp4toannexb" -f "$fmt" "$d/$codec/stream"
    ffprobe -v error -f "$fmt" -show_entries packet=size -of csv=p=0 "$d/$codec/stream" > "$d/$codec/sizes"
    python3 tools/video/hevc_packets.py "$codec.mp4" "$d/$codec/sizes"
done
for mode in avc seek surface buffer; do
    codec=hevc
    if [ "$mode" = avc ]; then codec=avc; fi
    bash tools/video/fcodec-device.sh "$serial" "$d/bin" "$d/$codec" "$d/$mode.log" "$mode"
    python3 tools/video/check_fcodec.py "$mode" "$codec.mp4" "$d/$mode.log"
done
```

### FCodec 系统选码模块对照

2026-12-25，bus01，启动 6ad134d8，OpenHarmony 7.0.0.39，内核 6.1.162。上节 64c411fd 候选只能作为直接调用的历史结果，不能部署。当前本地候选 out/p2-fcodec/cfi4/libfcodec.z.so 的 SHA-256 为 51e30e076379508a4ab2a6b377cacb3de0bbcd4aab9c0661c2cec2006f6b6cb1。

在手机临时目录运行两个独立进程，分别按库名加载系统和候选 FCodec，以 dladdr 确认路径。客户端链接服务器产品构建的 codec_factory.o、libav_codec_engine_codeclist.a 和 libav_codec_video_loader.a。原库枚举 HEVC 得到 0 项，硬件能力查询返回 63569942，AVC 首选 Exynos。候选库枚举 HEVC 得到 1 项，按 MIME 首选、1080p30 格式查找、硬件能力查询均为 OMX.Exynos.HEVC.Decoder。工厂按 AVCODEC_VIDEO_CODEC 类型创建成功。60 fps 和宽度 3840 的 HEVC 格式查询均未匹配。测试只验证了格式查询过滤，直接按名称创建的调用者仍需自行遵守能力范围。

| out/p2-fcodec 下日志 | 选码后实际输出 | 画面采样和 PTS | MFC 中断增量 |
|---|---|---:|---:|
| run13、run17 | HEVC Surface，送入 394 包后刷新，12 秒恢复 | 各 737/737 | 各 769 |
| run14 | AVC Surface | 720/720 | 732 |
| run15 | HEVC Surface | 720/720 | 732 |
| run16 | HEVC 内存输出 | 720/720 | 732 |

run10 的候选库缺少入口 CFI 类型信息，读取能力表时中止。run11 的帧率查询使用了不合适的整数参数，改用双精度并回读。run12 进入 InitBuffers 后因客户端回调缺少 CFI 信息中止。构建脚本按产品配置对库和测试客户端同时启用 LTO 和跨库 CFI 后通过。run13 至 run16 使用 cfi3，run17 使用 cfi4 复测，库哈希相同。故障只发生在临时进程，系统库哈希仍为 bbd61bf5 开头，av_codec_service PID 969，media_service PID 968，MFC 实例归零。

ARM64 编译时用 sizeof(FCodec) 作为数组长度，llvm-nm 读取符号大小，原头文件 1360 字节，适配后 1424 字节。原构建规则复用旧 fcodec_api.o 存在分配不足风险。现将未改内容的 fcodec_api.cpp 也纳入哈希校验和重编。用真实 toolchain.ninja 和 fcodec.ninja 生成构建图，ninja -t commands 确认三份源码均用工作目录头文件，链接使用新的 fcodec_api.o。构建图记录在 out/p2-fcodec/ohos/out/panther/commands.log。

沿用上节测试片和已生成的 stream、sizes。源码树还需保留 build/config/sanitizers 下的系统 CFI 规则、服务选码头文件和上述产品目标文件。selection 模式用于仍未注册 HEVC 的系统基线。

```bash
set -e
python3 tools/video/fcodec_build.py "$tree" "$d/selected" --selection
for mode in seek avc surface buffer; do
    codec=hevc
    if [ "$mode" = avc ]; then codec=avc; fi
    log="$d/selected/$mode.log"
    bash tools/video/fcodec-device.sh "$serial" "$d/selected" "$d/$codec" "$log" "$mode" selection
    python3 tools/video/check_fcodec.py --selection "$mode" "$codec.mp4" "$log"
done
```

此验证没有经过正在运行的服务 IPC、播放器和屏幕合成。服务包与现机 libav_codec_service.z.so 的哈希不同，不能据此认定现机服务、ArkUI 上屏或重启回归已通过。服务器正式重编和部署仍待进行。

### ArkUI Video 真机 HEVC 对照与恢复

2026-12-25，Pixel 7，bus01，OpenHarmony 7.0.0.39，内核 6.1.162，启动 6ad134d8。已在用户授权的临时挂载窗口内验证系统服务 IPC、ArkUI Video 和实际屏幕合成。当前手机已恢复原库，仍不支持此 HEVC 片源。记录目录为本机 out/p2-fcodec/live。

| 阶段 | 现机结果 | 证据 |
|---|---|---|
| 原库 | 进程 10437 报 5400106，video/hevc 无可用解码器，MFC 实例为零 | before.log |
| 临时库 | 服务 11369 读取 51e30e07 开头的候选库。应用 10843 收到时长 24 秒、开始播放和连续进度，内核记录 1920×1080 HEVC | mount4.log、hevc1/run.log |
| AVC 回归 | 同一服务，进程 11413 播放 H.264，内核记录 H264，前后台切换通过 | avc1/run.log |
| 再次播放 HEVC | 应用 11913 睡眠时暂停，唤醒后未自动获得焦点。显式拉回前台后原进程从 4 秒继续，循环与再次前后台切换通过 | sleep.log、resume.log、hevc3/run.log |
| 恢复原库 | 解除挂载，服务 12847 与系统路径均读回 bbd61bf5 开头的原库，挂载记录消失。同一 HEVC HAP 进程 12317 再次报 5400106 | restore.log、after.log |

用上文闭合 GOP 的 HEVC Main 片和原始 AVC 片，签名后从 HAP 提取 resources/rawfile/avc.mp4 分别核对 SHA-256 为 8aad14dc 和 9a50768b 开头的片源。每轮 7 张截图均在测试窗口前台采集，校验画面色块、应用进度、服务日志、服务持有 /dev/video6、硬件编码格式和中断计数。最后一张在 Home 暂停、回到前台继续后采集。颜色编号依次为红、绿、蓝、黄、品红、青，从 0 开始。

| 记录 | 色块顺序 | 前六次采样间 MFC-0 中断/秒 | 应用 RSS 范围 KiB |
|---|---|---:|---:|
| hevc1 | 2 3 4 5 0 1 3 | 30.49 | 195200–195836 |
| avc1 | 0 1 2 3 4 5 1 | 29.97 | 194104–195920 |
| hevc3 | 1 2 4 5 0 1 3 | 30.50 | 195256–196136 |

睡眠复测用 power-shell suspend，3 秒后 power-shell wakeup，电源状态为 AWAKE → SLEEP → AWAKE。DevVideo 在 09:32:30.016 暂停。唤醒后等待 8 秒仍暂停，焦点窗口为 3，测试窗口为 180。hevc2 因未获焦点退出，未采集其他应用截图。用原 aa start 命令恢复焦点后，09:32:59.512 继续播放，09:32:59.602 报 position=4。不能认定唤醒自动恢复通过。

**复测方法**。在已部署候选库的版本上，使用本文开头的 DevProbe 流程，分别传入 HEVC 和 AVC 片源。先核对 /proc/服务PID/root/system/lib64/libfcodec.z.so 哈希。每轮以新目录捕获，HEVC 指定流类型，AVC 保留默认值。休眠轮在开始播放 4 秒后执行上述电源操作并核对焦点。若未自动恢复，记录状态后用 aa start 拉回前台，再采样。以下命令可离线复核本次结果。

```bash
d=out/p2-fcodec/live
python3 tools/video/check.py --stream HEVC "$d/hevc1"
python3 tools/video/check.py "$d/avc1"
python3 tools/video/check.py --stream HEVC "$d/hevc3"
```

**挂载与恢复记录**。首次在 shell 视图临时挂载后新服务仍读取原库，哈希检查触发回退，见 mount3.log。第二次在编解码服务所在挂载命名空间对单个文件做 bind，预设 300 秒回退，重启服务后核对新进程实际路径。测试结束主动解除挂载并重启服务，核对哈希和挂载记录，确认硬解实例归零、临时目录和本次安装的包均已移除，恢复息屏。media_service PID 968 不变。未修改系统分区。对照检查 libav_codec_service.z.so，服务器包与手机文件的可执行段逐字节相同，四个 PT_LOAD 段覆盖范围内只有节表偏移和 GNU build ID 共 17 字节不同，完整文件仍有调试数据等差异。

本次只验证短时无声 SDR 测试片，中断频率不能推算实际呈现帧率。未验收正式服务器镜像、重启持久性、长播、音画同步、Main10、HDR 或 OHBili 的 HEVC 通路。

### 锁屏暂停与前台续播

2026-12-25，bus01，OpenHarmony 7.0.0.39，内核 6.1.162，同一启动 6ad134d8。原系统库已恢复，用本文开头的 24 秒无声 H.264 测试包复测。上一节 HEVC 试验中唤醒后的焦点窗口 3 在同次启动中确认为 ScreenLockWindow。DevProbe 的 onPageHide 请求暂停，onPageShow 在已有进度时请求续播。唤醒后焦点仍在锁屏窗口期间保持暂停符合该页面的设计。没有证据表明解码器卡死。

五轮均由电源服务确认 SLEEP，之后另开一次 HDC shell 再次确认 SLEEP，调用唤醒，3 秒后确认 AWAKE。三个采样点均为锁屏窗口 3 获焦、播放器最近事件 paused、MFC-0 中断计数相同。每次唤醒后通过 wlan0 查询当前网关并收到一次应答。显式拉回原 Ability 后，同一应用 PID 12887、窗口 182 获焦，编解码服务 12847 持有 /dev/video6，内核报告 H264。Wi-Fi 服务 PID 939、carrier_changes 0 全程不变。

| 轮次 | 息屏前进度 s | 拉回前台后两次进度 s | 两次截图 | 恢复后 MFC-0 中断/秒 |
|---|---:|---|---|---:|
| 1 | 3 | 6、10 | 绿、蓝 | 30.09 |
| 2 | 11 | 14、18 | 黄、品红 | 30.22 |
| 3 | 19 | 21、2 | 青、红，跨循环 | 32.30 |
| 4 | 2 | 5、9 | 绿、蓝 | 29.78 |
| 5 | 10 | 12、17 | 黄、品红 | 29.65 |

测试结束强停测试应用，1 秒检查时硬解实例为零且服务已关闭视频设备。卸载测试包并确认息屏。记录在本机 out/p2-fcodec/wake1，包含 run.log 和 10 张仅限获焦测试窗口的截图。该对照只覆盖显式拉回前台，不覆盖人工解锁、系统深睡、网络持续传输或 HEVC 五轮循环。中断频率不代表显示帧率。

复测前确认没有同名应用，按本文开头步骤安装带视频的 DevProbe，保持未启动、手机息屏、已有 Wi-Fi 连接且网关响应 ping。运行以下命令，采集脚本遇到焦点异常将停止，退出时结束测试应用并恢复息屏。

```bash
bash tools/wifi/build.sh
bash tools/video/wake.sh "$serial" out/video-wake-repeat
python3 tools/video/check_wake.py out/video-wake-repeat
hdc -t "$serial" uninstall org.panther.devprobe
```

### hevc01 离线增量镜像

2026-12-25，以 bus01 为基线，复用已在实际 ArkUI 上屏通过的 cfi4 库。仅替换 /system/lib64/libfcodec.z.so，未集成其他待测候选。保留属主 0:0、模式 0644 和 system_lib_file 标签。这里使用已编译产物，脚本要求原库与候选分别精确匹配 bbd61bf5 和 51e30e07 开头的完整 SHA-256。更换构建产物需要重新验证。

```bash
export PATH="/usr/local/opt/e2fsprogs/sbin:/usr/local/opt/e2fsprogs/bin:$PATH"
python3 scripts/hevc_incremental.py out/p1-peripherals/bus01 out/p1-rs/stock/lp.bin \
    out/p1-kernel/link02 out/p2-fcodec/cfi4/libfcodec.z.so out/p2-fcodec/hevc01
```

输出需使用新目录。构建检查源镜像、内核与含相机、指纹、GNSS、NFC 在内的驱动，执行文件系统检查，回读 sparse super 内各逻辑分区并对照分区镜像。独立重算 6 份输出 SHA-256 均与 SHA256SUMS 相同，再次从 system.img 提取库得到 51e30e076379508a4ab2a6b377cacb3de0bbcd4aab9c0661c2cec2006f6b6cb1。

| 文件 | SHA-256 |
|---|---|
| system.img | 98d77ce6f49f4bfcf86f731fdd3aec34be8834a93d71ea10ad136d913ac132cd |
| super.img | 20bd82f4e380db9ff58d1ea896ec872a426685dda8057b6dd471322fc83c6618 |

vendor、init_boot、system_dlkm、vendor_dlkm 与 bus01 的哈希均相同。产物位于本机 out/p2-fcodec/hevc01，hevc.json 记录 device_tested=false。未刷写，尚需验证启动、HDC、重启前后服务可见库、ArkUI HEVC 及 AVC 播放。

## hdr01 五轮唤醒后持续播放

2026-12-25，Pixel 7 panther，OHOS 7.0.0.39，6.1.162，启动 e9782723。使用上述静音 24 秒 AVC 1080p30 DevProbe，签名包 SHA-256 为 `8826edffe4be4a015510b567ffd814b10e5f935d7ffb60ff052d48e1c0381b18`。确认无同名应用后安装专用测试包，设备息屏，Wi-Fi 已连接，准备好 `out/wifi/resolve`。每次使用新目录，结束卸载本次测试包。

```bash
d=out/p2-video/hdr01-long02
VIDEO_SOAK=1 bash tools/video/wake.sh "$serial" "$d"
python3 tools/video/check_wake.py "$d"
python3 tools/video/check_loop.py "$d"
```

每轮锁屏后检查暂停、MFC 中断停止，唤醒后检查网关应答，显式拉回前台两次取图。第五轮后继续播放，约每 10.5 秒记录焦点、截图、硬解设备、解码日志、中断和两个进程的 RSS。逐秒回调必须连续，最大间隔不得超过 2 秒。日志和截图位于 `out/p2-video/hdr01-long01/`、`out/p2-video/hdr01-long02/` 下的 run.log、loop.log、events.log 和 *.jpeg。

首轮 5/5 恢复，持续 315.43 秒，13 次回绕，31/31 色区匹配，最大进度回调间隔 1.101 秒，分段 MFC-0 为 29.58–31.33 次/秒。应用 RSS 196452 → 196460 KiB，服务 17932 → 16216 KiB。首轮运行中修改脚本导致收尾命令解析失败，退出清理及卸载成功，events.log 单独采集。另取 post.log 追加到 run.log，确认同次启动、同一解码服务、零实例且未持有 video6。首轮没有释放计时。

第二轮用固定脚本重装重测。**唤醒续播未通过**。第 3 次拉回窗口 172 后焦点正确，但 resumed、playing 和下一次 before 均停在 paused，MFC 中断一直为 16435。两张截图的取样 RGB 均为 (238,13,237)，与暂停时第 19 秒一致。events.log 从 13:28:12.433 暂停到 13:28:37.737 才再次出现 keep=true，随后收到 started。第 4 轮才恢复。现有日志不能区分窗口生命周期分发与播放器问题，下一步跟踪 Ability 前后台、窗口焦点和页面显隐回调的顺序。

单独调用 tools.video.check_loop.playback_segment(Path('out/p2-video/hdr01-long02')) 检查第 5 次拉回后的连续播放。315.56 秒，13 次回绕，31/31 色区匹配，最大回调间隔 1.103 秒，MFC-0 为 29.90–31.12 次/秒。应用 RSS 196296 → 196304 KiB，服务首尾均为 18184 KiB。停止后第 1 秒实例归零并释放 video6。测试包卸载后恢复息屏，HDC 和渲染服务 PID 未变，未发现新增 DevProbe 崩溃或 MFC、Mali 故障记录。

完整检查仍要求五轮全部通过。以上只覆盖静音本地 AVC、显式拉回和色区抽样，不证明音画同步、逐帧流畅度、自动恢复或长时无泄漏。

### hdr01 唤醒生命周期追踪

同一启动 e9782723，重新构建同片源静音 HAP，SHA-256 为 `d3f977e4e67a3542c4ccc3d2ccda1f12d95f1b9128b750e330a0d5286361fab9`。仅增加 UIAbility、WindowStage 和页面显隐日志，沿用 onPageShow 续播。按上节准备后运行以下命令，每组使用不同目录。

```bash
d=out/p2-video/life01/b
bash tools/video/wake.sh "$serial" "$d"
python3 tools/video/check_wake.py "$d"
python3 tools/video/lifecycle.py "$d"
```

2026-12-25，life01/a 至 d 共 20/20 轮通过，40 张图均匹配，四组均在停止后第 1 秒检查时释放。未复现此前的第 3 轮卡住，原故障仍开放。run.log 共 11 次报告 10106101（另一 Ability 正在启动），均有实际续播。此前卡住的那一轮 aa 返回成功，不能据此判断播放状态。

a 组只记录回调。b、c、d 组另在设备端记下 aa 调用前和末次截图后的时间，从 lifecycle.log 提取其间事件。15 次从命令前到窗口 ACTIVE 中位 415 ms，页面显示 447 ms，Ability 前台 451 ms，播放器 started 470 ms（394–508 ms）。窗口激活早于页面显示 16–57 ms，页面显示至 started 为 11–43 ms。onNewWant 有 9 次早于 started，6 次晚于 started，不能依赖两者的固定顺序。回调延迟不能代表首帧呈现。下次失败时对照这四个时间点和 MFC 计数，区分窗口获焦但页面未显示、页面显示后播放未启动和已启动无画面。

### hdr01 上滑返回视频页

同一启动 e9782723 和 life01 签名包。沿用上节安装与卸载流程，以下两次运行分别安装，均从息屏、无其他解码实例开始。

```bash
d=out/p2-video/life01/early1
VIDEO_WAKE_DELAY=0.2 bash tools/video/wake.sh "$serial" "$d"
python3 tools/video/check_wake.py "$d"
python3 tools/video/lifecycle.py "$d"
d=out/p2-video/life01/swipe1
VIDEO_WAKE_ACTION=swipe bash tools/video/wake.sh "$serial" "$d"
python3 tools/video/check_wake.py "$d"
python3 tools/video/lifecycle.py "$d"
```

early1 缩短唤醒后的固定等待至 0.2 秒，保留窗口、解码器和网关检查。实测唤醒命令至 aa 启动 1172–1306 ms，显式续播 5/5，未复现原故障。

swipe1 保持默认等待 3 秒，锁屏获焦且网关应答后用 uitest 从 (540,1900) 上滑到 (540,550)，不再次启动 Ability。5/5 回到同一窗口，均出现窗口激活、页面显示、前台、started 和后续进度，无新 Want。上滑命令到 started 为 2629–2782 ms，含 uitest 启动与手势操作，页面显示至 started 为 18–44 ms。10 张截图均通过，续播段 MFC 中断 29.74–32.36 次/秒。此结果覆盖手势返回；单独亮屏时仍由锁屏获焦。原显式拉回偶发停播仍待定位。
