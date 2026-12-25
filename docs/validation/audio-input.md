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
