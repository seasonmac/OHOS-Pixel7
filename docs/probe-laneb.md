# Lane B 探针（T2-probe）：源码内核启动标记与模块装载证据

分支 `codex/panther-probe`。完整中文报告见本机
`.superpowers/sdd/task-2probe-report.md`；原始证据在 Mac `out/probe-laneb/`。

## 结论（退出条件已达成）
- 自有构建标记：`ohos7_probe=panther-stock-03-f900b44`，出现在源码内核
  `Kernel command line:`（pstore console-ramoops-0，第 401/404 行）。
- 源码内核启动：`Linux version 6.1.124-android14-11 ... Thu Jan 1 00:00:00 UTC 1970`
  （epoch 构建时间 = pantah-stock-03 自有构建，区别于原厂 6.1.162）。
- 模块装载证据：62 个模块 `Loaded kernel module`，79 次尝试，11 个 `Unknown symbol`
  失败（vh_sched/vh_mm 等，恰证明 6.1.124 内核与 6.1.162 原厂模块的差异）。
- 设备可回原厂：实验后干净重启回原厂 Android（6.1.162，boot_completed=1，
  bootreason=reboot，bootloader 解锁，verity enforcing，分区匹配原厂 vbmeta）。

## 可复现方法（E13）
1. `probe/build-marker-boot.sh`：解包 pantah-stock-03 `boot.img` 取内核，用
   **plain** cmdline 标记 `ohos7_probe=panther-stock-03-<buildid>` 重打包，
   `avbtool add_hash_footer` 补回 AVB footer（64MiB）。
2. 设备保持**全原厂**（init_boot / vendor_kernel_boot / dtbo / boot 均原厂，
   不做持久写入），`fastboot boot marker-boot.img` 临时引导。
3. s03 内核打印标记 → 原厂 init 装载原厂 GKI 模块 → 内核 panic
   （`exynos4_timer_resources: unable to determine tick clock rate`，s03 内核 +
   原厂 dtbo 的定时器时钟不匹配）→ panic 保留 console-ramoops → 自动重启回原厂
   Android → `adb shell cat /sys/fs/pstore/console-ramoops-0` 无 root 读取标记与模块日志。

## 「重打包 boot 标记不可见」根因（E1–E4 对比 E13）
1. **AVB hash footer 被剥离**：`unpack_bootimg`/`mkbootimg` 重打包会丢掉 boot.img
   末尾的 AVB footer；Pixel bootloader 拒绝无 footer 的 `fastboot boot` 镜像。
   原失败镜像 `out/panther-stock/probe-bootargs/boot.img` 16.6MB、无 `AVBf`；
   E13 补 footer 后 64MiB、含 `AVBf`，引导成功。
2. **`androidboot.*` 进 bootconfig 而非内核 cmdline**：bootloader 把 `androidboot.*`
   移入 bootconfig（root 才能读 `/proc/bootconfig`，体现为 `ro.boot.*` 属性），
   不留在内核命令行。原失败实验用 `androidboot.ohos7_probe=`，故 cmdline 不可见；
   E13 改用 **plain** `ohos7_probe=`，留在内核 cmdline 并被打印、"passed to user
   space"（即 init_early 从 cmdline 取 fstab 的通路）。
3. **观测通路**：干净启动会清 pstore；无 root 时须靠 panic 保留的 console-ramoops。
4. **boot v4 generic ramdisk 在 init_boot**：boot.img 内 ramdisk 被忽略，故探针
   ramdisk 放 boot.img 不执行（E6）；放 init_boot 则崩溃后自动重启仍回探针，无法
   落到原厂读取 pstore（E7–E11 均失败）。cmdline 标记法规避了该矛盾。

## 文件
- `probe/panther-probe.c`：freestanding 静态 PID-1 探针（探索性 artifact；init_boot
  路线未成功，标记证据以 cmdline 法为准）。
- `probe/build-probe-images.sh`：探针 ramdisk / init_boot / vkb 镜像组装（E6/E7）。
- `probe/build-marker-boot.sh`：**可用**的源码内核 cmdline 标记镜像构建（E13）。