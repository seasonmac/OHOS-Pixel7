# OHBili 二次渲染版 AAC 无输出修复

2026-12-25，Pixel 7，bus01，启动 6ad134d8，OpenHarmony 7.0.0.39，内核 6.1.162。本轮使用相邻 OHBili-SecondaryRender 的独立测试副本，保留 PlayerView、IJK、MFC 和 GLES 二次渲染。仅播放自制 24 秒 1080p30 AVC 编号视频和 48 kHz 双声道全零 AAC 轨道。未访问用户媒体、账号和麦克风，未覆盖已安装的两个 OHBili 应用。

## 故障定位

原版读到 AAC 元数据，画面能播到结尾，但音频缓存时长和包数始终为零。音频主机对 pcmC0D5p 的 WRITEI_FRAMES 请求数在空闲和播放时各采一秒，均为零。相同探针对独立静音 OHAudio 播放读到 101 次请求。该对照停止约两秒后仍观察到 75 次请求，因此正式测试逐轮单独检查空闲基线。运行记录见 out/p2-ijkclock 下的 diag/a/run.log、control.log。log/startup.log 在初始化时捕获到以下错误。

```text
'aresample' filter not present, cannot convert audio formats.
```

原工程保留的 FFmpeg 提供 swr_convert，但没有 aresample 滤镜。IJK 调用 configure_audio_filters 时，AAC 浮点平面格式无法转成输出格式，导致视频仍播而音频输出未建立。构建工具在已校验的 IJK 2.0.5 临时源码中，仅在音频打开和 audio_thread 的五个条件分支选择上游无滤镜路径。跳过音频滤镜图，让 audio_decode_frame 使用已有的 libswresample 做转换。保留 FFPlayer 结构布局、原 FFmpeg 网络栈和硬解路径。该模式不提供依赖音频滤镜图的自定义效果。未验证倍速、蓝牙路由和其他采样率。

## 构建与复测

按相邻工程 native/build-har.sh 的地址准备公开依赖。下载仅需一次。脚本执行前校验原 HAR 和三个归档 SHA-256，源代码检出固定提交 1f421ee4a3fd5807998363a2de3b7055293ab495。使用 Mac 本机 OHOS SDK 23。

```bash
export IJK_ROOT="$PWD/../OHBili-SecondaryRender"
d="$PWD/out/p2-ijkclock"
export IJK_CACHE="$d/cache"
mkdir -p "$IJK_CACHE"
git clone --depth 1 --branch 2.0.5 https://gitee.com/openharmony-sig/ohos_ijkplayer.git "$IJK_CACHE/upstream"
curl -fsSL https://ohpm.openharmony.cn/ohpm/@ohos/ijkplayer/-/ijkplayer-2.0.5.har -o "$IJK_CACHE/ijk.har"
curl -fsSL https://codeload.github.com/bilibili/FFmpeg/tar.gz/ff4.0--ijk0.8.8--20210426--001 -o "$IJK_CACHE/ff.tgz"
curl -fsSL https://codeload.github.com/bilibili/soundtouch/tar.gz/refs/heads/ijk-r0.1.2-dev -o "$IJK_CACHE/sound.tgz"
# 完整未签名 HAP，自动重建播放器
bash tools/video/ohbili-build.sh
# 独立测试包，使用新的输出路径
bash tools/video/clock-clip.sh out/p2-ijk/edge.mp4 "$d/clock.mp4"
IJK_CLOCK=1 VIDEO_CLIP="$d/clock.mp4" bash tools/video/ohbili-build.sh
```

若已有独立构建的修订 HAR，可指定 IJK_SWR_HAR 复用。两个环境变量均未设置时仍使用相邻工程自带的旧库，方便回归对照。测试片从[横屏边界测试片](ohbili-fit.md)生成；脚本校验源文件，测试包构建只接受本机验证过的输出摘要。其他 FFmpeg 版本生成的编码可能不同。已对本次 720 个编号逐帧检查并确认解码后的 PCM 全为零。

确认手机无同名 DevProbe、没有播放其他音频、MFC 空闲并息屏。按 DevProbe 流程签装独立包。选新目录，逐次验收。测试使用私有跟踪实例，只在手机端汇总音频写请求次数，结束后删除实例。播放过程中仅在测试窗口获焦后读取编号，结束时再次核对焦点。脚本不保存屏幕图像。

```bash
bash tools/graphics/present/scan.sh "$serial" "$d/new-run" ijk
bash tools/video/release.sh "$serial"
python3 tools/video/check_clock.py "$d/new-run/run.log"
```

## 结果

每轮先确认空闲一秒写请求为零，应用 PID 内记录到 OH_AudioRenderer_Start，播放约 4.5 秒后采样一秒。AAC 缓存消耗超过 800 包。H.264 MFC 中断递增，二次渲染执行到第 601 帧以上，状态进入 DONE，MFC 释放检查通过。swr/a 在横屏切换阶段未通过焦点检查，未纳入结果。以下日志均相对 out/p2-ijkclock。

| 记录 | 播放时写请求 | 有效画面编号 | IJK 进度领先画面中位 ms | 绝对偏差 P95 ms | 编号更新间隔 P95 ms |
|---|---:|---:|---:|---:|---:|
| diag/a/run.log 原版 | 0 | 492 | 54.098 | 74.142 | 50.406 |
| swr/b/run.log | 100 | 493 | 58.178 | 74.692 | 50.312 |
| swr/c/run.log | 100 | 494 | 62.888 | 77.668 | 50.537 |
| swr/d/run.log | 100 | 490 | 47.178 | 64.693 | 50.917 |
| clean/a/run.log 清理构建路径后 | 100 | 491 | 59.539 | 76.710 | 51.214 |

原版只可用 --video-only 分析，默认验收必须拒绝。时差按约一秒一次的 IJK getCurrentPosition、查询前后 ACTIVE 时间中点、扫描缓冲区编号的单调时钟线性插值，减去编号对应的 (n−1)/30 秒。横屏取样约 16.5 秒。此处是播放器进度与画面的偏差，未直接取得 IJK 内部 OHAudio 硬件时间戳。不能把原版的偏差当成有效音画同步对照。PCM 请求计数包含重试，不能证明每次成功、可闻输出或物理声画同步。

最终移除主机 RUNPATH 并统一工作目录映射。clean 下独立编译与 final 下完整构建所得原始 libijkplayer.so SHA-256 均为 0d7a43504a0d5df55a2c54be4796701c7df0a9f4ae174f95927a35ac69e9715e。签名测试包与完整未签名 HAP 内的播放器库摘要均为 ed86ac73b7b8a87cd300233987f65a709ba2de007e0867fdf8aa8049fa583b97。完整包位于 final/OHBili-SecondaryRender-unsigned.hap，通过原工程 HAR/HAP 渲染库校验。完整包未安装。已卸载独立测试副本，原两版应用仍在，HDC 可用，设备息屏，wlan0 up，硬解实例与本轮跟踪实例均归零。

## OHAudio 位置与画面编号对照

Pixel 7 bus01，启动 6ad134d8，沿用上述 24 秒静音 AAC 编号片。初次尝试 base/a 只有 IJK 进度，因原工程链接预编译 libijksdl.so，修改的音频文件没有参与构建。该轮不计。新实验用固定版本的 IJK 源码编译同一 OHAudio 输出实现，重命名工厂函数，让 libijkplayer.so 内部直接调用它。两组均在原有的延迟计算处记录每秒一次的 OH_AudioRenderer_GetTimestamp，无额外位置查询。唯一实验变量为是否请求 40 ms 回调块。未设置实验变量的日常构建仍沿用原音频库。

在两条相邻的 CLOCK_MONOTONIC 音频时间戳间插值帧位置，除以 48 kHz，再减去首次观察到该编号时对应的视频时间 (n−1)/30 秒。负值表示音频位置落后于画面。片源两条轨道均从 0 开始，未单独测量 AAC 起始填充、渲染器内部补零、物理发声及面板发光时刻。每轮均得到 23 个位置样本。时钟数据不能用于推断蓝牙耳机延迟。

| 回调设置 | 画面编号数 | 偏差中位 ms | 绝对偏差 P95 ms | IJK 进度减音频位置中位 ms | 编号更新间隔 P95 ms | 超过 50 ms | 扫描结束 RSS 中位 KiB |
|---|---:|---:|---:|---:|---:|---:|---:|
| 默认 | 1477 | −36.612 | 57.842 | 97.075 | 50.953 | 112/1474 (7.60%) | 294136 |
| 40 ms | 1476 | −5.191 | 24.908 | 41.308 | 51.653 | 121/1473 (8.21%) | 294016 |

每组三轮，先默认后 40 ms，统计合并有效编号和各轮内相邻间隔。默认组三轮绝对偏差 P95 为 63.175、46.996、41.830 ms，候选为 21.105、36.656、16.032 ms。候选改善了本场景的时钟对齐，长间隔比例略升。留作可选构建，待测长播、拖动、倍速和不同采样率。请求值不保证所有设备均采纳。六轮每轮空闲时 PCM 请求为零，播放时每秒 100 次，MFC 解码和释放均通过。结束后两个原应用仍在，临时包、扫描目录和跟踪实例均无残留，设备息屏、wlan0 up，内核日志未匹配 GPU reset 或 Mali 故障。

### 复测与产物

沿用上文 IJK_ROOT、IJK_CACHE 和签装流程。不要设置 IJK_SWR_HAR 或 IJK_CONTROL。两组各用新的独立测试包，每轮先运行 scan.sh 再运行 release.sh，测试完卸载该临时包。

```bash
# 默认对照取 0，候选取 40
IJK_PCM_BLOCK_MS=40 IJK_PCM_TRACE=1 IJK_CLOCK=1 VIDEO_CLIP="$d/clock.mp4" bash tools/video/ohbili-build.sh
# 本机日志位于 out/p2-sink，trace 为对照，short 为候选
python3 -m tools.video.check_sink out/p2-sink/trace/{a,b,c}/run.log
python3 -m tools.video.check_sink out/p2-sink/short/{a,b,c}/run.log
# 不含测试片和时间戳日志的完整未签名候选
IJK_PCM_BLOCK_MS=40 bash tools/video/ohbili-build.sh
```

完整候选在 out/p2-sink/full/OHBili-SecondaryRender-40ms-unsigned.hap，SHA-256 为 5a80915714983d62cfb90d7abe20e40cb34ecfeb16bb5987d5cf2803358b5c19。HAR/HAP 可执行段匹配，含帧块设置函数，未包含诊断日志格式串，独立重编所得 libijkplayer.so 逐字节相同。完整包未安装。没有验证 OHBili 主版或 SA30 译音。

## 回退后的音频校准

在同一启动、相同 40 ms 回调和 glFinish 下，独立包首次进度达到 11 秒后调用 seekTo(2000)。回退完成通知只说明接口响应。另从 DRM 平面编号确认画面回退，从 IJK 回调的媒体末尾时间减去累计写入时长，得到 OHAudio 第一个采样点对应的媒体时间。回退时写入计数可能清零，也可能延续，需分开判断。用 48 kHz 的采样位置和单调时钟拟合时间轴。若各次推算的起点极差达到 10 ms，拒绝给出偏差结果。

沿用上文缓存、静音编号片源和独立包签装流程。另设以下变量。对照组将 IJK_EARLY_CLOCK 改为 0。每次测试结束后检查 MFC 释放并卸载测试包。

```bash
export VIDEO_CLIP="$d/clock.mp4" IJK_CLOCK=1 IJK_SEEK=1 IJK_FRAME_TRACE=1 IJK_PCM_TRACE=1
export IJK_GPU_SYNC=finish IJK_PCM_BLOCK_MS=40 IJK_EARLY_CLOCK=1
bash tools/video/ohbili-build.sh
# 签装后，run 指向新的输出目录
bash tools/graphics/present/scan.sh "$serial" "$run" ijk
bash tools/video/release.sh "$serial"
python3 -m tools.video.check_seek_clock "$run/run.log"
```

观察区间从第一张回退画面开始，分前 2 秒和后续约 8 秒。下表单位均为 ms。首帧从发起请求前一次进度查询结束起算。偏差为媒体时间与编号帧时间的绝对差 P95，基于软件时间戳和 DRM 轮询。首个有效音频位置之前的偏差由稳定采样时钟反推。此实验未测物理声光、手势响应或回退后直至播完的表现。

| 日志目录 out/p2-sink 下 | 计数清零 | 首帧 | 前段偏差 | 后段偏差 | 前段最大换帧间隔 |
| --- | --- | ---: | ---: | ---: | ---: |
| refseek/a | 否 | 247.61 | 24.97 | 25.07 | 83.02 |
| refseek/b | 是 | 212.20 | 133.43 | 19.57 | 101.21 |
| refseek/c | 是 | 256.05 | 124.37 | 24.69 | 67.43 |
| refseek/d | 是 | 263.59 | 119.35 | 21.28 | 66.34 |
| warm/a | 是 | 311.94 | 63.28 | 21.72 | 68.18 |
| warm/b | 是 | 328.70 | 71.27 | 21.69 | 69.67 |
| warm/c | 是 | 304.26 | 59.56 | 22.35 | 83.09 |

运行顺序为 seek 两轮初查、refseek 两轮、early 三轮、warm 三轮、refseek 两轮补测。每轮保留 run.log 和 release.log，12 轮均确认 MFC 实例归零。初查无媒体时间映射。early 以经过 120 ms 为门槛，首次读取仅写入 80 ms，延迟约 46 ms，随后约 106 ms。三轮时钟起点极差均超限，已弃用。

warm 仅在延迟为零时等累计写入至少 240 ms 再读时间戳，后续仍按原间隔更新。清零组各三轮，按轮取中位数。从请求到首次回读由 1119.15 降至 364.77 ms，前段偏差由 124.37 降至 63.28 ms，后段由 21.28 变为 21.72 ms。首帧耗时由 256.05 增至 311.94 ms，旧画面最后一次换帧到新画面首次出现的间隔由 132.53 增至 165.44 ms。暂不默认启用。下一步分离启动和清零后的校准策略，并检查旧帧在请求后的滞留。

另在不带任何测试环境变量的新 shell 中，仅设置上文 IJK_ROOT 和 IJK_CACHE，运行以下命令可构建完整候选。

```bash
IJK_PCM_BLOCK_MS=40 IJK_EARLY_CLOCK=1 IJK_GPU_SYNC=finish bash tools/video/ohbili-build.sh
```

本机 out/p2-sink/warm/OHBili-SecondaryRender-warm-unsigned.hap 通过 HAR/HAP 一致性检查，无测试片、音频映射和 GPUBlock 日志标记。此完整包未签装，真机使用独立测试副本。
