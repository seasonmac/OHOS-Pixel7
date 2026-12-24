# Pixel 7 设备调试验收

2026-12-24，OpenHarmony 7.0.0.39，6.1.162-android14-11-panther-ohos61。
采用 4edda06 的 r2 包及同一份 SDK 23 DevProbe。日志根目录为本机
`out/p1-kernel/r2/run/`。镜像描述和原始备份见上级目录。试验未擦除用户数据。

| 阶段 | 结果 | 证据 |
|---|---|---|
| 刷写前 | 设备签名通过，安装返回 9568404，delivery sign profile failed | sign.log、install-before.log |
| 刷写 | fastboot 确认 product panther、非 userspace、已解锁、当前槽 a，依次写入 super、boot_a 和 vbmeta_a | flash-candidate.log |
| 第一次进入系统 | 启动 ID f7fc22a7-515c-4af2-bb3e-3a6e3e399e3d。HDC 恢复。boot、vbmeta、dm-0、dm-1 和 rfkill 的哈希与 candidate 一致 | device-r2.log |
| 首次安装 | 相同 HAP 安装成功，aa start 输出 load status=0、page ready，aa attach 成功。另以 -D 启动，PID 3073 命中并继续执行 | install-after.log、breakpoint.log |
| 经过引导菜单重启 | 启动 ID efaf3ff8-bfd4-4d10-95b1-4436564e70af，应用保留，PID 2608 重新命中。wlan0 up，桌面已启动 | reboot.log、breakpoint-reboot.log |
| 卸载再安装 | 应用列表确认移除，重装同包，PID 2617 命中并继续执行。再次卸载，确认无残留包 | uninstall1.log、install-again.log、breakpoint-reinstall.log、uninstall2.log |

HAP SHA-256 为 `a5b8253a10b974b1c2df490a8def80736db86f05c262aa42ad4dc2e05d19fa57`。
按 [DevProbe 步骤](../../tools/devprobe/README.md) 复测。调试器通过本地 HDC 转发，
用源码映射将 Index.ets 第 129 行对应到 Index.ts 第 312 行。三次均收到了
scriptId 2、零起始行 311、列 16 的命中 ID，继续后有 tap=1，已清理转发。
单独的 aa attach 只验收附加命令。未验证 DevEco 图形界面断点。

## 签名范围

两轮启动均出现 buildvariant=user、developer_mode=1，设备节点
/dev/code_sign 为 root:installs 0660，标签 dev_code_sign。安装服务的
DeliveryProfileToCodeSign 对调试配置提交证书。PerformCodeSignatureCheck
对 OpenHarmony SDK 包还会检查 IsSupportOHCodeSign。
本机 /system/lib64/libcode_sign_utils.z.so 与候选包一致，SHA-256 为
`62edccc4bf7fa0b6ffd18c742b43a0052880f252e667f17a8a8774a505414cc0`，
该函数跳转到 0x1913c 返回 false。DevProbe 的 compileSdkType 为 OpenHarmony。
使用原配置，没有修改验签开关。安装后 verity-debug.log 记录 4 个 HAP 均为
ENODATA。结果不能外推到其他 SDK、部分文件签名或完整 XPM。

## 首次部署时的启动风险

更新见 [r2 启动成功确认](boot-r2.md)。以下保留确认前的数据。

B 槽不可启动，A 槽尚未自动标记 successful。普通 target boot -bootloader
首次只触发重启。核对原厂 vendor_kernel_boot 中的 pixel-reboot.ko 与机上
/data/local/tmp/pixel-reboot.ko 相同，SHA-256 为
`5515f705e287bf09f4fe0e4d2cf7594992ba210bef585ce0d4c7fc0ef9955c14`。
确认依赖后临时加载，才能可靠进入引导菜单。初始 A 槽剩 1 次，刷写前重新
激活同一槽位后为 3。第一次进入 r2 后在引导菜单实测为 2，successful 仍为 no。
复测重启前重新激活 A 槽并确认计数为 3，最后一次启动后的计数未直接读取。
自动确认启动成功仍需处理。避免连续无人值守重启，不切换到 B 槽。
