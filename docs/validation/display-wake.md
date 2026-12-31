# Pixel 7 重复亮屏请求失败

2026-12-26，panther，OpenHarmony 7.0.0.39，6.1.162，启动 37de4ab3。首次故障时运行原版 libdms.z.so。后续在 A 槽原内核上复现失配，刷入 wake-pair23 后相同场景及五轮常规唤醒通过。

## 已确认的故障路径

[现场记录](development-1224.md#2026-12-26-唤醒失败与现场恢复)中，面板 bl_power=4、CRTC 未激活且没有自刷新，电源服务仍为 SLEEP。DMS 收到 ON 并报告 state is already set。再次执行普通唤醒仍失败。只在面板确已关闭时同步 DMS 到 OFF 后，普通唤醒成功。

服务器和真机 libdms.z.so 的 SHA-256 同为 dbdfe1b992efc6bfee68583c6a91e051ff79166811b5a9ef5e5b0c327ba868be，libdisplaymgrservice.z.so 同为 0a78342552e8bc155fda89d84323a2ee94e6bc22e28c4897912dbaa2070cb470。匹配源码中的 DisplayPowerController::SetDisplayState 在缓存与请求相同时直接返回 false，未发送 DISPLAY_ON 及状态变化通知。ScreenController::UpdateState 遇到 false 后终止，OnStateChanged 无法继续触发正常上电。首次状态失配的原因仍未确定。

0081 只在 panther 重复请求 ON 时查询主屏 0 的 GetScreenPower。AbstractScreenController 将 DMS 屏幕号转换到 RS 并读取其电源状态。只有 POWER_OFF 才沿用正常通知流程。查询期间释放 DMS 锁，返回时若缓存已经变为 OFF 则放弃此次重放。不直接改写面板节点，不合成 OFF 事件。若 RS 也误报 ON，该修复不会生效。故障时没有同步记录 RS 的电源枚举值，不能从 DRM 状态倒推该值。

## 复测和构建

在仓库根目录运行，WAKE_SOURCE 指向与原库匹配的 OHOS 源码根目录。只需原始 dmserver/src/display_power_controller.cpp 即可进行方法对照测试。缺少输入时该项会跳过。

```sh
WAKE_SOURCE=out/trio2/wake21/ref python3 -B -m unittest discover -s tests -p test_display_wake.py
bash tools/power/resync.sh "$serial" query
```

3 项通过。测试编译原始和补丁后的 SetDisplayState 方法，模拟设备类型、RS 及事件接收端，检查正常 ON/OFF、重复 OFF、其他设备、RS 已开或未知或挂起、确认关闭时的事件顺序、查询过程中另一线程请求 OFF。真机只读查询显示 AWAKE、bl_power=0、dms=2、rs_power=0，0 对应 POWER_ON。见 out/trio2/wake21/baseline.log、query.log。

已有匹配 panther 构建产物的 Linux 主机上，在包含 patches/0081-panther-display-wake.patch 与 tools/power/build_wake.py 的目录执行以下命令。输出目录必须在源码树外且尚不存在。

```sh
python3 -B tools/power/build_wake.py "$OHOS_SOURCE" "$PWD/work"
```

脚本使用原 Ninja 命令和 Clang 文件覆盖，在独立目录编译单个对象及链接。两次候选结果相同，SHA-256 为 c4db87fc2781c0a9be1ab0da9fd3e61d0524f50be5fbafb6c0183ad10ecb2586。与原库对比，623 个动态导出、307 项未定义动态符号及 22 项 NEEDED/SONAME 记录一致。对照库仅重链接、剥离符号，整文件与原库不同，包含调试节处理差异。前 0x78bc0 字节仅 ELF 节表位置及字符串表索引三个字节不同。记录在 out/trio2/wake21/{first,repeat}/remote.log。

## 刷写前的验收条件

保持 HDC 和现有配置。上机前先解决启动槽及临时内核不匹配问题。在运行候选库后，核对实际加载版本。检查常规亮灭屏、长时间熄屏后按电源键唤醒、桌面触摸及应用前后台切换。若再现缓存 ON 而 RS 关闭，记录重放日志、AWAKE、实际背光、桌面响应、合成器及渲染进程的连续性。只出现正常亮灭屏不能证明失配恢复分支有效。

## wake-pair23 镜像和刷前基线

2026-12-26，启动 37de4ab3 的临时内核与 boot_a 不同。此前 gnss01 的 system 摘要已不再匹配，根分区以读写模式挂载。以 gnss01 为基线对比 /system 的 4558 个普通文件和 306 个符号链接，发现 libhapverify.z.so 已更新，另有 icudt72l.dat 从 userdata 挂载。符号链接目标逐字节一致。仅原样保留机上库，ICU 继续使用原挂载，不把 userdata 内容放进镜像。旧的 wake-super22 不含现场变更，不能用于本次刷写。

在仓库根目录使用下列命令生成配对镜像。live-hap.so 仅保存在本地，源自 HDC 回读 /system/lib64/libhapverify.z.so。device.files 是手机执行 `find /system -xdev -type f -exec sha256sum {} + && echo END` 的输出，已去除回车。系统或挂载内容变化需重新核对。

```sh
export PATH="/usr/local/opt/e2fsprogs/sbin:$PATH" LC_ALL=C
python3 -B tools/power/wake_pair.py out/trio2/gnss01 ../out/jsvm01/rollback/lp.bin \
  out/trio2/wake22/live-hap.so out/trio2/wake21/first/candidate/libdms.z.so \
  out/trio2/wake22/device.files out/trio2/wake-pair23
for name in rollback candidate; do
  (cd "out/trio2/wake-pair23/$name" && shasum -a256 -c SHA256SUMS) || exit 1
done
```

两份 super 均按 LP 布局逐段回读验证，十项镜像校验通过。回退版 super 为 c40895b2b0511aede9ea5b5cb4348e74502172b359dee5904e29d6083ab10843，候选为 9a8770aa6c4498a229faeb7fe2af9d404017bbe027460675eb9733a03ea76fe2。回退版按文件重建，不是读写挂载中的原始块拷贝。两版之间仅 libdms.z.so 的内容变化，权限、属主、安全标签一致。独立从两份 system.img 取回 libhapverify.z.so，均与手机 c5b8fc99 开头的摘要一致。

A 槽原内核首次重启 ID 41c2c3cb-82ec-4e29-9fb9-0336fd99d136，Build ID 4c898896903fe91d44e9ec99a07e2c63f8ffe8b4 与 boot_a 匹配。通过 `bash tools/power/test_stale_wake.sh "$serial" baseline` 在面板已关时单独向 DMS 发送 ON。DMS 变为 2，RS 仍为 3，bl_power=4。常规唤醒仍停留 SLEEP，复现后通过 resync 恢复。该试验重建的是失配状态，无法证明上次是哪一个进程触发了失配。原始记录在 out/trio2/wake22 下。

## 0081 真机结果

先由 fastboot 确认 panther、非 userspace、已解锁、当前 A 槽、super 容量 0x1fc800000。A 槽剩 1 次重试，重新激活同一 A 槽后确认 3 次，未切换至 B。仅写配对候选 super，7 段写入通过，44.685 秒。未擦除 userdata。启动 989748ac-f67c-412e-8a5f-79812c1018ac，内核 Build ID 与 boot_a 相同。system、vendor 回读与候选一致，设备仅暴露 dm-0 和 dm-1，另按 super 的扇区范围核对 LP、system_dlkm 和 vendor_dlkm 均匹配。boot、init_boot、vbmeta 和 vendor_boot 保持不变。foundation 935 的 libdms.z.so 可执行映射 inode 2760，与已校验的磁盘文件相同。

运行 `bash tools/power/test_stale_wake.sh "$serial" candidate`。该脚本会临时熄屏，仅适用于独占测试。正常关闭后 dms=1、rs_power=3。单独发出 DMS ON 后 dms=2、rs_power=3，电源服务为 SLEEP，bl_power=4。再执行普通 power-shell wakeup，原版保持 SLEEP，候选恢复 AWAKE、bl_power=0、dms=2、rs_power=0。11:53:48.477，PID 935 打印 panther: replay ON for powered-off primary screen。候选在此轮没有调用手动恢复。原始记录见 stale-before.log、stale-after.log 和 replay.log。

首次将五轮合并在一个 HDC shell 内时命令以 143 退出，第五轮另发唤醒成功。重新用五个独立 HDC shell 运行，每轮 power-shell suspend 等 2 秒，检查 SLEEP 和 bl_power=4，再 power-shell wakeup 等 2 秒，检查 AWAKE 和 bl_power=0。loop1.log 至 loop5.log 均满足条件，启动 ID、foundation 935、composer_host 931、render_service 951 及 hdcd 970 未变。滑动锁屏后桌面 EntryView 获焦，DevProbe 普通 HAP 安装、冷启动 246 ms、前台获焦、日志及卸载均通过。已恢复测试前的亮屏超时覆盖值 1000000000 ms。尚未验证长时间深睡、其他唤醒失败原因或连续冷启动。

正常重启至 191efb74 后复跑 test_stale_wake.sh candidate，成功复现 SLEEP、bl_power=4、dms=2、rs_power=3。普通 wakeup 恢复 AWAKE、bl_power=0、dms=2、rs_power=0，foundation 947、render_service 983、composer_host 938 均未重启。上滑后 EntryView 窗口 2 获焦，亮屏超时覆盖值恢复到 1000000000 ms。临时 Janeiro 与 GXP 模块和 DevProbe 均已清除，固件路径恢复。记录见 out/trio2/wake22 下 stale-reboot.log、desktop-reboot.log 及 reboot.log。
