# Pixel 7 移植进度与验收清单

2026-12-23，分支 `codex/reproducible-build`。当前可在真机上开发和验证应用。下一步优先确保从仓库构建的整包能复现手机上的版本。

## 当前真机

已在 Pixel 7 A 槽刷入 [P0 混合对照包](p0-source.md#真机刷写验证)，保留用户数据。系统启动到锁屏，HDC 可用，四个分区与构建清单一致。仍有 321 项使用历史对照文件，136 项依赖固定输入，详见[待处理清单](p0-outstanding.csv)。

## 刷写前的基线

本次通过 HDC 只读检查。硬件标识为 panther，槽位 A，OpenHarmony 7.0.0.39，内核 6.1.162-android14-11-panther-ohos61。PID 1 为 init，bootevent.boot.completed 为 true，Shell 可执行命令。Wi-Fi 已连接，蓝牙和 BLE 已启用。SELinux 为 Permissive。仅观察到一次运行状态，未关机、刷写或恢复设备。

RenderService 已加载 panther ICD、Mali 和 Vulkan 库。[图形清单](../performance/panther/native-vk/tested.sha256) 的 12 项 SHA-256 与手机全部一致。此前的[原生图形实测](../performance/panther/native-vk/VALIDATION.md)覆盖 EGL 窗口、视频播放、桌面切换和任务截图，三轮切换中 460 次屏幕刷新均匹配 GPU 提交，RenderFrame P95 为 24.26 ms。该数值衡量绘制跨度，不能直接换算成帧率。

## 代码和镜像的差距

- [补丁序列](../patches/series)已收录 0069 至 0076，覆盖窗口显示 ID、锁屏手势、媒体库空批次与析构、可选配置、输入法、Wi-Fi 权限脱敏和任务截图。当前没有逐项证明这些补丁都已进入在用系统。
- [桌面切换](../performance/panther/switch/README.md)记录早期工作进程方案。[原生图形](../performance/panther/native-vk/README.md)对应当前设备。集成时优先采用原生路径，避免直接叠加两套 RenderService 改动。
- [系统服务](../scripts/panther-services/README.md)、[内核](../scripts/panther-kernel/README.md)和[显示诊断](../scripts/hilog-fix/README.md)保留历史增量构建步骤，依赖当时的编译目录。历史整包按 [phone162](phone162.md) 构建，复用私有 system 和 vendor 基线，独立编译的组件不会自动进入镜像。

## 按优先级验收

|优先级|工作|通过条件|
|---|---|---|
|P0|复现当前整包|固定源码、工具链和私有输入，按序应用补丁。将 Launcher、原生图形、服务库及权限配置纳入构建，核对镜像回读、模块签名和组件哈希。记录所有与手机不同的文件及原因。|
|P0|验证安装与恢复|按[刷机检查](flash-gate.md)核实设备、分区、备份与原厂包。净安装后用同一镜像连续三次完全关机再开机，按[采集说明](collect-boot.md)保存不同 boot ID、启动原因、挂载、服务及 Shell 证据。最后按[恢复说明](restore-stock.md)验证 Android 型号、指纹、槽位和启动完成。|
|P1|收紧开发权限|分类处理 AVC，切至 Enforcing 回归，收敛 root HDC 和调试权限，验证签名、启动校验与升级回滚。|
|P1|稳定性与功耗|跨多个 Wi-Fi 自愈周期测网关、DNS、断线重连和在线视频。循环休眠唤醒、充电、低电量及内存压力，记录耗电、温升、RSS、崩溃、GPU reset 和内核异常。|
|P1|外设逐项实测|覆盖蓝牙配对和音频、扬声器和麦克风、屏幕旋转与传感器、相机预览拍摄、蜂窝通话与数据、GNSS、NFC、指纹。分别标明通过、失败或未测，服务已启动只能作为初步证据。|
|P2|图形与应用体验|复测浏览器 WebGL、视频音画同步、切换长帧和截图延迟，覆盖 HDR、非线性缓冲区及受保护内容，检查安全窗口不会泄露图像。|

## P0 集成前的离线检查

Mac 上 56 项基础 Python 测试和 17 项原生图形测试通过。新增脚本通过语法检查，新增补丁可解析，序列与目录的 78 个补丁文件一致。Mac 的入口、工作区、暂存及采集模拟套件未全部通过，环境缺少 sha256sum、flock 等工具。构建机已有的 874ed7a 版本通过前三项和 47 个采集模拟用例。新增代码尚需在 Linux 上完整构建和回归。
