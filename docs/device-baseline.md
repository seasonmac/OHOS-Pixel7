# Pixel 7 实机基线

2026-12-05，本机 Mac 从 USB ADB 读到以下信息。

| 项目 | 值 |
|---|---|
| 产品 | panther |
| Android | CP3A.261005.002.A1 / 16269273 |
| 活动槽位 | a |
| Bootloader | cloudripper-17.0-15902555，已解锁 |
| Verified Boot 状态 | orange |
| 安全补丁 | 2026-10-05 |
| 运行内核 | 6.1.162-android14-11-g9dd05ae3a1de-ab16261587 |
| 启动完成 | 1 |

与实机匹配的 Google 原厂包为 panther-cp3a.261005.002.a1-factory-857f0cec.zip，官方 SHA-256 为 857f0cec92b68893942b0dbaf44d26e43617be1ab4639b896268260f379555bf。原厂包在 Mac 保存和校验。

实机运行内核为 6.1.162。移植候选的 6.1.124 内核、同组模块及 DTB/DTBO 将独立验证。测试或恢复前请独立备份数据。

参考 [Google Pixel 原厂镜像](https://developers.google.cn/android/images/?hl=en#panther)。

本机 USB fastboot 实测活动槽 a、unlocked yes、is-userspace no。只读检查后正常重启回原版本 Android，ADB 再次确认启动完成。

| 分区 | 实测容量 |
|---|---:|
| boot_a | 0x4000000 |
| init_boot_a | 0x800000 |
| vendor_boot_a | 0x4000000 |
| vendor_kernel_boot_a | 0x4000000 |
| dtbo_a | 0x1000000 |
| vbmeta_a | 0x10000 |
| super | 0x1fc800000 |
