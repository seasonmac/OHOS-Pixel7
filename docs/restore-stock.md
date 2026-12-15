# Pixel 7 原厂恢复

目标设备为 Pixel 7（panther），当前原厂版本为 Android 17 CP3A.261005.002.A1。恢复在 USB 直连手机的 Mac 执行。

## 恢复材料

- 匹配当前设备的 Google 官方原厂包为 panther-cp3a.261005.002.a1-factory-857f0cec.zip。
- SHA-256 为 857f0cec92b68893942b0dbaf44d26e43617be1ab4639b896268260f379555bf。
- 官方原厂包和校验信息见 [Google 原厂镜像列表](https://developers.google.cn/android/images/?hl=en#panther)。

## 恢复验收

1. 在 Mac 上重新以 shasum -a 256 校验原厂包，解包到独立目录。
2. 在 bootloader 模式用 fastboot devices、getvar product、getvar version-bootloader 和 getvar current-slot 记录连接设备、机型、实际 bootloader 和当前槽位。只有目标是已记录的 panther 时继续。
3. 按解包且核验过的 Google flash-all.sh 流程恢复原厂分区。原厂流程会清空用户数据，请先确认已完成备份。保留执行输出。整个恢复过程绑定同一 USB 设备，若本机同时接入其他设备则先断开。
4. 完全关机后开机。进入设置向导或桌面。如果 ADB 授权在恢复时被清空，完成必要设置并在设备上重新授权 Mac。
5. 核对 adb shell getprop ro.product.device 的值为 panther，ro.build.fingerprint 与恢复包一致，sys.boot_completed 为 1。保存当前槽位、boot ID、恢复包哈希及 ADB 证据。
6. 恢复成功后把证据通过 SCP 回传到服务器当前构建号的 evidence 目录。

本跑通记录当前仅有只读 fastboot 检查及回到现有 Android，正式原厂恢复在 OHOS 三次冷启动完成后执行。
