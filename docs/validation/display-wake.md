# Pixel 7 重复亮屏请求失败

2026-12-26，panther，OpenHarmony 7.0.0.39，6.1.162，启动 37de4ab3。手机运行原版 libdms.z.so。现场手动恢复成功，补丁 0081 已编译和离线测试，尚未上机。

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

## 真机验收条件

保持 HDC 和现有配置。上机前先解决启动槽及临时内核不匹配问题。在运行候选库后，核对实际加载版本。检查常规亮灭屏、长时间熄屏后按电源键唤醒、桌面触摸及应用前后台切换。若再现缓存 ON 而 RS 关闭，记录重放日志、AWAKE、实际背光、桌面响应、合成器及渲染进程的连续性。只出现正常亮灭屏不能证明失配恢复分支有效。
