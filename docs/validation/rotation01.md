# 横屏点击与 ArkWeb 窗口恢复

2026-12-25，Pixel 7 panther，OpenHarmony 7.0.0.39、内核 6.1.162、VPR 3。
本机记录目录 out/p2-rotate。对照 HAP 为同一台机器签名的 org.panther.devprobe，
SHA-256 为 5f300cc794c3ed00bdb841c0d0e1fd83f1bcb78f2de0878abb30751dae59dcab。

## 触摸取消

原 haptic01 桌面在 MainAbility 启动时按 1080×2400 初始化手势区域。
前台切到 2400×1080 后，右边缘阈值仍为 1080 − 16 × 3 = 1032。
ArkUI ClickRecognizer 已命中 probeTap，但按下后、抬起前收到 Operation canceled。
关闭 WebGL 同样复现。新版本在单指 DOWN 时读取默认显示的当前逻辑尺寸，
同一手势的 MOVE 和 UP 沿用这次快照。读不到尺寸时放行，不消费此次 DOWN。

竖屏启动 DevProbe，点击 (120,1265) 转至 Rotation 1，确认获焦。
在 y=896 依次点击 x=1031、1032、1200、1030。
edge.log 中第 1、4 次成功，另两次被取消。edge-after.log 中四次均成功。
right.log 另测横屏右边缘从 (2380,555) 滑到 (1830,555)，速度 3500。
Launcher 记录 backEventCall，焦点从 DevProbe 交还 EntryView，恢复 Rotation 0。

## 构建与刷写

按 [Launcher 构建说明](../../performance/panther/switch/README.md#横屏手势修复)
编译。两次独立构建的签名包摘要不同。重编产物的证书链、签名配置及除
ets/modules.abc 外的全部归档条目均与真机原版相同，两个新包的 ABC 字节一致。
日志 launcher.log 和 rebuild.log。Hvigor 提示依赖安装状态及资源警告。
使用本机 e2fsprogs 和已验证的 haptic01 镜像打包。

```sh
python3 scripts/rotation_incremental.py out/p1-haptic/haptic01 out/p1-rs/stock/lp.bin \
  out/p1-kernel/link02 out/p2-rotate/Launcher.hap out/p2-rotate/rotation01
```

|文件|SHA-256|
|---|---|
|新 ABC|03dc2d959c3f239187e0828228971ef03c372a09f6a6a49eeb0727f08da3c8ac|
|已刷 Launcher.hap|d727d048e286609cd663437f428dddc59bc975003917782a9cc6a150d4cdc891|
|system.img|ae4a4d5dbbb3bc7cad85978990ab06f0ae617d2f46f3f22f80bfa37d5e549e6e|
|super.img|91cdd412ff57a498c0be5e922005b1f95573ed922a9f1f3aaf067ea78b469a1b|

刷前核对 system_a、vendor_a，使用已核验的原厂 pixel-reboot.ko 进入
bootloader。确认 panther、A 槽 successful、已解锁、非 userspace 和 super 容量。
仅刷 super，未清数据。flash.log 记录 7 段成功写入。Launcher 进程从
/system/app/com.ohos.launcher/Launcher.hap 映射，新摘要一致。

## 窗口和图形回归

按 [DevProbe 四向测试](../../tools/devprobe/README.md#四向旋转和-arkweb-恢复)
从竖屏开始，依次切到横屏、倒竖屏、反向横屏和竖屏，然后回桌面并返回应用。
每次检查显示尺寸、窗口尺寸和焦点。点击 Input test 后复用原 WebGL 1 和 2
上下文，每个上下文重画 8 帧 64×64，逐像素验证。初次创建时的两个 PASS 不计入恢复次数。

|阶段|点击|恢复读回|日志|
|---|---:|---:|---|
|haptic01，0a38dc63|3/5|6/10，两个横屏点击未触发|before.log|
|rotation01，c4a91bfa|5/5|10/10|after.log|
|软件重启，f02efe23|5/5|10/10|warm.log|

重启初期 reboot.log 仅取得页面首次布局，未完成首组显示校验，保留为无效样本。
重新核实显示服务就绪再运行完整测试。readback.log 记录重启后 system、vendor、
两份 DLKM、init_boot、LP 元数据和 Launcher 摘要均与预期相符。

单独测试横屏 SLEEP 后唤醒。sleep.log 显示锁屏取得焦点，未在锁屏上注入点击。
再次用 aa start 将同一 DevProbe 切回前台，resume.log 中 PID 保持 2696，
Rotation 1、2400×1080，点击后两个上下文均通过。debug.log 记录 ArkTS 断点
命中 Index.ets 第 188 行、恢复 tap=1 和转发清理。haptic.log 记录振动状态持续
160 ms。已卸载本次测试包并恢复息屏。

本轮使用窗口方向 API 和 uitest 注入。尚未验证机身转动触发的自动旋转、
真实触摸和多指操作。WebGL 回读不证明面板最终像素或独立浏览器的行为。
