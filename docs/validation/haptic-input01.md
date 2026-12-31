# input01 振动基线

panther 7.0.0.39、6.1.162、启动 63249e33。仅验证短时振动。以下操作会请求
160 ms 振动，不读取触摸或按键事件。

## 硬件路径

在仓库根目录运行 `sh tools/haptic/run.sh "$SERIAL"`。先调用 NDK，再通过设备名
cs40l26_input 查找 evdev。使用 FF_PERIODIC 和 FF_SINE，周期 6 ms，幅度 48/255，
只清理本次分配的 effect。驱动关闭了 FF_RUMBLE，不能以该能力判断硬件缺失。
本机 out/p2-input01/haptic.log 中 Shell 调用返回 201，日志为 CheckVibratePermission failed。
直接驱动测试读取 /sys/bus/i2c/devices/8-0043/default/vibe_state，
第 16 ms 由 0 转 1，第 181 ms 回到 0，持续 165 ms。这只证明驱动状态切换，
没有人工确认手感或测量机械振幅。运行脚本的整体退出状态包含 NDK 检查。

## 应用路径

按 [DevProbe 文档](../../tools/devprobe/README.md) 编译并安装调试 HAP。核对
1080×2400 竖屏的 probePulse 标题包含 (540,630)，应用有 ohos.permission.VIBRATE。
点击标题仅请求一次 160 ms touch 振动。脚本检查焦点、进程及本次请求日志，
同时采样驱动状态。下列验证在 input01 应当失败。

```sh
hdc -t "$SERIAL" shell "$(cat tools/haptic/app-device.sh)" > "$OUT/app.log"
python3 tools/haptic/check.py < "$OUT/app.log"
```

调试包 SHA-256 为 013554045050f4df508758f38b150a8b0a3863eb24723fb4c1b226bf7ea72cb6。
三次请求均返回 14600101。末次见本机 out/p1-haptic/app.log。
同一时刻 MiscdeviceService 的 StartVibrateThreadControl 报 No vibration found，
对应 CheckDeviceIdIsValid 返回空集合。驱动状态未进入 1。已卸载测试包。

## 接入缺口

真机存在 /vendor/lib64/libvibrator_driver.z.so 和 HDI 2.0 服务库，但
/vendor/etc/init/hdf_devhost.cfg 未找到 sensor 或 vibrator 主机，进程映射未发现
libhdi_vibrator。下一步检查 hdf_default.hcb 的设备注册和服务发现，接入
drivers/peripheral/vibrator/hdi_service_2.0 的产品 VDI 扩展
libhdi_product_vibrator_impl.z.so，并核对设备节点的最小访问权限。
先实现枚举、定时振动和停止，再验证预设效果。不能用直接设备测试替代应用验收。

## haptic01 真机修复

2026-12-25，[构建步骤](../../ports/phone/haptic/README.md)。服务器增量目录
out/panther/haptic.SoQ48re8。实测使用 HDI 2.0 服务已有的单设备分支，
替换默认 VDI，沿用框架设备编号。HCB 和 hdf_devhost.cfg 追加索引 9，
不改变前九个服务。UID 3034，附加组 6696，进程仅持有目标 event3 输入节点。
本机出包目录 out/p1-haptic/haptic01，回退组 out/p1-audio/input01。

|文件|SHA-256|
|---|---|
|super.img|3ca587313879bce4e50811ca05f8ecbac55b4427adeba2e509ce54ecbad41934|
|vendor.img|47259184eca0b5b852f094fccb5c442012ea4334156c4af039c4c5084f32bd4b|
|libhdi_vibrator_impl.z.so|116702f3311ae1908db56a7a3ad2ec30ad4d8f056fc452d89fc135e483c66f4b|

首次普通 reboot bootloader 只重启到系统。直接 RESTART2 曾等待
aoc_alsa_remove，确认 audio_host 持有 pcmC0D5p，向该进程发送 TERM 后恢复。
后续按 [r2 记录](debug-r2.md) 核验并临时加载原厂 pixel-reboot.ko，
使用 HDC target boot -bootloader。检查 panther、A 槽、successful=yes、
解锁、非 userspace 和 super 容量 0x1fc800000。只刷 super，未重新激活槽位，
未擦除数据。flash.log 与 readback.log 记录刷写和首次启动的分区校验，
LP、两份 DLKM、system 和 init_boot 与 input01 一致，vendor 与候选相同。
重启后复算 vendor 一致。版本仍为 OHOS 7.0.0.39、6.1.162。

|测试|CS40L26 状态 1 持续时间 ms|本机 out/p1-haptic 下日志|
|---|---|---|
|首次启动 78eb0416，原调试包 160 ms|170、160、170|first-1 至 first-3.log|
|软件重启 0a38dc63，原调试包 160 ms|160、160、170|warm-1 至 warm-3.log|
|新增测试包请求 800 ms，160 ms 后主动停止|150、160、150|cancel/test-1 至 test-3.log|
|进入 SLEEP 再唤醒，新增测试包 160 ms|160、150、150|cancel/regular-1 至 regular-3.log|

每次均有新请求和对应成功日志，状态 0→1→0。采样约 10 ms 一次，
含调度误差。重启初期 reboot-1.log 未取得焦点，不计入有效样本。
唤醒后首次 aa start 返回并发提示，已有测试窗口获焦，点击及驱动响应有效。
不据此判定应用启动成功率或深睡唤醒。新增测试包 SHA-256 为
d0e2c2458025a8b878c4b6f8eea0e1f0d901c587afa59b7972a7f65eab05d857。
cancel/debug.log 记录命中 Index.ets 第 162 行，恢复后 tap=1，转发已移除。
最终已卸载本次测试包，MIC 和 SPEAKER 仍各枚举一个。未验证预设振动、
自定义波形、振幅或用户手感。

主动停止复测需确认 Cancel test 覆盖 (840,630)，常规定时测试仍为 (540,630)。

```sh
hdc -t "$SERIAL" shell "mode=cancel
$(cat tools/haptic/app-device.sh)" > "$OUT/cancel.log"
python3 tools/haptic/check.py --cancel < "$OUT/cancel.log"
```

## fence01 预设触感

2026-12-25，Pixel 7，OpenHarmony 7.0.0.39，内核 6.1.162，启动 bde5e630。本机 out/p1-preset。系统仍运行 haptic01 的 VDI，vibrator_host PID 915。普通调试 HAP 两次确认 isSupportEffect 和 getEffectInfoSync 对三种触感均返回不支持。第二次同步观察 CS40L26 状态始终为 0，预设验收脚本按预期拒绝。对应 baseline.log、app.log、check.log。

### 候选实现与构建

系统 PlayVibratorEffect 会先拒绝不支持的效果，VibratorThread::PlayEffect 按查询得到的时长等待并调用 StartByIntensity。现有 VDI 未报告任何预设。新候选通过同一组参数实现 GetEffectInfo、Start 和 StartByIntensity，保留定时、停止、状态查询及已有权限检查。三种单脉冲均使用 6 ms 正弦周期，时长与峰值为开发机初始选择，未经手感标定。强度按百分比缩放并向上取整，超过范围或未知效果不会启动。

[服务器构建步骤](../../ports/phone/haptic/README.md#预设触感候选)。haptic-control.TRIpYJgV 原版对照和手机库摘要均为 116702f3311ae1908db56a7a3ad2ec30ad4d8f056fc452d89fc135e483c66f4b。新的 presets.JbO8Ok4g 候选 SHA-256 为 02b0107c94a7df1cf4c1c39bab0aa6d97fe5c364c6f6d4b6850dd739ea39a596。两次不同工作路径的候选库整文件摘要不同，生成的 vdi.cpp 和 .text 分别一致。动态导出名称与类别、HCB 与原版一致。候选库留在服务器，未部署。

### 独立真机验证

[隔离程序](../../tools/haptic/presets.cpp) 编译同一份打补丁后的适配器，用本地类型代替 HDF 接口定义，真实执行 evdev 上传、播放、停止、释放和状态读取，不注册服务。运行会产生七次短振动。三次记录分别为 first、awake、sleep 下的 result.log，后两轮在唤醒及再次息屏后执行。

|预设|目标时长 ms|峰值|100% 实测 ms|50% 实测 ms|
|---|---:|---:|---|---|
|soft|48|24|50、48、49|44、46、52|
|hard|72|48|71、70、73|70、73、68|
|sharp|24|42|25、27、24|24、25、22|

三次 hard 在驱动活动约 15 ms 后主动停止，活动总时长为 27、29、25 ms。未知效果、0 和 101 的输入被拒绝。只验证了振动状态和持续时间，未量测机械振幅，未证明用户可感知差异。收尾时状态 0，服务 PID 不变，已卸载测试包并息屏。

### 复测

```bash
mkdir -p out/p1-preset
bash tools/haptic/presets.sh "$serial" out/p1-preset/new
HAPTIC_PRESETS=1 bash tools/devprobe/build.sh
# 按 DevProbe 说明签名，确认同名包不存在后安装。手机息屏，应用未启动。
hdc -t "$serial" shell "$(cat tools/haptic/presets-app.sh)" >out/p1-preset/app-new.log
python3 tools/haptic/check.py --presets <out/p1-preset/app-new.log
```

最后一项需要部署候选后验证。要求应用报告三种预设可用并成功发起，未知效果不支持，驱动依次出现三次符合时长的活动。还需回归定时振动、主动停止、重复请求和重启。

### bus01 真实 VDI 工厂与预设查询

2026-12-25，Pixel 7，OpenHarmony 7.0.0.39，6.1.162，启动 6ad134d8，vibrator_host PID 933。原服务器临时目录已不可用，按[本地 SDK 方法](../../ports/phone/haptic/README.md#本地-sdk-交叉编译与真实-vdi-工厂检查)重新编译对照和预设版本。两份产物的动态导出名称、符号类型和 NEEDED 库列表与现机库一致。系统编译参数中的 ThinLTO 链接优化级别会影响虚表导出，首版缺少虚表，未使用。

| 检查对象 | SHA-256 | soft / hard / sharp 时长 ms |
|---|---|---|
| 手机原库 | 116702f3311ae1908db56a7a3ad2ec30ad4d8f056fc452d89fc135e483c66f4b | 0 / 0 / 0，均不支持 |
| 本地对照 | 736417d1c378161e9628d46a97a1c19306e5ee4915bfcf8e99c6b159015df507 | 0 / 0 / 0，均不支持 |
| 本地预设候选 | a69089084fedc2e4a4e993cb9a3bc28f531196f4cef07e54c6ea7a92233d23c9 | 48 / 72 / 24，均支持 |

本机 out/p1-preset/live/check2.log。每份库均通过两轮创建、初始化、枚举单个振动器、查询和销毁。未知名称均返回不支持和零时长。测试使用系统 C++ ABI 和原始 HDF 接口头文件，核对 hdfVdiDesc，未替换现机库或启动振动。此处时长是 VDI 声明值，不能作为 HAP 驱动实测时长。驱动开始和结束状态均为 0，服务进程保持不变。
