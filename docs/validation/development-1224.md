# Pixel 7 开发机首轮实测

2026-12-24，panther，OpenHarmony 7.0.0.39，6.1.162-android14-11-panther-ohos61。boot_a、vbmeta_a、system_a、vendor_a 回读 SHA-256 与 p0-comparison-01 一致。全程同一启动 ID，未重新刷写。主机原始记录目录为 out/p1-live，不提交个人设备信息或签名材料。

## 开发流程

- 使用 OpenHarmony SDK 23 构建 DevProbe，编译模式 debug。设备调试证书签名和 SDK 验签成功，但两次安装返回 9568404。第一次 installd 日志显示 DeliverySignProfile 错误 -773，IoctlCertOperation 打开设备失败，errno 2。更新模板中已过期的有效期后仍失败。需核实当前内核与用户态签名组件的设备接口。
- 使用 SDK 普通应用测试分发证书签名，首次安装和两次覆盖安装成功。aa start 后 hilog 显示 load status=0 和 page ready。通过 uitest 读取可点击控件位置并注入点击，收到 tap=1。此项覆盖软件输入链路，未验证物理触控面板。
- hdc jpid 可见进程，但 aa attach 返回 10106002，明确拒绝分发签名应用。断点调试未通过。已移除临时端口转发并卸载本次安装的 DevProbe，确认应用列表中无残留。

## P1 网络及传感器

- Wi-Fi 第一次观测中 /proc/net/route 只有直连路由。增加 RTM_GETROUTE 查询后，wlan0 网关可用。wifi02.jsonl 连续 180 轮，首末采样相隔 359.18 秒。网关 ICMP 响应 180/180，系统解析 api.bilibili.com 成功 180/180。解析耗时中位数 83.60 ms，P95 114.71 ms，最大 126.206 ms。carrier_changes 保持 0，网关未变化。结果只覆盖已连接状态，未确认三轮自愈周期，未测断网重连、热点和视频连续性。
- sensor1.txt 记录 SDK 原生接口约 6 秒内返回加速度 122、重力 121、磁场 100 个样本。三路时间戳分别递增，退订成功。加速度和重力平均模长为 9.840 和 9.810 m/s²。磁场未校准。shell 订阅陀螺仪返回 201，该轮整体退出码 6。
- DevProbe 通过普通应用声明 GYROSCOPE 权限。gyro2.log 两轮订阅分别收到 132、131 个样本，时间跨度 5963.32、5917.82 ms。两轮均无非有限值或时间戳异常，退订调用正常返回。尚未验证转动方向、精度、休眠恢复和停采失败候选补丁。

## P2 显示基线

对 DevProbe 连续旋转动画前段采集 CRTC 0 的 DECON_FRAMEDONE 事件。单位为毫秒。

| 记录 | 相邻间隔数 | 采样跨度 | 中位数 | P95 | 最大 |
|---|---:|---:|---:|---:|---:|
| motion01.trace | 275 | 4616.479 | 16.606 | 16.814 | 33.379 |
| motion02.trace | 278 | 4616.482 | 16.604 | 16.757 | 16.996 |

panel-rate.log 独立复测，系统启动后 523.98 至 534.03 秒，面板 refresh_rate 与 op_hz 均显示 90，TE 从 5422 增至 6028，完成计数从 1457 增至 2060。折合每秒约 60.30 个 TE 和 60.00 个帧完成事件。不能因此认定面板达到 90 Hz，也不能把按 90 Hz 阈值统计的长间隔比例解释为真实掉帧率。534.03 到 536.04 秒期间 TE 继续增长，完成计数保持不变。动画配置为 10 秒，三次 onFinish 日志约 20 秒才出现。需分别检查面板时序及动画完成通知，不能将回调耗时当作可见动画持续时长。

### 同步 TE 采样复测

按 [DevProbe 步骤](../../tools/devprobe/README.md)重新安装同一测试包，点击 Motion test 后以 --hz 90 采集 motion03.trace。21 个快照间 TE 平均 60.13 Hz，281 个完成间隔覆盖 4682.21 ms，中位 16.605 ms，P95 16.740 ms，最大 33.121 ms。工具已将长间隔比例置空。该轮只核对到 sweep start，卸载前未确认完成回调，不用于回调耗时统计。已卸载并确认测试包不在列表中，设备恢复息屏。

## P1 亮度和唤醒

- backlight.log。自动亮度关闭，power-shell wakeup 后依次执行 power-shell display -o N，每档等待一秒。N 为 60、125、180、90 时 /sys/class/backlight/panel0-backlight 下 brightness 与 actual_brightness 同步为 851、1750、2521、1269。power-shell display -r 后两者回到 2521，hidumper -s 3308 的 DeviceBrightness 前后均为 179。未测物理照度及自动亮度。
- wake.log。交替执行 power-shell wakeup 和 power-shell suspend 各五次，每步等待两秒，用 hidumper -s PowerManagerService -a "-s" 确认五次 AWAKE 和五次 SLEEP。CRTC 0 frame_done_count 从 2217 到 2227，每次唤醒增加 2。underrun_cnt、ecc_cnt、idma_err_cnt 均为零。render_service、composer_host 和 hdcd 进程号保持不变。/sys/power/suspend_stats 的 success 和 fail 均保持零，深度休眠未验证。USB 接入时电池为 100% 且显示 Charging，未验证充电电流或插拔。

## P1 静音播放

在无其他播放的开发机上执行以下命令。探针仅填零，不调整音量，不读取麦克风。需要访问独立 ftrace 实例，探针退出时移除临时文件和实例。

```bash
sdk=$HOME/Library/OpenHarmony/Sdk/23/native
mkdir -p out/p1-live
"$sdk/llvm/bin/clang" --target=aarch64-linux-ohos --sysroot="$sdk/sysroot" \
  -Wall -Wextra -Werror -O2 tools/audio/render.c -lohaudio -o out/p1-live/render
sh tools/audio/probe.sh "$SERIAL" out/p1-live/render
```

audio-trace4.txt。6 秒空闲期 audio_host 对 pcmC0D5p 的 WRITEI_FRAMES 为 0 次。48 kHz 双声道 S16LE 静音播放 6 秒，67 次回调，写入 298686 帧，位置从 48672 到 289632，欠载为 0。含停止后 1 秒共记录 730 次请求，367 次返回 0，363 次 EAGAIN，其中 362 次随后在同一线程观察到成功写入，末尾 1 次未观察到后续结果。成功写入跨度 7.263 秒，最大间隔 22.503 ms。前两次按线程检查也各有 1 次尾部未决。不能由此证明声学输出或末尾请求恢复。

脚本将成功写入跨度不足 5 秒、间隔超过 100 ms、连续 EAGAIN、末尾未决超过 1 次、其他错误以及空闲期有写入等情况标为非零退出。上述阈值用于筛查停顿。仅统计调用结果，无法逐帧关联应用与混音器。

## 调试安装阻塞定位

构建机 base/security/code_signature/services/key_enable/utils 下 include/cert_path.h 和 src/cert_path.cpp 指向 /dev/code_sign。真机该节点缺失，/proc/misc 未注册对应设备，与 installd 的 errno 2 一致。GKI 配置含 FS_VERITY，未见 SECURITY_CODE_SIGN。下一步核对 kernel/linux/common_modules/code_sign 依赖的 HCK、XPM 和 fs-verity 接口，集成后复测调试签名安装和断点。保留现有签名检查。

## P2 原生渲染与 ArkWeb

同一启动 ID。主机在仓库根目录执行以下命令。工具从 SDK 23 交叉编译，检查目标机型，独立临时目录内校验文件摘要并执行。测试直接链接 OpenHarmony 的 EGL、GLESv3、Vulkan 接口。

```bash
sh tools/graphics/build.sh
set -o pipefail
sh tools/graphics/run.sh "$SERIAL" 2>&1 | tee out/p1-live/gpu3.log
# 按 DevProbe 的离线 WebGL 步骤采集本次 6 条原始 hilog 到 web3.log
python3 tools/graphics/check.py out/p1-live/gpu3.log out/p1-live/web3.log
```

| 接口 | 实测结果 |
|---|---|
| EGL 1.5 / OpenGL ES 3.2 | Mali-G710。Pbuffer 全屏三角形，32 帧 256×256 RGBA8，2097152 个像素逐通道一致 |
| OpenGL ES 渲染缓冲 | RGB565、RGB10_A2、RGBA16F 各 4 次 64×64 清屏回读。位宽匹配，定点格式经 RGBA8 回读，半浮点保留负值及大于 1 的值。未测 HDR 上屏 |
| Vulkan | 枚举 Mali-G710 报告 1.4。使用基础计算接口和仓库 mali_comp.h，8 帧 1080×2400，20736000 个结果逐个匹配。未测图形管线、交换链呈现或完整 1.4 特性 |
| ArkWeb | SDK 测试分发包，同一进程 3 轮 WebGL 1 和 2 各 8 帧 64×64，全部通过，均返回 Mali-G710 |

web1.log 记录首次绘制。web2.log 中 SLEEP 到 AWAKE 后窗口焦点为 3，DevProbe 窗口为 15，未自动恢复焦点。用 aa start 切回同一进程，web3.log 记录两轮关闭重开和本次全部 6 条结果。独立浏览器仍待测。测试结束已卸载 DevProbe 并确认包列表中无残留，未改变系统镜像。后续需分别测持续运行、GPU reset、窗口呈现及重启回归。

## P1 更新镜像后的 Wi-Fi 重连

2026-12-24，Pixel 7，7.0.0.39，6.1.162，已刷入 [RS 增量包](rs-agent-1224.md#已刷写并通过软件重启回归)并再次启动。USB HDC，息屏，使用 [Wi-Fi 探针](../../tools/wifi/README.md#自动重连和亮屏自愈)，原始日志位于 out/p1-live。每轮系统接口关闭 Wi-Fi，确认关闭后等待三秒再开启。下表均为从启用请求起的秒数。

| wifi-reconnect 日志编号 | 接口 up | 网关应答 | TCP 成功 | 接入点 |
|---|---:|---:|---:|---|
| 1 | 0.10 | 7.13 | 7.24 | 仅核对同网关 |
| 2 | 0.16 | 7.05 | 7.19 | 同一 AP |
| 3 | 0.14 | 超出原窗口 | 未取得精确时间 | 退出时 dormant，后续自行恢复 |
| 4 | 0.17 | 5.42 | 5.53 | 同一 AP |
| 5 | 0.13 | 7.04 | 7.14 | 同一 AP |
| 6 | 0.14 | 7.08 | 7.17 | 同一 AP |
| 7 | 0.17 | 5.42 | 5.50 | 同一 AP |

第 3 轮探针 RC 4，保留失败。wifi-radio-stages.log 和 wifi-stages.log 中启用时间为 uptime 415.09，驱动在 418.82 和 424.28 两次关闭、设置 MAC 并重开，425.41 完成站点授权，425.78 收到 DHCP ACK，约 429 完成慢速 ARP 探测。434.22 复查时已恢复，TCP 成功。其余前六轮中正常轮次只观察到一次此类驱动重开。尚不能确定第二次发生的原因。未改动随机地址、P2P 或 DHCP 冲突检测。探针已将网关等待改为约 45 秒，仍标记慢恢复。carrier_changes 始终为 0，不能据此认定链路没有中断。

第 6 轮后 wifi-after-reconnect.jsonl 覆盖 198.62 秒，100 次网关应答、系统解析均成功，解析 P95 为 116.155 ms。另在 wifi-arp-screen.log 中，亮屏采样跨度 179.99 秒，12 次状态均为 AWAKE。SelfCureStateMachine 在 23:10:50.828、23:11:50.843、23:12:50.860 报告三次 Periodic Arp Detection success。36 次网关和 TCP 检查均通过，TCP 握手耗时中位数 19.915 ms，P95 23.651 ms，最大 26.444 ms。该轮采用设备脚本直接采集，后续增加了起止时间和返回码供自动校验。已恢复超时设置、息屏及联网状态。未验证 AP 主动断开、跨 AP 漫游、热点客户端或视频连续性。

## USB 满电读数

p0-comparison-01 加 RenderService 更新，OHOS 7.0.0.39，6.1.162，
boot ID ab5cf810-61a3-435d-b0bc-f279e8373de9。使用 USB 供电并连接 HDC，
运行以下只读采集，不使用 BatteryService 模拟状态。

```sh
python3 tools/power/check_usb.py --target "$SERIAL" --samples 6 --interval 6 >out/p1-live/usb-service-01.jsonl
```

30.91 秒共 6 组。USB online=1，BatteryService pluggedType=2、
chargingStatus=3，对应内核 Full，容量均 100%。电压 4,379,218 至
4,380,312 µV，温度 25.7 至 25.8 °C，电荷计数始终 4,156,000 µAh。
状态、供电来源、电池存在标记及容量、温度、电压均未出现超出脚本容差的差异。
采集只比较 USB 单一供电与断开场景。电量未增加，不能据此判定实际充电通过。
后续在非满电时验证接入、持续充电、电荷增量和拔出后状态，拔出期间需要
设备本地采样或通过其他 HDC 连接采样。

### r2 USB 补充充电和充满切换

2026-12-24，r2 第二轮启动 efaf3ff8-bfd4-4d10-95b1-4436564e70af。
同一采集脚本改用 `--samples 24 --interval 5`，原始记录在
`out/p1-live/usb-service-02.jsonl`，历时 119.39 秒。
全程容量显示 100%，USB 在线，BatteryService 的 pluggedType 为 2。

| 样本 | 驱动和系统状态 | 电流范围 | 电荷计数 |
|---|---|---|---|
| 1 至 12 | Charging，状态 1 | 221.25 至 253.75 mA | 4182 → 4184 mAh |
| 13 至 24 | Full，状态 3 | -13.75 至 3.44 mA | 4184 → 4186 mAh |

24 组状态和读数均在采集容差内。已观察到补充充电时电荷增加及转满电。
未覆盖低电量充电、插拔、无线充电和快充协商。

## 2026-12-26 唤醒失败与现场恢复

启动 37de4ab3，OpenHarmony 7.0.0.39，6.1.162。11:26 熄屏后，11:29 三次唤醒均失败。电源服务仍为 SLEEP，面板 bl_power=4，CRTC active=0 且 self_refresh_active=0。DMS 却对 ON 返回 state is already set，上层记录 SetDisplayState(ON) error。actual_brightness 为 2521，单看这个读数不能判断屏幕亮灭。

在面板已关闭时经 libdm.z.so 的 DisplayManagerAdapter 同步 OFF 后执行 power-shell wakeup，DMS 收到 OFF、ON 并调用 SetScreenPowerForAll，状态恢复 AWAKE、bl_power=0、active=1，静止后转为 self_refresh_active=1。前台 EntryView，composer_host 917、render_service 961、启动 ID 未变。证据见 out/trio2/wake19 下 retry.log、resync.log、after.log、query.log。终端首次组合命令在后续管道引号处出错，恢复结果以 DMS 日志和独立状态查询为准。

`bash tools/power/resync.sh "$serial" query` 默认只读；常规唤醒失败时用同一脚本的 wake 模式，仅在 SLEEP、面板已关且 DMS 为 ON 时同步 OFF，随后正常唤醒。工具固定验证机型与 libdm 哈希。已验证恢复动作和只读查询，尚未人为复现状态错位或验证自动恢复。初始失配原因待查。
