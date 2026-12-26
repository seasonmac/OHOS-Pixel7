# DevProbe

用独立包 org.panther.devprobe 测试 ArkUI 开发流程。仅声明陀螺仪和振动权限，不依赖 OHBili。Mac 需配置 DevEco Studio、OpenHarmony SDK 23 和 hdc。以下命令在仓库根目录运行。

```bash
bash tools/devprobe/build.sh
# 将最后一行输出作为 UNSIGNED，SERIAL 取已确认的 Pixel 7 序列号
bash tools/devprobe/sign.sh "$SERIAL" "$UNSIGNED"
```

调试使用 sign.sh 的设备签名路径，在 r2 实机通过。旧内核缺少 /dev/code_sign，
会报 9568404。最后一行是 SIGNED 路径。临时目录内含密钥及设备标识，
不上传或提交。sdk-sign.sh 的普通分发签名仍只适合安装和日志测试。

先执行 `hdc -t "$SERIAL" shell bm dump -a`。仅在列表成功返回且没有该包时执行安装。已有同名包时不要覆盖或卸载。操作前解锁设备。

```bash
hdc -t "$SERIAL" install "$SIGNED"
hdc -t "$SERIAL" shell aa start -a EntryAbility -b org.panther.devprobe
hdc -t "$SERIAL" shell pidof org.panther.devprobe
hdc -t "$SERIAL" shell hilog -x -T DevProbe
```

核对当前进程和时间，页面显示 Input test · 0。点按一次应变为 1，日志应有 page ready、load status=0 和 tap=1。

## ArkTS 源码断点

使用 Node 22 或更新版本、DevEco Studio 附带的 ws 库和同次编译的源码映射。
仅在当前 DevProbe 已由本次测试安装的情况下运行。脚本会停止并以 -D
重新启动测试应用，使用两个临时本机端口，结束后移除转发。
在原生竖屏 1080×2400、默认缩放下操作，保持屏幕解锁。

```bash
DEBUG_DIR="$(dirname "$UNSIGNED")/../../cache/default/default@CompileArkTS/esmodule/debug"
bash tools/devprobe/debug.sh "$SERIAL" "$DEBUG_DIR"
```

脚本核对编译产物的 this.taps++ 与源码映射，等待 DevProbe 前台窗口，
在输入测试按钮中心点击一次。必须命中对应脚本和行号、返回命中 ID，
且继续运行后同一进程输出 tap=1。启动暂停不计入。若调整 UI 布局，
需重新测量按钮位置。结束后仅卸载本次安装的包。

点按 Gyroscope 按钮，静置六秒，确认日志有 gyro stopped，记录样本数、时间跨度、X 轴范围和异常数。再次点按验证退订后仍能收到样本。离开页面时自动停止。

仅卸载本次新安装的测试包。执行 `hdc -t "$SERIAL" uninstall org.panther.devprobe` 后重新查询包列表并确认包已消失。保留当前启动 ID、安装返回值、应用自身日志和断点结果，不保存其他应用的日志。

## 连续动画的显示间隔

在真机确认固定 60 Hz 或 90 Hz 模式。点击 10 s · Motion test 后看到圆点连续转动时立即开始采样。保持测试页在前台，不触摸屏幕。示例使用 60 Hz，模式未知或动态切换时不计算长帧比例。

```bash
run=$(mktemp -d)
python3 performance/panther/scroll/panel_intervals.py "$run/panel.txt" --target "$SERIAL" --hz 60 >"$run/result.json"
python3 performance/panther/scroll/panel_intervals.py "$run/panel.txt" --hz 60
```

采集器在目标机上只读访问 CRTC 0 的调试事件、TE 和完成计数，约 4 秒抓取 21 个快照。核对日志中 sweep start 和 sweep complete 之间覆盖整个采集时段，记录应用版本和启动 ID。采样首尾没有进展时检查动画是否停止、是否出现卡死，保留异常记录。禁止将异常轮次当作正常样本删除。

报告以 DECON_FRAMEDONE 时间差为准，P95 使用向上取整的百分位序号，长间隔严格大于标称刷新周期的 1.5 倍。它反映整屏提交完成节奏，无法单独证明应用内容变化、输入延迟或实际像素点亮时间。设备未提供调试节点时记录受阻，不能用 RenderFrame 耗时替代。

Pixel 7 当前模式字段显示 90 Hz，但实测 TE 每秒约 60 次。模式与实际节奏不符时请保留间隔分布，勿使用基于标称模式的长帧率作性能判据。10 秒动画在本机的完成回调约 20 秒才到达，请在前 10 秒连续运动时取样。

工具仅在同窗口 TE 平均频率与 --hz 相差不超过 2 Hz，且各段偏差均不超过 10 Hz 时计算长间隔比例。超出范围或旧记录没有 TE 时，threshold_verified 为 false，长间隔数量和比例均为 null。保留原始 P95 和最大间隔。阈值用于排除明显模式不符，不能证明面板全程固定刷新。

## 离线 WebGL

按上面的 SDK 测试分发签名流程安装并启动。点 WebGL，内嵌 ArkWeb 从包内加载 webgl.html。两个独立 canvas 分别创建 WebGL 1、2 上下文，拒绝有重大性能限制的路径。每个上下文绘制 8 帧，红绿通道取像素坐标，蓝色随帧变化，逐像素比对。查看当前 PID 的 DevProbeGL 日志，需看到两种 API 均有 PASS 及 Mali-G710。该页面不请求网络或新权限。

息屏再唤醒，确认 DevProbe 有焦点，必要时重新 aa start 并记录。点 Close WebGL 再点 WebGL，两轮。仅保留本次同一 PID 对应的 6 条日志。关闭 WebGL 后可继续 Motion test。此项覆盖 Web 组件销毁重建，未测独立浏览器和保留原上下文的恢复。

## 四向旋转和 ArkWeb 恢复

先核对仅安装了本次测试包，使用 VPR 3、1080×2400 竖屏。Rotate 每次请求
横屏、倒竖屏、反向横屏、竖屏中的下一个方向。打开 WebGL 后，
Input test 每次点击都会在原上下文上分别重绘 WebGL 1 和 2 的八帧并校验所有像素。
以下命令会停止并重启测试应用，中途回到桌面，再次启动同一应用。

```sh
hdc -t "$SERIAL" shell "$(cat tools/graphics/rotation-device.sh)" > "$OUT/rotation.log"
python3 tools/graphics/rotation.py "$OUT/rotation.log"
```

此测试用系统注入点击。物理触摸、转动机身后的方向识别及实际面板像素需要单独验证。

## 多指和自动旋转

点击圆点区域中的 Touch pad，测试双指缩放、三指滑动。Auto rotate
仅修改本应用窗口的方向策略，并订阅重力传感器。Portrait 停止订阅并恢复竖屏。
详见[操作步骤和仪器读数](../../docs/validation/touch-rotation01.md)。

## 光感和距离

冷启动时为 EntryAbility 传入 `--ps probe optical` 以进入黑白背景测试，整个过程约 16 秒。结束或切后台时退订。启动参数只在 onCreate 处理，复测前先停止本次安装的 DevProbe。无参数时仍进入 Index。参见[固定背光测试](../../docs/validation/optical01.md#显示内容对照度的影响)。

## Vulkan 上屏

仅在 `WITH_VULKAN=1` 构建时打包 libpresent.so。使用 `--ps probe present` 冷启动图形测试，详见[着色器构建、截图和计时](../../docs/validation/vulkan-present.md)。

## 无声 AVC 播放

设置 VIDEO_CLIP 为本地生成的测试片绝对路径时，构建脚本仅在临时副本中加入 Playback 页面和 rawfile。使用 `--ps probe video` 冷启动，静音循环播放，切后台时暂停。见 [MFC 验证报告](../../docs/validation/video-mfc.md)。

## 主线程 ArkTS CPU 采样

仅用于已按上文安装的本次 DevProbe。保持当前 HAP 对应的 DEBUG_DIR，关闭占用同一调试会话的 IDE。CPU_PROFILE 指向不存在的新文件，父目录须存在。未设置时只执行原断点测试。

```bash
profile_dir=$(mktemp -d)
CPU_PROFILE="$profile_dir/main.cpuprofile" bash tools/devprobe/debug.sh "$SERIAL" "$DEBUG_DIR"
```

第一次点击命中 Index.ets 断点并恢复，关闭断点调试后第二次点击在主线程用 hidebug 采样 32 段计算。计算结果必须为 71743。脚本从测试包私有 files 目录导出 devprobe.json，检查主线程 ID、时间轴、源码行和 profileSlices 调用 profileBatch 的真实样本，再以 0600 权限保存。默认不会覆盖已有文件。文件包含调用栈和运行时信息，仅供本地分析。可按本轮日志的 DevProbe PID 复算。

```bash
python3 tools/devprobe/cpu_profile.py "$profile_dir/main.cpuprofile" "$PID"
```

该镜像在应用运行期间直接发送 Profiler.start 曾导致两次崩溃。默认 CPU_PROFILE 路径使用应用主线程的 hidebug 接口。另可在同一安装上单独测试调试协议，使用新文件名运行以下命令。

```bash
ARK_PAUSED_PROFILE=1 CPU_PROFILE="$profile_dir/paused.cpuprofile" bash tools/devprobe/debug.sh "$SERIAL" "$DEBUG_DIR"
```

此模式以 `--ps probe pausedCpu` 启动，脚本在第一次点击断点暂停时开始采样，恢复并运行 8 组各 20000 次计算，在第二次点击断点暂停时停止采样。协议返回的 Index.ts 位置由本次构建的 sourceMaps.json 映射回 Index.ets。脚本检查校验值 81796、主线程和调用栈。此模式和 hidebug 负载不同，耗时不能直接比较。详见[真机验证](../../docs/validation/ark-cpu.md)。

### 无源码断点采样

当前 hdr01 原库可对已安装的调试版 DevProbe 主动暂停、采样并恢复，无需在源码行设置断点。仍需同次构建的 DEBUG_DIR 将采样栈映射回 ArkTS。按上节准备 profile_dir 和空闲 HDC 端口，确保竖屏且无 IDE 同时连接。不要同时设置 ARK_PAUSED_PROFILE 或 ARK_CHECK_DISPATCH。

```bash
ARK_INTERRUPT_PROFILE=1 CPU_PROFILE="$profile_dir/interrupt.cpuprofile" bash tools/devprobe/debug.sh "$SERIAL" "$DEBUG_DIR"
```

测试脚本发送两次 Debugger.pause，通过两次点击让应用进入下一段 JS。每次收到暂停事件后，先用 Profiler.enable 的 HiLog 请求和响应验证 VM 主线程正在处理命令，再启停采样。响应线程不对或日志不完整时退出，失败时停止本次测试进程。样本包含暂停和调试通信开销，不能把采样文件的总时长用作计算耗时。

单独设置 ARK_CHECK_DISPATCH=1 且不设置 CPU_PROFILE 可在普通断点测试前观察运行中的 Profiler.enable 响应线程。此模式不会发送 Profiler.start。原库上直接运行中启停曾崩溃，详见[真机记录](../../docs/validation/ark-cpu.md#hdr01-无源码断点采样)。

## 前台 GNSS 测试

```sh
export WITH_GNSS=1
bash tools/devprobe/build.sh
# unsigned 取上一步最后一行的 HAP 路径
bash tools/devprobe/sign.sh "$serial" "$unsigned"
```

单独构建此变体。确认 org.panther.devprobe 未安装后按常规流程安装启动。启动仅查询系统开关和授权状态。经用户同意后开启系统定位、点「申请前台定位权限」并选择精确定位，再点「开始 30 秒测试」。切到后台或点「停止」会取消订阅。检查 PantherGnss 日志的 released、星表数、最大卫星数、GNSS 和其他回调计数，不输出坐标。GNSS 回调只按来源和时间筛选，无法据此证明定位精度。测试结束恢复原开关、卸载本次安装的包。

为便于拔线后移到窗边，先确认定位开关及前台授权已生效，在测试地点再按「开始 30 秒测试」，保持页面在前台。看到「已停止」后接回 USB，在卸载前读取应用私有目录的最后一轮摘要。

```sh
hdc -t "$serial" file recv /data/app/el2/100/base/org.panther.devprobe/files/gnss.json "$out/gnss.json"
```

本机测试用户为 100。每次开始先写 pending，结束用临时文件替换，只保存停止原因、释放标志、耗时和计数，不保存位置、星号或信号值。若页面提示保存失败，不要使用旧文件。只有 reason=timeout 且 released=true 且 elapsedMs 达到 30000 才算完成整轮，仍要独立核对驱动是否待机。firstReportMs、firstGnssMs 为开始后至首次星表或首次本轮 GNSS 回调的毫秒数，-1 表示未收到。peak 为星表卫星数峰值；其他来源或过期回调只计入 other。卸载时一并清除私有文件。
