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
