# Pixel 7 开发机验证矩阵

以 [p0-comparison-01](p0-source.md#真机刷写验证) 为起点。保留数据和现有 HDC 配置。优先修复开发阻塞和交互问题。安全加固、Android 功耗对比、全量复现和发布留待后续。SA30 实时翻译不纳入移植范围、验收和剩余工作统计。[历史测试记录](validation/sa30-preroll.md)仅供查阅。

2026-12-24，已重新连接并完成[首轮真机实测](validation/development-1224.md)。下表依据现有记录，不把先前版本上的测试结果沿用到新镜像。通过需有实际操作、构建号、复测步骤和结果。受阻项记录所需条件，修复后重启复测。

| 项目 | 状态 | 下一次验收 |
|---|---|---|
| A 槽启动确认 | [r2 已确认，重启后计数保持](validation/boot-r2.md) | 后续镜像独立验收，B 槽仍不可启动 |
| HAP 构建 | 离线通过 | SDK 23 debug HAP、ArkTS 字节码、源码映射、模拟设备签名及验签通过 |
| HDC 应用开发 | [r2 真机通过，含重启和卸载重装](validation/debug-r2.md)，[bus01 断点、重装、主线程 ArkTS CPU 采样 3/3 通过](validation/ark-cpu.md) | [hdr01 暂停协议采样 3/3、hidebug 1/1、普通断点 2/2，含重装](validation/ark-cpu.md#hdr01-调试回归)。[原库主动暂停采样 3/3，无需源码断点](validation/ark-cpu.md#hdr01-无源码断点采样)，原库直接运行中采样曾崩溃两次，[候选独立 VM 运行中采样 6/6](validation/ark-cpu.md#hdr01-独立-vm-运行中采样)，普通 HAP、DevEco 与重启仍待验 |
| Wi-Fi 和热点 | [bus01 前台 HAP 三轮开关后 HTTPS 首次请求均返回 200，最慢 7.52 秒](validation/wifi-app.md)，[bus01 Vulkan 绘制中网关应答 120/120](validation/vulkan-soak.md)，[连续三次 ARP 检查通过，开关重连有一次慢恢复](validation/development-1224.md#p1-更新镜像后的-wi-fi-重连)，[snap02 五轮唤醒及六轮开关重连通过，两轮 DHCP 应答较慢](validation/wifi-snap02.md)，[fence01 重连 6/6，首次扫描完成至驱动停止 64–112 ms，亮屏也有慢 DHCP](validation/wifi-snap02.md#fence01-扫描与-dhcp-分段) | [hdr01 四秒回退候选六次均未在认证前重复全扫，四次确认同 AP，真实换信道待测](validation/wifi-snap02.md#hdr01-四秒回退对照)，[诊断首扫 1 → 38 信道自动回退，TCP 5.69 秒，AP 未确认](validation/wifi-snap02.md#hdr01-非历史信道首扫)，[Wi-Fi 关闭期间拒绝回环连接，恢复后续播 2/2](validation/ohbili-stream.md#bus01-断流期间拒绝新连接)，仍需验证真实 AP 掉线后跨网视频恢复和热点客户端 |
| 扬声器、麦克风、蓝牙和 BLE | [hdr01 普通 HAP 流音量和暂停恢复 8/8](validation/audio-input.md#hdr01-普通-hap-流音量与暂停)，[0080 暂停停止通过，直接停止 4/4 在排空后段及停止时各空读一次，HAP 换库待验](validation/audio-input.md#hdr01-直接停止的两次欠载)，[hdr01 双侧功放与扬声器静音启停 4/4，零欠载，实际发声待验](validation/audio-input.md#hdr01-双侧扬声器静音路由)，[bus01 静音 OHAudio 与 Vulkan 时钟对照 15 轮无欠载](validation/av-clock.md)，[input01 已枚举 MIC，静音播放回归通过](validation/audio-input.md)，[bus01 测试 HAP 两次未授权启动、四个检查点麦克风路由关闭](validation/audio-input.md#bus01-麦克风未授权基线)，[麦克风路由回滚候选通过模拟故障注入与真机隔离加载](validation/audio-input.md#bus01-采集路由故障恢复候选)，实际收音和可闻输出待测，[蓝牙 HAP 权限检查通过，扫描待授权](validation/ble-launch.md) | 录音回放，切换耳机和扬声器，验证音量、重连及 BLE 扫描和连接 |
| 触控、按键、振动、传感器 | [hdr01 桌面 18 次滑动，实测仍约 60 Hz](validation/hdr-linear01.md#桌面与重启)，原四类传感器取得样本，[普通 HAP 光感 345 个样本和距离初值通过](validation/optical01.md#显示内容对照度的影响)，[多指注入 18/18，自动模式恢复竖屏](validation/touch-rotation01.md)，[四向旋转及横屏点击通过](validation/rotation01.md)，[HAP 定时振动、主动停止、重启及唤醒复测通过](validation/haptic-input01.md#haptic01-真机修复) | 实体触摸和机身转动、亮度响应，按键事件、[三种预设真实 VDI 工厂查询通过，待 HAP 联调](validation/haptic-input01.md#bus01-真实-vdi-工厂与预设查询)及传感器读数变化 |
| 亮度、充电与唤醒 | [0081 真机复现状态失配后正常唤醒，常规熄屏和唤醒 5/5 通过](validation/display-wake.md)，[自动调节和两轮唤醒重订阅通过，设置入口缺失](validation/optical01.md#自动亮度与唤醒)，[bus01 黑白页面切换四轮均触发亮度波动，稳定性未通过](validation/optical01.md#bus01-自动亮度与页面切换)，[173 个 HAP 事件与 USF 9 匹配，USF 48 也受屏幕干扰](validation/optical01.md#bus01-同步比对-usf-9-和-48)，[同面积黑块移至顶部中央使光感从约 91 降到 1.38 lux](validation/optical01.md#bus01-屏幕局部内容与光感)，[DevProbe 局部补偿两轮误差约 45→3.1 lux，半数图案出现负值，尚未用于系统](validation/optical01.md#bus01-局部光感补偿实验)，[三档纯色补偿 47/48 组误差下降，4 组负值，未接入系统](validation/optical01.md#bus01-不同背光下的彩色页面)，[实际合成画面局部估计优于全屏均值，179 档仍有 5 组负值](validation/optical01.md#bus01-合成画面的独立估计)，手动亮度及 5 轮息屏唤醒通过，[锁屏暂停、新建 HDC shell、网关应答及 AVC 拉回前台续播 5/5](validation/video-mfc.md#锁屏暂停与前台续播)，[USB 满电读数一致](validation/development-1224.md#usb-满电读数)，[补充充电到满电已测](validation/development-1224.md#r2-usb-补充充电和充满切换)，深睡及插拔待测 | 记录插拔前后充电状态、电量和温度，循环息屏唤醒，复查 HDC、音频与网络 |
| OTG、相机、GNSS | [lwis01 三个传感器及 CSI 绑定通过，普通 HAP 枚举为零，缺相机 HDI](validation/lwis.md)，[fence01 原生枚举退出崩溃已修复](validation/fence.md)，[三个相机传感器总线读数六轮一致](validation/lwis.md#fence01-传感器总线回归)，[bus01 GNSS 驱动重启后绑定，定位和 OTG 待测](validation/peripheral-status.md)，[相机映射 24/24，仍无图像](validation/camera-hdi.md)，[GNSS 固件握手通过，gpsd 依赖 radioExternal](validation/gnss.md) | 外设读写、前后摄像头拍照和录像回放、室外定位及连续轨迹 |
| 蜂窝、通话短信、NFC、指纹 | [bus01 NFC 和指纹驱动两次启动绑定](validation/peripheral-status.md)，[NFC 初始化 6 次通过、配置保留失败](validation/peripheral-status.md#st21nfc-控制器初始化)，[轮询周期恢复 3/3](validation/peripheral-status.md#nfc-复位后参数恢复)，应用仍缺 NFC 能力和[指纹支持，Goodix 和触摸驱动已随镜像启动](validation/fingerprint.md)，基带未绑定 | 准备测试 SIM、获准的测试号码及标签，验证数据与通信、读卡、用户本人录入和解锁 |
| Mali、EGL、OpenGL ES、Vulkan、WebGL | [10 位 SDR 两处 Skia 复制命中 1567/2959，直接导入真机离屏 64/64，待系统上屏联调](validation/hdr-queue.md#sdr-渲染线程用户态采样)，[独立 Vulkan 十位导入透明度及颜色 8/8，RGBA8 回归通过](validation/hdr-queue.md#十位线性纹理直接导入)，[10 位 SDR 65 次等待释放期间渲染线程运行占 77.63%，就绪排队占 1.86%](validation/hdr-queue.md#sdr-释放线程调度)，[10 位 SDR 59 次慢取图均等待旧缓冲区释放，显示驱动等待 Mali 栅栏最长 8 µs（长间隔内）](validation/hdr-queue.md#sdr-显示提交与旧缓冲区复核)，[10 位 SDR 显示完成长间隔 85/475，RGBA8 为 2/476，提前取图未稳定改善](validation/vulkan-present.md#hdr01-十位-sdr-取图与显示完成)，[hdr01 上滑恢复交换链 8/8，10 位 SDR 提交间隔超过 25 ms 占 21.71%，RGBA8 为 0/714](validation/vulkan-present.md#hdr01-锁屏上滑恢复)，[hdr01 四图像 HLG 调整合成线程 CPU 范围，显示长间隔率 12.4% → 7.1%](validation/hdr-affinity.md)，[桌面长间隔 2.93% → 0.82%，静音 AVC 显示 P95 仍约 49.8 ms](validation/hdr-affinity.md#桌面和视频对照)，[hdr01 收发端优先级联测及 24 次桌面滑动](validation/hdr-submit.md#发送与接收端联合跟踪)，[hdr01 合成调度对照，显示长间隔率下降但常规应用收益不稳定](validation/hdr-submit.md)，[四图像显示栅栏长间隔 151/940](validation/hdr-queue.md#显示栅栏复测)，[hdr01 HLG 三至五图像队列对照，254/261 次慢取图与同序号释放重合](validation/hdr-queue.md)，[hdr01 HLG 32 次采集，唤醒后硬件 P95 仍约 33 ms](validation/hdr-pacing.md)，[hdr01 普通 HAP 的 PQ、HLG 及唤醒后元数据读回通过，送显仍为 8 位](validation/hdr-linear01.md)，[linear01 四种交换链格式正常启动、前后台与唤醒 12/12，重启后原生分配与实际画面编号复测通过](validation/vulkan-present.md#linear01-真机交换链与灰阶)，[10 位 SDR 更新长间隔比例 4.73%，待优化](validation/vulkan-present.md#重启后的扫描输出)，[bus01 持续绘制 18000 帧，780 次色区与编号抽查通过](validation/vulkan-soak.md)，[GLES 离屏绘制、Vulkan 计算、ArkWeb 回读通过](validation/development-1224.md#p2-原生渲染与-arkweb) | [ArkWeb 四向旋转和切换后回读通过](validation/rotation01.md)，[optical02 离屏与计算回归通过](validation/optical01.md#p2-回归)，[bus01 Vulkan 三图像和四图像各三轮扫描输出对照，三图像显式恢复通过](validation/vulkan-present.md#bus01-扫描输出与交换链深度)，[Vulkan 图形管线和交换链三轮通过](validation/vulkan-present.md)，[DevProbe 绘制中切后台及息屏后显式拉起各 3/3](validation/vulkan-present.md#fence01-绘制中切换和息屏)，[hdr01 浏览器上滑返回原网页 3/3，恢复段 360 帧回读通过](validation/browser-webgl.md#hdr01-上滑返回原网页)，待验 HDR 上屏和长时间 GPU 稳定性 |
| 桌面、切换与截图 | [input01 热切换 8/8 获焦，两种任务截图更新通过，90 档 TE 仅 60.25 Hz，snap02 切换面板工作频率后仍约 60 Hz](validation/input01-graphics.md)，[snap02 横屏全屏截图尺寸与边界通过](validation/snapshot.md)，[测试 HAP 五轮冷启动与热切换通过](validation/ble-launch.md)，[bus01 DevProbe 延迟加载 WebView，首页首帧回调中位数提前 93 ms](validation/devprobe-lazy.md) | [bus01 桌面滑动 18 次，硬件 P95 为 16.73–16.83 ms，90 档仍仅约 60 Hz](validation/launcher-bus01.md)。[追加 36 次滑动，17 个硬件完成长间隔中 14 个在 TE 后才准备缓冲区](validation/launcher-bus01.md#显示提交与硬件时序复测)。[另 36 次跟踪对齐 1495 次提交，12 个长间隔出现 Binder 晚返回，5 个出现休眠跨 TE](validation/launcher-bus01.md#合成器线程与同步栅栏)。[1485 次 Binder 配对，限制合成器 CPU 后最长唤醒等待达 27 ms，已恢复](validation/launcher-bus01.md#binder-请求与线程调度)。[发送线程 2243 次提交配对，调高优先级未稳定改善，已恢复](validation/launcher-bus01.md#renderservice-发送线程及优先级对照)。[8 次切档命令与 DSIM 队列匹配，4 次 90 档 GPIO 仍为 60.19–60.30 Hz](validation/input01-graphics.md#bus01-切档命令与-te-中断)。[hdr01 原厂 26 条初始化及 23 条 HS90 命令均匹配，三轮仍为 60.21–60.22 Hz](validation/input01-graphics.md#hdr01-原厂模块与完整-hs90-对照)，待查面板应答、任务唤醒及截图延迟 |
| OHBili 与视频 | [hdr01 两段各 315 秒 AVC 播放均完成，第二组第三轮唤醒获焦后仍暂停，续播未通过](validation/video-mfc.md#hdr01-五轮唤醒后持续播放)，[加日志复测 20/20，原故障未复现](validation/video-mfc.md#hdr01-唤醒生命周期追踪)，[上滑返回视频 5/5，无需再次启动 Ability](validation/video-mfc.md#hdr01-上滑返回视频页)，[hdr01 四轮静音 AVC 调度对照，显示 P95 约 49.8 ms](validation/hdr-submit.md#1080p30-静音-avc)，[hdr01 重启后 AVC 硬解、前台续播、释放通过](validation/hdr-linear01.md#普通重启复测)，[linear01 重启后 AVC 硬解与前台续播通过](validation/vulkan-present.md#视频回归)，[回退后音频校准实验，首帧耗时待优化](validation/ohbili-aac.md#回退后的音频校准)，[二次渲染版 AAC 转换修复，独立测试包 PCM 写请求与硬解通过](validation/ohbili-aac.md)，[40 ms 回调候选使渲染器与画面绝对偏差 P95 从 57.8 降到 24.9 ms，长间隔占比略升](validation/ohbili-aac.md#ohaudio-位置与画面编号对照)，[原生栅栏 1440 次导出成功，长间隔未改善，保留 glFinish](validation/ohbili-gpu.md)，[逐帧对照 60/90 档均约 60 Hz，延后交换实验的读回长间隔占比从 8.36% 降至 4.62%](validation/ohbili-frame-path.md)，[另四轮硬件完成间隔 P95 为 49.83 与 49.81 ms，读回超限不能直接认定为硬件长帧](validation/ohbili-frame-path.md#对齐-decon-硬件帧完成事件)，[DevProbe 1080p30 H.264 MFC 硬解与前后台通过](validation/video-mfc.md)，[OHBili 二次渲染版横屏裁切修复已离线验证](validation/ohbili-fit.md)，[hevc01 增量镜像离线校验通过，未刷机](validation/video-mfc.md#hevc01-离线增量镜像)，[临时库 ArkUI HEVC 上屏、循环、前后台及 AVC 回归通过，唤醒需拉回前台，已恢复原库](validation/video-mfc.md#arkui-video-真机-hevc-对照与恢复)，[原生 MP4 解封装与 MFC 跳转通过，HEVC 4 轮、AVC 1 轮](validation/video-mfc.md#原生-mp4-解封装与硬解)，[OHBili 二次渲染版回环 HTTP 续传 6/6，持续离线报错后停止计时，Wi-Fi 开关控制回环供流时进度防回退 2/2](validation/ohbili-stream.md)，真实 AP 断流和 OHBili 主版端到端待验 | 固定片源及网络，确认硬解路径、音画偏差、HDR、不同缓冲格式，持续播放并切换前后台 |

## 性能对照记录

每轮记录设备启动 ID、镜像和应用版本、刷新率、场景、采样区间和日志相对路径。冷启动与热启动分开。对相同场景的相邻实际呈现时间求差，报告 P95 毫秒值和超过 1.5 个刷新周期的比例，同时记录样本数。对比修复前后相同条件下的启动时间、首帧、音画偏差、RSS、崩溃次数和 GPU reset。仅有 RenderFrame 绘制跨度时单列，不能换算呈现帧率。

## 2026-12-24 传感器离线检查

[USF 桥接候选修复](../scripts/panther-usf/README.md#反复订阅与停采恢复)已通过停采失败与重试的主机测试。原版 ARM64 文件与真机基线 SHA-256 一致，当时仅交叉编译，后随 [optical02](validation/optical01.md) 部署。尚无证据表明真机实际发生过这类停采错误。四类传感器已取得样本，未验证运动方向。

[Wi-Fi 观测工具](../tools/wifi/README.md)可分别采集网关响应和系统名称解析状态。ARM64 交叉编译和主机回归通过，实机策略路由查询和 180 轮探测通过，开关重连及自愈周期结果见上表。

[刷新率与动画回调复测](validation/rs-agent-1224.md)显示两档实际均约 60 Hz。服务端改用连接 PID 后已完成[增量刷写和软件重启回归](validation/rs-agent-1224.md#已刷写并通过软件重启回归)。10 秒动画刷后回调耗时 10.010 和 10.050 秒，再次软件重启后 10.030 秒。实际 90 Hz 仍待修复。

## 调试 HAP 证书路径编译检查

真机 p0-comparison-01 加 RenderService 更新，OHOS 7.0.0.39，内核
`6.1.162-android14-11-panther-ohos61`。HDC 复查开发者模式为 true，
`/dev/code_sign` 缺失，`/proc/cmdline` 未找到 buildvariant 或 developer_mode。
调试签名安装仍受阻。保留原机配置和数据。

在服务器仓库根目录执行以下检查。输入为已有 GKI 构建目录和对应的 OHOS 源码，
要求同级 pantah-stock 工具链、OHOS SDK 26.0.0、Python 3 和可写临时空间。

```sh
python3 kernel/check_codesign.py .build/gki.oaYXM64b .build/p0-1223/clean/.build/openharmony
```

服务器日志位于 `.build/p1-codesign.vHky7iSx/check.log`，初次失败记录在
同目录 `build.log`。在临时 GKI 副本中执行，未改默认内核构建或手机。

| 检查 | 实际结果 |
|---|---|
| 证书接口 | OHOS ARM64 C++ 与 GKI 添加、删除命令均为 64 字节，编号 0x40406b01 和 0x40406b02。前 32 字节布局一致。用户态从偏移 32 开始携带 app_id 和长度，驱动仍为预留字段 |
| 文件接口 | OHOS 6.6 预置头、SDK 和 GKI 均为 128 字节，命令 0x408066c8。tree_offset 从 96 开始。预置头将 80 至 95 字节保留，SDK 与内核在其中定义页类型信息 |
| 编译 | 六个组件通过，包括证书设备、ioctl、证书链、描述符、ELF 读取和开发者状态读取。同步编译 F2FS、fs-verity、PKCS#7 及 SELinux |
| 局部链接 | ld.lld -r 合并 16 个 ARM64 对象。llvm-nm 核对 F2FS 的两种入口、ELF 对 kernel_read 及描述符启用函数的引用、开发者状态读取、原始签名校验与四个 OHOS 处理函数。此步骤未链接 vmlinux 或运行驱动 |

`services/key_enable/src/profile_utils.rs` 的普通 debug 分支传入 Developer
类型 0x103，链长上限 3。若 profile 缺少 app-identifier，传入空字符串。
`code_sign_utils.cpp` 依据 cs_version 选择标准或扩展 ioctl。
这些是源码路径，实际设备请求内容未抓取。补齐 ELF 的短读错误返回，
修正扩展描述符返回 1 时被误拒绝的问题，保留 GKI 的哈希请求与签名校验。

### 2026-12-24 内核链接及启动配置

在构建机运行上面的命令并追加 `--link-dir NEW_PRIVATE_DIRECTORY`，目录必须不存在。
输出包含构建生成的私有模块签名密钥，保留在服务器私有目录，不提交。
日志在 `.build/p1-codesign.vHky7iSx/{link01,link02}.log`。

- link01 完成链接，但 public_key_verify_signature 与 look_up_OID 的符号 CRC 变化。
  将 OHOS ownerid OID 识别移入 PKCS#7 私有解析上下文，保持 GKI 公共枚举不变。
- link02 编译 Image.lz4 与 modules 成功，kernel.release、.config 和
  8,737 行 Module.symvers 与 6.1.162 基线逐字节相同。符号表 SHA-256 为
  `ed35cfb11930c8bf01b0fd050050545ec9c92dbc6c8e127ec6a91b858a4f5312`。
  System.map 包含 code_sign_init、code_sign_ioctl、get_developer_mode_state、
  fsverity_ioctl_enable_code_sign 和 elf_file_enable_fs_verity。未刷写。
- 完整镜像构建可选 `./build.sh --all --sync-developer-mode`。读取最终 vendor.img
  的 /etc/init.panther.cfg 中唯一的 boot 设置，按 true 或 false 生成
  buildvariant=user 和 developer_mode=1 或 0。默认不修改启动参数。
  原始真机 /proc/cmdline 没有以上参数，用户态设置为 true。
- 本机 `out/p1-live/boot-readback/` 的 A 槽原始 boot 和 vbmeta 回读 SHA-256
  与手机一致。用 `out/p1-rs/r1/candidate/vendor.img` 配置和回读副本调用
  bind_developer_mode，AVB 描述符复检通过，内核负载、init_boot 描述符不变。
  生成的 boot SHA-256 为 `46125834bfcf19d6191c804e836369b41db2bca6a291f4085a08d325575a6d61`。
  这次离线测试使用在机内核，未与 link02 合包。未重新构建整套镜像。

仍需解决以下问题才能进入真机调试验证。

- 探测分支保留整文件长度检查，文件内携带 Merkle 树的部分签名仍受阻。
  在支持部分文件前需要同步验证映射范围和尾部数据处理。
- 已编入 DSMM 参数读取逻辑，未启用完整 XPM。当前命令行缺少 buildvariant，
  该读取逻辑会报告关闭。后续需验证实机启动参数生效、应用 ID 及证书激活需求。
- 核对 SELinux 和节点权限，完成配套 rfkill 签名、候选镜像组装与驱动加载检查。
  确认回退路径后用设备签名 DevProbe 验证安装、启动、命中断点、继续运行、
  卸载和重启复测。

### 2026-12-24 调试内核候选包 r2

使用 `8c22f07` 所记录的在机状态，未写入手机分区。r1 缺少设备规则，弃用。
本机 `out/p1-kernel/r2/` 内的 candidate 和 rollback 均已通过离线检查。
准备过程只针对这一版分区哈希、文件布局和启动描述符。

1. 在构建机对已完成链接的私有目录执行
   `bash kernel/export_link_check.sh .build/p1-codesign.vHky7iSx/link02`。
   只取 artifacts 中的 Image.lz4、Module.symvers、kernel.release、panther.config、
   rfkill.ko、signing_key.x509 和 SHA256SUMS 到本机 out/p1-kernel/link02。
2. 通过 HDC 回读 boot_a、vbmeta_a、init_boot_a 到 out/p1-live/boot-readback，
   去掉文件名中的槽位后缀并加 .img。原件哈希已与真机比对。当前 dm-0 和
   dm-1 的哈希与上次 RenderService 候选包 system、vendor 相同。
3. 将 e2fsprogs 加入 PATH，指定不存在的新输出目录。本次命令如下。

```sh
python3 scripts/kernel_incremental.py out/p1-live/boot-readback \
  out/p1-rs/r1/candidate out/p1-rs/stock/lp.bin out/p1-kernel/link02 out/p1-kernel/r2
```

新内核配套 rfkill 的 CMS 签名通过内嵌证书校验。保留原有稀疏文件的空洞、
inode 和标签。system 追加 `/dev/code_sign 0660 0 3060`，对应 root 和
installs 组。实机策略包含 code_sign 的增删权限，尚未验证新节点的实际权限。
两份 ext4 经只读检查。81 个早期模块和 49 个 vendor 模块共 8,981 项导入
通过静态检查。打包后展开稀疏块重新比对全部四个逻辑分区，init_boot 未更换。

- 本机 `out/p1-kernel/r2/verified.json` 与两份 SHA256SUMS 记录模块和分区。
  candidate 的 super SHA-256 为 `2070a4baf9e07e7633eed2490b3fad0e2426461ff69fbfe6266dff060437e5bb`。
  rollback 使用已刷写的 super 和真机回读的 boot、vbmeta。两个目录均已逐项复算。
- 构建机对两组镜像执行 `avbtool verify_image --image vbmeta.img` 和
  `avbtool verify_image --image boot.img`，结果见本机 `out/p1-kernel/r2/avb-check.log`。
  两组启动镜像的 SHA-256 与各自描述符一致，沿用原 NONE 算法。
- `sh tools/verity/run.sh "$SERIAL"` 用 SDK 23 编译只读探针。真机 /data
  确认启用 F2FS verity 特性，原内核 require_signatures=1。
  `out/p1-live/verity-before.log` 记录 /data/app/el1/bundle/public 下 3 个 HAP、
  38 个其他代码文件的 FS_IOC_MEASURE_VERITY 均返回 ENODATA，没有遍历或
  查询失败。此结论只适用于该目录和已扫描扩展名，不能推断新安装包的签名格式。

打包时的候选内核仍要求签名数据覆盖完整文件。部分文件签名、启动后节点创建、
实际模块加载、HDC 重连和 DevProbe 断点均未验收。保留回退组与原始读回，
离线记录只反映打包时的状态。后续已完成 [r2 真机验证](validation/debug-r2.md)。
