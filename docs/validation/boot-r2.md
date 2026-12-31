# Pixel 7 r2 启动成功确认

适用实机 panther、OHOS 7.0.0.39、6.1.162、A 槽。此处记录的是打包后实际运行的
r2。B 槽不可启动，不能作为回退。保留 r2/rollback 文件和 HDC。

## 故障及证据

此前重启若无主机干预会消耗重试次数。真机上 misc 偏移 2048 的记录和
boot_a、boot_b 的 GPT 属性均为零。实际使用 devinfo 3.15，布局参考
[Google DevInfo.h](https://android.googlesource.com/device/google/zuma/+/e55232fbacd5e2c46b3c41333178c679900f870a/interfaces/boot/aidl/DevInfo.h)
和 [BootControl.cpp](https://android.googlesource.com/device/google/zuma/+/e55232fbacd5e2c46b3c41333178c679900f870a/interfaces/boot/aidl/BootControl.cpp)。
该参考来自另一款 Pixel，已用本机的版本、槽位、计数和 fastboot 结果交叉核对。

| 阶段 | A 槽记录 | 实测 |
|---|---|---|
| efaf3ff8-bfd4-4d10-95b1-4436564e70af | 02 04 00 00 | 当前槽位 A，2 次剩余，successful 未设置 |
| 确认后 | 02 06 00 00 | 128 字节记录回读与预期一致，仅修改偏移 49 的成功位 |
| 进入 bootloader | fastboot 报告成功 | slot-successful:a=yes，slot-unbootable:a=no，slot-retry-count:a=2，B 槽仍不可启动 |
| 直接 fastboot reboot | 02 0e 00 00 | 启动 ID 38fd6620-460a-4d87-aa31-27016e4ce514，bootloader 置 fastboot_ok，成功位保持，剩余 2 次 |
| HDC 软件重启 | 02 0e 00 00 | 启动 ID 84779e12-5494-4fa0-a96d-723866857be7，HDC、桌面、证书设备恢复，wlan0 up。成功位保持，剩余 2 次 |

全程没有执行 set_active、切槽、擦除、写 GPT、改重试计数或操作 OTP。
首次重启后的只读检测因额外的 fastboot_ok 标志拒绝识别，检查后将该组合纳入
已成功的只读状态，写入条件未放宽。日志保存在本机 out/p1-kernel/r2/slot/ 下的
confirm.log、fastboot.log、after.log、after-soft.log。设备原始备份仅保留在本机。

## 复测

```sh
python3 tools/boot/confirm_r2.py "$SERIAL"
```

默认只读启动记录，使用 SDK 23、HDC 和临时设备探针。检查设备型号、A 槽、
UFS LUN、分区节点、启动完成参数、桌面、渲染服务、证书节点和已验证的五个
分区哈希。成功时 plan=0，不再写入。若重新部署完全相同的 r2 后成功位被清除，
先确认开发机和应用正常，符合唯一允许的初始状态时可追加 --confirm。
其他版本需重新验收。工具不会随每次开机运行，也不会对未知镜像确认成功。

## 区分临时内核与分区内核

只读复测命令为 `python3 -B tools/boot/compare_kernel.py "$serial" out/p1-kernel/r2/candidate/boot.img`。先比对 boot_a 的完整 SHA-256，再从 Android boot v3/v4 的 LZ4 内核中定位主内核 Linux notes，排除两个内嵌 vDSO 的 GNU notes。与当前 /sys/kernel/notes 比对，匹配返回 0，不匹配返回 1。该命令不会修改启动记录。

启动 37de4ab3，boot_a 与 r2 存档一致，系统和厂商分区与 gnss01 一致。两边 uname 版本均为 6.1.162-android14-11-panther-ohos61，但存档内核 Build ID 为 4c898896903fe91d44e9ec99a07e2c63f8ffe8b4，运行内核为 8be82db71f537664d00f6619223d7449f6d24716。A 槽偏移 48 的四字节为 02 0c 00 00。当前启动不证明存档内核已正常启动，未设置成功位。记录见 out/trio2/health05/live.log 和 kernel.log。

## 37de4ab3 临时内核识别

运行内核 Build ID 8be82db71f537664d00f6619223d7449f6d24716 与服务器 out/xpm-check.Y2AhKhvy/obj/vmlinux 相同，与 boot_a 中的 4c898896903fe91d44e9ec99a07e2c63f8ffe8b4 不同。服务器 Module.symvers 与本地 out/p1-kernel/link02/Module.symvers 的 SHA256 均为 ed35cfb11930c8bf01b0fd050050545ec9c92dbc6c8e127ec6a91b858a4f5312。该次运行不能证明 boot_a 成功启动。此前检查发现 A 槽成功位已清除，B 槽不可启动。本轮未修改 DevInfo，未重启或刷写。

## wake-pair23 独立校验

原来的 r2 入口不变。仅对已刷入的 [wake-pair23](display-wake.md) 候选，使用下列只读复核指令。

```sh
python3 -B tools/boot/confirm_r2.py "$serial" --wake-pair23 --backup out/trio2/wake22/slot
```

这一配置另行固定 system、vendor、vendor_boot 和 libdms 摘要，核对正在运行的内核 Build ID 与 A 槽存档一致、根文件系统只读、映射名称、显示进程、HDC 和亮屏状态。仍沿用 r2 工具原来的槽位记录格式及唯一允许的初始值，不适用于临时内核。启动 989748ac 的第一次检查记录在 out/trio2/wake22/slot-check.log，retry=2 active=1 successful=0 plan=1，128 字节本地备份读回一致。只读检查不改变启动成功位。

经单独授权，在卸载相机测试 HAP、确认桌面获焦后，同一命令追加 --confirm。复核内核、镜像与既有 128 字节备份后，仅置 A 槽成功位，逐字节回读匹配。正常重启到 191efb74 后再次执行不带 --confirm 的命令，返回 retry=2 active=1 successful=1 plan=0，内核 Build ID 仍与 boot_a 匹配。B 槽未改动，仍不可作为回退槽。记录见 out/trio2/wake22 下 slot-confirm.log、reboot.log 和 slot-reboot.log。
