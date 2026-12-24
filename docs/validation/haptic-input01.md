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
