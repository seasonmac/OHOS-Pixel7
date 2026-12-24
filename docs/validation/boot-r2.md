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
