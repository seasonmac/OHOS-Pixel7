# Pixel 7 输入适配

2026-12-25，panther 6.1.162，OHOS 7.0.0.39。原机 r2 启动 ID
84779e12-5494-4fa0-a96d-723866857be7。AudioPolicyService -d 有 1 个输出设备
SPEAKER，输入设备为 0，优先输入为 NONE。蓝牙和 BLE 报告 enabled，未验证连接。

## 端点与配置

`sh tools/audio/routes.sh "$SERIAL"` 只读枚举 AoC 控件，原始数据在
out/p1-live/aoc-routes.log。声卡 googleaocsndcar 有 598 个控件，INTERNAL_MIC_TX
为 48 kHz S16LE 双声道，EP1 TX Mixer INTERNAL_MIC_TX 初始为 0。
/proc/asound/pcm 中 EP1 capture 对应 0,8。现有系统只给 audio_host
授予了控制节点和播放 0,5 的访问权。输入实验不调整通话、蓝牙或放大器增益。

使用已有服务器 OHOS 7 编译树，将 ports/phone/audio/capture 下的 build.py
和 route.h 复制到 out/panther 下独立的 mic.XXXXXXXX 子目录，按以下方式构建。
将 OHOS 设置为该源码树的绝对路径，WORK 为新建的子目录绝对路径。

```sh
python3 "$WORK/build.py" "$OHOS"
sha256sum "$WORK/libaudio_capture_adapter.z.so"
```

本轮目录 mic.FVRP2m0d，日志 build.log。编译使用已有 ninja 规则及依赖，
用 ALSA 替换采集侧 ADM 后端。只匹配 EP1 capture，按名称选择麦克风开关。
麦克风占用时拒绝接管，Stop 或 Close 时关闭本实例开启的路由。
本版只处理普通 PCM 采集，静音在返回缓冲区前处理，不提供硬件增益控制。
路由、静音、停止和进程异常退出后的行为仍需通过实际采集测试。

## 打包与核验

将候选库复制到本机 out/p1-audio/，PATH 包含 e2fsprogs。执行以下命令。

```sh
sh tools/audio/check_capture.sh "$SERIAL" out/p1-audio/libaudio_capture_adapter.z.so
python3 scripts/capture_incremental.py out/p1-kernel/r2/candidate \
  out/p1-rs/stock/lp.bin out/p1-kernel/link02 \
  out/p1-audio/libaudio_capture_adapter.z.so out/p1-audio/input01 \
  --expected ee221202eba80a3a3eb5dc546210d257a46b090ae41adf9d901cf519a8b0c5e4
```

真机临时目录动态加载通过，AudioBindService、AudioCloseService、
AudioInterfaceLibModeCapture 均解析成功，见 out/p1-audio/link.log。
只更换采集库、音频策略、HDI 端口以及 ueventd 的 pcmC0D8c 权限。
out/p1-audio/input01/capture.json 记录四个文件的哈希，SHA256SUMS 记录镜像。
通过两份 ext4 检查、130 个模块兼容性检查和 super 全部分区回读。
r2 回退包为 out/p1-kernel/r2/candidate/super.img。此次不修改 boot 和 vbmeta。

## input01 真机结果

在 fastboot 核对产品、当前槽 a、启动成功位和 super 分区大小后，仅更新
super，SHA-256 为 `e052cd90b0e6c44687c916e0169c414ef58cceb2cfbd530d6b49671068da500b`。
现机启动 ID 63249e33-3492-49a0-b1f5-bb61012ba2ec。以下日志均在 out/p1-audio/。

| 项目 | 实测 | 记录 |
|---|---|---|
| 刷写和启动 | bootevent.boot.completed=true，桌面、HDC 和开发者证书节点恢复，A 槽 02 0e 00 00，成功位保持。system 和 vendor 分区及四项变更哈希均匹配 | flash-input01.log、device.log |
| 音频策略 | hidumper -s AudioPolicyService -a '-d' 显示 1 个 MIC 和 1 个 SPEAKER。pcmC0D8c 为 0660 root audio_host，标签 dev_snd_file | device.log |
| 空闲 | 内置麦克风电源和 EP1 内置采集开关均为 0。audio_host 仅持有 controlC0 和 pcmC0D5p，未打开采集节点 | idle.log |
| 播放回归 | 6 秒静音流，67 次回调，298686 帧，欠载 0。空闲 PCM 请求 0，播放时成功 371 次，EAGAIN 365 次，最后 1 次未见随后重试，最大成功间隔 35.331 ms | render.log |
| 调试回归 | 同一设备签名 DevProbe 安装成功，PID 2806 命中 Index.ets 第 129 行，恢复后输出 tap=1，清理两个端口并卸载成功 | install.log、breakpoint.log、uninstall.log |

复测时先执行 `sh tools/audio/routes.sh "$SERIAL"`，用 hidumper 检查设备，
用 [静音播放步骤](development-1224.md#p1-静音播放) 和
[DevProbe](../../tools/devprobe/README.md) 检查回归。
此版已更新 system 和 vendor，confirm_r2.py 的分区哈希条件不再适用。
保留其原有限制。已签名 r2 内核及 rfkill 继续使用。

尚未开启录音或可闻播放。设备枚举、动态加载和静音流都不能代替真实收音、
回放或蓝牙耳机验收。下一轮应检查已授权应用的采集帧、静音、停止、重新打开和
休眠后的状态，并验证停止后 EP1 路由关闭。

## bus01 麦克风未授权基线

Pixel 7 panther，7.0.0.39，6.1.162，启动 6ad134d8。独立 DevProbe 的签名 HAP SHA-256 为 `9accbc07b28a8f9db1de51dfc681be8d69ce502a8f5f84f5f5890fffaa3b31de`。SDK 23 离线构建与验签通过。临时构建只声明前台 MICROPHONE 权限，默认应用权限保持不变。记录在本机 out/p1-mic/build.log、sign.log、idle.log。

| 采样点 | DevProbe PID | 权限 | BUILDIN MIC POWER STATE | EP1 TX Mixer INTERNAL_MIC_TX | audio_host 持有 pcmC0D8c |
|---|---:|---|---:|---:|---|
| 安装前 | — | — | 0 | 0 | 否 |
| 首次启动 | 23539 | -1 | 0 | 0 | 否 |
| 强停后重新启动 | 8690 | -1 | 0 | 0 | 否 |
| 再次强停 | — | — | 0 | 0 | 否 |

audio_host PID 959 始终一致。上述四个检查点通过，未申请权限、未点击采集，也未做连续路由监控。收尾确认测试包已卸载、设备息屏、Wi-Fi up。实际收音、停止后关闭路由、重新打开和音频回放尚未验收。

### 复测未授权状态

确认测试机息屏且没有同名应用。使用下列命令构建和签名。验证脚本会安装同一测试包、启动两次、只读检查 ALSA 控件和音频进程的文件描述符，结束时卸载并息屏。

```bash
dir=$(mktemp -d)
WITH_MIC=1 bash tools/devprobe/build.sh >"$dir/build.log"
WITH_MIC=1 bash tools/devprobe/sign.sh "$SERIAL" "$(tail -1 "$dir/build.log")" >"$dir/sign.log"
hap=$(tail -1 "$dir/sign.log")
bash tools/audio/mic-idle.sh "$SERIAL" "$hap"
```

### 授权后的采集测试（未测）

仅在本人同意且环境合适时单独安装上述测试包并打开 EntryAbility。点击“申请麦克风权限”完成系统授权后仍须点击“开始采集 3 秒”。页面隐藏或点击“立即停止”会请求停止。回调只累计帧数、变化缓冲区数量和峰值等，不保存或传输音频。等待第一次停止，再手动启动第二次。仅在本次进程内两次均正常结束时用以下命令核验。

```bash
pid=$(hdc -t "$SERIAL" shell pidof org.panther.devprobe | tr -d '\r')
hdc -t "$SERIAL" shell "hilog -x -P $pid -T DevProbe" | grep 'DevProbe: MIC ' >"$dir/mic.log"
python3 tools/audio/check_mic.py "$dir/mic.log"
```

按 48 kHz 双声道 S16LE 校验。每轮时长 2.9–3.5 秒，按实际时长换算的帧数误差不超过 10%，缓冲区长度为完整帧，有非零峰值且同一声道存在变化。此检查只覆盖应用回调。另需用 tools/audio/routes.sh 在采集期间和结束后检查路由及释放，确认信号与实际声音相关，再单独验证取消、切后台、唤醒和回放。

## bus01 采集路由故障恢复候选

Pixel 7 panther，7.0.0.39，6.1.162，启动 6ad134d8。未授权采集，本轮没有开启麦克风。仓库中的 ALSA 构建脚本和路由实现已更新，现机仍为原镜像。

### 复现与修复

原版在 EP1 控件写入成功、随后读回失败时返回失败，却未撤销已打开的开关。使用模拟控件复现，失败断言为 `!control && !g_pantherOwner && !opened`。关闭时如再次失败，旧代码仍保留即将释放的对象指针，上层包装也无条件报告成功。

- 仅在本次已写入开关且无法确认启用时执行回滚。初次读取失败或发现开关已被其他实例占用时不写入。
- 关闭开关失败时重试一次。停止仍失败时禁止重新开始，允许再停止或关闭。最终关闭失败仍向调用者返回错误，清除本地对象指针。持续硬件故障时不能保证开关关闭，后续打开仍须检查占用状态。
- 非所有者不得 drop 现有 PCM。重复打开已有句柄时不关闭正在使用的资源。停止后清除交错读取的初始化标记，让后续读取重新设参并启动。打开、准备和关闭与启动、读取、停止使用同一把包装层互斥锁。

### 验证范围

本轮只读拉取服务器现有 OHOS 源码、头文件、GN 配置和依赖，在本机用 SDK 23 交叉编译。输入目录为 out/p1-mic/ohos，保留原工程相对路径和 out/panther，包含 audio_capture_adapter.ninja、生成的 audio v6_1 头文件、ALSA 和 cJSON 头文件与动态库。SDK 构建与服务器 Ninja 构建共用 build.py 的 prepare 逻辑。输出目录须为新目录。

```bash
python3 -m unittest discover -s tests -p test_capture_route.py
python3 ports/phone/audio/capture/sdk_build.py out/p1-mic/ohos out/p1-mic/retest
sh tools/audio/check_capture.sh "$SERIAL" out/p1-mic/retest/libaudio_capture_adapter.z.so
sh tools/audio/routes.sh "$SERIAL" | grep -E 'BUILDIN MIC POWER STATE|EP1 TX Mixer INTERNAL_MIC_TX'
```

| 检查 | 结果 |
|---|---|
| 路由故障注入 | 本机及 Pixel 7 arm64 均输出 MIC_ROUTE_OK。覆盖已占用、初读失败、回读失败回滚、非所有者、重复停止、重新打开、关断重试、持续失败及 PCM drop 错误。控件与 PCM 为模拟实现 |
| 候选动态加载 | 真机临时目录 RTLD_NOW 加载及卸载通过，AudioBindService、AudioCloseService、AudioInterfaceLibModeCapture 均已解析。未调用采集接口 |
| 设备收尾 | audio_host PID 959 保持，未持有 pcmC0D8c，麦克风电源和 EP1 开关均为 0，Wi-Fi up，保持休眠 |
| 系统集成 | 未刷写，未替换系统库。服务器 Ninja 构建、真实录音、重启后采集、异常中断及并发关闭仍待验证 |

本机 out/p1-mic/candidate3/mock.log、resolve.log。故障注入程序由 SDK 23 clang 使用 `--target=aarch64-linux-ohos --sysroot="$sdk/sysroot" -std=c11 -Wall -Wextra -Werror -Iports/phone/audio/capture tests/fixtures/capture_route.c` 编译，在真机临时目录校验 SHA-256 后运行并删除。候选库 SHA-256 为 `07bda8a6b78dc2207d7a10c06b6de47355e8c45461457c0fb363cbc4bd12ce01`。现场 /vendor/lib64/libaudio_capture_adapter.z.so 仍为 `ee221202eba80a3a3eb5dc546210d257a46b090ae41adf9d901cf519a8b0c5e4`，与 input01 一致。候选的 SONAME 及 NEEDED 库集合与现场版本一致。

## hdr01 双侧扬声器静音路由

2026-12-25，Pixel 7 panther，OpenHarmony 7.0.0.39、6.1.162，启动 e9782723。现场 libaudio_render_adapter.z.so SHA-256 为 `aef89e77c30165fc58c470bd282159e2a4030a176c02756b6f19590d83e4f245`。**静音播放、双侧通路启停和停止后恢复通过。实际发声、声道分离、音量响应与录音未测。**

在没有其他音频流的手机上经 USB 执行。脚本用 SDK 23 编译只读控件工具和全零 48 kHz 双声道 OHAudio renderer。仅 --silent 模式启动播放，并按名称读取六类 DSP 保护状态。默认模式仍只读普通路由。探针不写混音器，不启动采集。播放期间由原系统适配器管理功放。

```sh
mkdir -p out/p1-speaker
sh tools/audio/routes.sh "$SERIAL" --silent >out/p1-speaker/retest.log
python3 tools/audio/speaker.py out/p1-speaker/retest.log
sh tools/audio/routes.sh "$SERIAL" | grep -E 'AMP Enable =|BUILDIN MIC POWER STATE|EP1 TX Mixer INTERNAL_MIC_TX'
```

本机 out/p1-speaker/a.log 为未采集保护读数的预试，不计入。b.log 起增加保护读回，c.log 起增加播放前保护条件检查，e.log 用最终脚本自动判定。每轮采样空闲、播放约 1.5 秒及 3.5 秒、停止后等待 6 秒四个阶段，控件逐项读取，非连续监控。

| 日志 | 最后写入帧 | 最后播放位置 | 按首末位置与时间戳估算帧率 Hz | 欠载 |
|---|---:|---:|---:|---:|
| b.log | 298686 | 287712 | 48051.4 | 0 |
| c.log | 298686 | 290592 | 48059.7 | 0 |
| d.log | 298686 | 290592 | 48047.0 | 0 |
| e.log | 294228 | 285792 | 48006.9 | 0 |

- EP6 Playback 与 TDM_0_RX 空闲时也为 On。四轮均看到两侧 AMP Enable、DAPM Main AMP 和 SPK 同步经历关、开、开、关。Digital PCM Volume 读数为 0、625、625、0，AMP PCM Gain 保持 17。这些数值仅为当前适配器的回归基线。
- 两侧 DSP1 Firmware 为 Protection，CSPL_ENABLE 与 CAL_SET_STATUS 为 1。CSPL_ERRORNO、过温、过冲与异常静音读数均为 0。内置麦克风电源、EP1 输入开关与 INTERNAL_MIC_TX 均关闭。
- idle.log 再次确认双侧关闭。end.log 中 audio_host 900、audio_server 539、hdcd 1071 保持，Wi-Fi 在线、手机休眠，未见临时目录残留。tests.log 记录回归结果。

## hdr01 普通 HAP 流音量与暂停

2026-12-25，panther，OpenHarmony 7.0.0.39、6.1.162，启动 e9782723。SDK 23，兼容 API 20，DevProbe 无申请权限。签名 HAP SHA-256 为 `32ff838c3ef413b8dfa60d88ac4aa48f9bcec4e3252b3bd7b545120534eee3b7`。在没有其他音频流、测试包未安装且手机息屏时运行。

```sh
export WITH_SPEAKER=1
bash tools/devprobe/build.sh
# UNSIGNED 为上一条输出末行
bash tools/devprobe/sdk-sign.sh "$UNSIGNED"
# SIGNED 为签名输出末行，使用新结果目录
bash tools/audio/speaker-hap.sh "$SERIAL" "$SIGNED" out/speaker-hap
python3 tools/audio/speaker_hap.py out/speaker-hap
```

每轮重启应用，写入 48 kHz 双声道全零 S16LE，检查输出设备、流音量、系统媒体音量、状态、回调帧数、欠载和两侧 DAPM。**八轮应用侧控制和释放通过**。均只有一个输出设备 SPEAKER，流音量从 0.25 调到 0，暂停、恢复后仍为 0，再调到 0.5。系统媒体音量在所有检查点均为 10。暂停稳定后两次读数间隔至少一秒，帧数不变，恢复后继续增长。功放最终关闭。未验证声压、静音实际效果和音质。

| 停止方式 | 轮次 | 最后一次运行读数至停止读数 ms | 停止后欠载计数 | 框架日志 |
|---|---|---|---|---|
| 直接停止 | 1、4、6、7 | 280、259、249、214 | 均为 2 | 四次排空成功 |
| 先暂停再停止 | 2、3、5、8 | 96、100、102、79 | 均为 0 | 四次排空均报 Illegal state:5 |

所有运行和暂停检查点欠载均为 0。计时包含 ArkTS 调度和日志开销。两组排空语义不同，不能将提前暂停作为无损修复。无法从计数推断可闻卡顿。原系统停止阶段问题仍未通过。

源码中 RendererInClientInner::StopAudioStream 对普通流持有写锁后调用 DrainAudioStreamInner(true)，后者只接受 RUNNING。暂停时返回失败，调用者继续停止。服务器 renderer_in_client_public.cpp 的 SHA-256 为 `342a0f4006d08190ccf3816cd187591fb5bd89cead743da5d5bd7ab8f896431c`。[0080 补丁](../../patches/0080-audio-paused-stop.patch) 仅在 RUNNING 时调用排空，保留原锁和运行态行为，未改欠载统计。已用 patch -F0 -p1 在本机源码副本验证，模拟测试覆盖三种状态与静态、卸载播放标志组合。本节 HAP 使用原库，后续的补丁验证见下节。

本机 out/p1-speaker/hap2/run2 含八份编号日志、before.log、after.log、remove.log 和 end.log。audio_server 539、audio_host 900、hdcd 1071 保持，未见新 DevProbe 崩溃，包已卸载，双侧数字音量及功放均为 0，麦克风关闭，Wi-Fi 在线，手机休眠。run1 为四轮预试，未计入表中。

## hdr01 暂停后停止的原生对照

2026-12-25，Pixel 7 panther，7.0.0.39、6.1.162，启动 e9782723。0080 已登记到 patches/series，作用于 foundation/multimedia/audio_framework。**独立原生进程验证通过**，当前手机系统仍使用原库。没有刷写、挂载、修改系统链接配置或重启服务。普通 HAP 使用补丁、整机重启及实际声音仍待验收。

### 构建与复测

以未应用 0080 的同版 OHOS 树为输入，包含 out/panther 的已编译产物。Mac 本轮按原目录结构只读取回 renderer_in_client_public.o 的 Ninja deps、audio_stream_client.ninja 的 solink 输入与版本脚本、目标 musl 头和库、平台 libc++ 头及目标运行库。使用 SDK 23 的 clang++ 和 ld.lld，平台 libc++ 命名空间为 __h，不能混用 SDK 应用头的 __n1。原规则的 CFI、LTO 和未定义符号检查均保留。

```sh
d=out/p1-speaker/client
python3 ports/phone/audio/compile_stop.py "$d/tree" "$d/rebuild"
bash tools/audio/stop.sh "$SERIAL" "$d/rebuild/libaudio_stream_client.z.so" "$d/retest"
python3 tools/audio/stop.py "$d/retest"
```

脚本要求新的输出目录。构建脚本校验原源码、GN 和系统库摘要，再对照原对象重链接、未改源码重编译、补丁编译三组。前两组 .text 与原库一致，候选不同。四组 SONAME、NEEDED 与 1140 个动态符号名称和类型一致。link5 和 link6 的去符号候选 SHA-256 均为 `938df36741e8852ba61bf5b28d20c0c36f20f9bf37a3e76ae01214a8920e4fbb`。不同路径或工具链可能改变摘要，部署前需核验构建结果。原库 SHA-256 为 `302a9f69ce5361ed3fdae1801ee78857746c3fe35d0ec8bdd9da9f69395737bd`。

### 真机结果

本机 out/p1-speaker/client/run2 的 1–8 号日志。每次新建一个使用全零 PCM 的 OHAudio 进程，仅对该进程设置 LD_LIBRARY_PATH，启动播放前与停止后读取自身映射。每秒采样一次，共六次，播放位置速率 47852.9–48082.7 帧/秒，运行中全部零欠载。按进程、会话号和日志顺序检查停止行为。run1 为预试，不计入。

| 客户端与路径 | 轮次 | 停止结果 | 停止后欠载计数 |
|---|---|---|---|
| 原库，暂停后停止 | 2、7 | 两次排空均报状态 5 错误，最终停止成功 | 0、0 |
| 0080，暂停后停止 | 1、8 | 两次均跳过无效排空，停止成功 | 0、0 |
| 原库，直接停止 | 3、6 | 两次排空和停止均成功 | 2、2 |
| 0080，直接停止 | 4、5 | 两次排空和停止均成功 | 2、2 |

直接停止计数增长仍可复现，0080 未改该路径或错误计数。end.log、after.log 显示系统原库摘要不变，audio_host 900、audio_server 539、hdcd 1071 保持，临时目录无残留，两侧数字音量及功放归零，麦克风关闭，手机休眠，Wi-Fi 在线。

## hdr01 直接停止的两次欠载

沿用 0080 原生对照的手机、系统库及候选摘要。2026-12-25，启动 e9782723-faa7-460c-846d-5485c27b3bd4。客户端额外线程约每毫秒查询一次 GetUnderflowCount 的预试见 out/p1-speaker/client/time1，直接停止期间观测间隔扩大到 264–299 ms，只观察到 0 跳到 2。正式取样移除查询线程，在原静音测试最后四秒附近采集 zaudio 跟踪。测试前要求跟踪关闭、缓冲区为空、时钟 local，完成后复查并恢复时钟。

```bash
d=out/p1-speaker/client
STOP_TRACE=1 bash tools/audio/stop.sh "$SERIAL" "$d/link6/libaudio_stream_client.z.so" "$d/trace1"
python3 tools/audio/stop.py "$d/trace1" --trace
```

每轮按进程、会话匹配客户端 Stop、服务端 HpaeRendererStreamImpl 的 Drain 和 Stop、HpaeSinkInputNode 的 underflow。8 轮跟踪记录均无覆盖，播放阶段每秒取样共 48 次，欠载数均为 0。下表以服务端 Stop 入口为零点，记录直接停止时两次空读的相对时间。

| 轮次 | 客户端 | 会话 | 第一次 µs | 第二次 µs | 停止后计数 |
|---|---|---|---:|---:|---:|
| 3 | 原库 | 100041 | -3516 | +18335 | 2 |
| 4 | 0080 | 100042 | -3095 | +18290 | 2 |
| 5 | 0080 | 100043 | -1532 | +20176 | 2 |
| 6 | 原库 | 100044 | -1402 | +20617 | 2 |

两次空读都在客户端请求停止和服务端开始排空之后。暂停后停止的另外 4 轮均无空读，原库两轮仍有非法排空日志，0080 两轮均无。服务器 audio_framework/services/audio_engine/node/src/hpae_sink_input_node.cpp（SHA-256 a41efee416c218ba7eb59aa2a274086200343b582e4a112bac7152b483cc71ea）中 ReadToAudioBuffer 在读失败时先发 UNDERFLOW，再对排空发 DRAINED。RendererInServer::HandleOperationUnderflow 在起播保护期后增加计数。该顺序与真机跟踪一致。0080 没有修复直接停止计数。本次未改计数规则，不能据此判断有可闻断音或尾帧丢失，仍需非零尾帧输出验证。

原始记录在 out/p1-speaker/client/trace1/1–8 号日志。after.log 和 end.log 显示双侧功放关闭，原库摘要保持，audio_server、audio_host、hdcd 进程未变，跟踪标志为 0，时钟恢复 local。

## hdr01 直接停止的尾帧核算

同一启动、原库、48 kHz 双声道静音。执行 `bash tools/audio/tail.sh "$SERIAL" out/p1-speaker/client/tail2`，已有日志用 `python3 -m tools.audio.tail out/p1-speaker/client/tail2`。zaudio 覆盖起播到停止，按会话统计 RendererInServer OnWriteData 请求，扣除 near underrun，再按每周期 960 帧减去最后一块 HPAE 补零。隔离测试期间若检测到其他会话则拒绝归因无会话号的补零标记。

| 回调帧 | 最终确认写入 | 非空请求 | 补零帧 | 起播空读 | 排空与停止空读 |
|---:|---:|---:|---:|---:|---:|
| 960 | 292800 | 305 | 0 | 6 | 2 |
| 1024 | 293888 | 307 | 832 | 4 | 2 |
| 4458 | 298686 | 312 | 834 | 4 | 2 |
| 4458 | 298686 | 312 | 834 | 0 | 2 |
| 1024 | 296960 | 310 | 640 | 0 | 2 |
| 960 | 295680 | 308 | 0 | 1 | 2 |

6/6 与 GetFramesWritten 一致。每轮应用填充量均比确认写入多一个回调块，未计为已写入。首个非空请求至排空前未见空读。这个结果仅覆盖服务端请求量，未直接读取扬声器驱动输出，也未证明非零尾帧、淡出或听感正常。
