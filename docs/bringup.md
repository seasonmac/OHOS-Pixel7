# Pixel 7 首轮启动验证

## 已核验的结果

- 源码内核运行编号 pantah-stock-03，内核 6.1.124。Kleaf 完成 572 项，退出码 0，生成 boot、vendor_kernel_boot、dtbo、initramfs、system_dlkm 和 vendor_dlkm。六个文件都已通过 SCP 传到 Mac 并核对 SHA-256。
- OpenHarmony 隔离副本和锁定清单相符，复制时检测出的原树工作区差异记录在 out/openharmony-isolation/source-differences.txt。panther-gn-10 的 GN 生成退出码 0。完整 images 构建为 panther-images-01。
- 当前原厂包全文件 SHA-256 与官方一致。原厂 android-info.txt 的 bootloader 和当前设备一致，版本为 cloudripper-17.0-15902555，要求 vendor_kernel_boot 存在。
- 匹配原厂 BOOT 的 header v4、无 ramdisk。INIT_BOOT 含约 2.7 MB 的通用 ramdisk。原厂 VENDOR_BOOT 含独立平台 ramdisk，VENDOR_KERNEL_BOOT 含配套内核模块 ramdisk 和 DTB，不能仅由 BOOT 的内容推断其余启动输入。
- 使用当前版本的原厂 boot.img 做 fastboot 临时引导，设备通过 ADB 返回 Android 17 CP3A.261005.002.A1，证据在 out/stock-temporary-boot.log 和 out/android-after-temporary-boot.txt。
- 使用字节相同的原厂内核、添加启动标记后重新封装 BOOT，fastboot 接收但没有观察到 Android 启动完成或预计标记。随后通过 bootloader 重启并确认原版本 Android 正常运行。fastboot 输出仅证明传输和受理，未证明替换的启动参数生效。实验没有写入设备分区。
- Mac 已安装到工作区的 OpenHarmony 7.0 ARM64 SDK 提供 HDC 3.2.0f，已验证客户端可执行。服务器静态 ARM64 ramdisk 探针只完成编译和 ELF 检查，真机执行待验证。

## 构建与合并位置

- 内核源码构建证据在 out/pantah-stock-03/kernel/stock/，使用该次构建配套的模块、DTB 和 DTBO。
- OHOS 镜像构建日志在 out/panther-images-01/openharmony/build.log。镜像通过构建后，核对 ramdisk 与系统产物容量，再确定实机安装分区、模块载入及恢复顺序。
- 首次 OHOS 启动完成后，镜像中提供 /vendor/etc/ohos7-build-id，内容等于交付清单里的构建号。Mac 上用 scripts/collect-boot.sh 采集三次冷启动证据，随后按 docs/restore-stock.md 验收实际恢复。
