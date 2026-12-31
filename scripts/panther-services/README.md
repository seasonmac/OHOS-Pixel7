# Panther 系统服务适配

适用基线为 OpenHarmony 7.0.0.39 的独立 fresh14 编译输出、W85 Wi-Fi 控制器和 R152 设备配置。补丁 0015–0018 已在 patches/series 注册。对现有编译输出做定向构建时，在服务器 out/panther 目录执行以下命令。PORT 指向当前移植仓库。脚本读取已有对象和 codex-w85 的链接规则，仅向新建目录和对应的 lib.unstripped 子目录输出。

```sh
work=$(mktemp -d "$PWD/fix1706.XXXXXXXX")
cp -R "$PORT/patches" "$work/"
python3 "$PORT/scripts/panther-services/build.py" "$work"
sha256sum "$work"/bin/*.so
```

- 取实机 /vendor/etc/init/panther.cfg 及 pantah-stock-03/kernel/stock/dist 的 rtc-s2mpg12.ko 到同一工作目录。用 rtc.py 生成 panther.new。RTC 须早于 time_service 初始化。内核需先具备 s2mpg12-mfd，换版本后重新验证模块 ABI。设备上的 persist.time.ntpserver 使用 2.cn.pool.ntp.org,1.cn.pool.ntp.org,3.cn.pool.ntp.org，原值为 1.cn.pool.ntp.org。
- 设备 storage_daemon.cfg 有既有 critical 配置，仅合并 0016 的目录创建变更。缺少 /proc/self/reclaim 时不上报回收成功，也不调度无效请求。
- 保留 BMS 未安装扩展时的原有返回值和默认行为。已安装的扩展继续解析，格式或权限出错时继续报告。
- Panther 未提供 generic.cloudstorage。保留本地媒体处理，云下载计时器受 const.media.cloud_download 控制。提供相应云服务后可在产品中启用。要检查媒体库进程 maps 中实际加载的文件。预装应用还会从安装目录加载自己的副本，重新安装原 HAP 会覆盖该副本。制作镜像时应使用包含新库的媒体应用包。
- 没有 Wi-Fi Enhance 插件时继续使用标准连接和 HiSysEvent 路径。W85 的 wifi_toggler_manager.o 须随链接输入保留。换基线后重新检查插件位置和功能开关。

## 验证

先比对现有系统库与编译基线的 SHA-256，再核对替换库的 ELF 架构、依赖和导出符号。保留原件及权限、标签。实机上从开机开始记录 dmesg、hilog -x 和进程映射。RTC 注册应早于时间服务，确认 hctosys 为 1、系统时间与 RTC 相符，并观察 SetRtcTime 写回。不要仅凭时间戳判断启动顺序，网络校时时系统时间可能发生跳变。

确认 Wi-Fi 自动连接并获得 IPv4，检查是否还有 Enhance handle is null。确认存储统计文件能打开，Metadata 返回非零总量。媒体进程应在原定下载任务启动后持续观察至少两个一分钟周期，关注 generic.cloudstorage、cloudHelper is null、DownloadCloudFiles 与 bms-extensions.json，区分媒体库空数据检查产生的其他日志。

## SoftBus、ueventd、Wi-Fi、USB 与电池

在相同的 fresh14 基线单独构建 0019–0023 时使用以下目录名。构建脚本会先应用 0018，保留之前的 Wi-Fi Enhance 适配和 W85 控制器。电池补丁包含原有 P0 284 的 maxfg 适配，应用于上游原文件。不要在同一源码上重复套用 battery284.patch。

```sh
work=$(mktemp -d "$PWD/fix1806.XXXXXXXX")
cp -R "$PORT/patches" "$work/"
python3 "$PORT/scripts/panther-services/build.py" "$work"
sha256sum "$work"/bin/*.so "$work"/bin/ueventd
```

- 0019 处理 DeviceProfile 返回的空 ACL，保留注册监听和其他错误的重试。无分布式账号及信任关系时推迟心跳。设备安全等级仍由 const.security.device_security_level 提供，未配置时保留失败状态，不因该只读配置单独安排下一次轮询。
- 0020 按 GetParameter 返回的长度识别启动完成。用 dmesg 检查最后一个 uevent 后约 300 秒的按需退出，后续设备事件仍可由 init 拉起服务。
- 0021 在 panther 跳过不支持的私有 SETSUSPENDMODE 命令。QoE 套接字仅在 EPROTONOSUPPORT 时停止本进程内的重复探测，调用方仍收到失败。验证自动连接、IPv4 和亮灭屏。
- 0022 仅在 panther 的 hdc 配置下由板级 configfs 管理调试通路，跳过未配置的 USB HDI 初始化及端口查询。用内核日志中 Start dynamic proc:usb_service 和 insert SA:4201 的时间差检查注册耗时。没有新增 Host、Accessory 或 MTP 功能。
- 0023 从 main-charger 的 online 和 status 读取充电状态，离线为 NONE，在线按实际状态报告。无法取得有效状态时回退到 maxfg。电量、温度和电芯电流仍来自 maxfg。用 hidumper -s 3302 -a "-i" 对照 sysfs 和 SystemUI 的 getBatteryColor 日志。此版 UI 对 DISABLE、ENABLE 和 FULL 都显示绿色。判断电芯是否在充电需同时查看主充电器状态和电流。

部署时只取四个动态库和 ueventd，排除构建目录里的静态库。电池库位于 /vendor/lib64，其他三库位于 /system/lib64，ueventd 位于 /system/bin。保留原件权限、属组和标签。每次复编可能改变构建 ID 和压缩调试信息，传输及安装校验应使用本次产物的完整 SHA-256。

## 2026-12-15 USB 充电与启动服务复测

适用设备为 panther、OpenHarmony 7.0.0.39、内核 6.1.162 的本次移植。构建输入是 fresh14 现有产物和 W85。按目录逐项目应用补丁，0024–0034 已登记。0023 先于 0032。定向构建从未应用这些补丁的源码复制文件，在 out/panther 下执行。

```sh
work=$(mktemp -d "$PWD/fix1844.XXXXXXXX")
cp -R "$PORT/patches" "$work/"
python3 "$PORT/scripts/panther-services/build1844.py" "$work"
sha256sum "$work"/bin/*.so "$work"/bin/samgr
```

构建脚本从 DeviceProfile 的 Ninja 文件读取 DEVICE_PROFILE_SWITCH_DISABLE，同步到剪贴板服务。单独用 GN 全量重编时也需要向 pasteboard_switch.cpp 传递相同宏。构建目录中的 .a 只用于链接。媒体库同时检查 system 和已安装应用的 lib 目录。替换服务前比较 AArch64、SONAME、NEEDED、导出符号、权限和 SELinux 标签。

- 0024 和 profile1844.py 仅用于 Trusty 存在、TC 设备节点和 secure_storage 分区均不存在的设备。保留 cadaemon SA 和 teecd 条件启动声明。不会补齐可信界面、硬件密钥或分布式安全等级。
- 0025 只清理已经注册的死亡监听。插件卸载时若重新加载 SA，Binder 回调可能在 dlclose 之后返回。0033 避免在 DeviceProfile 不提供开关同步的构建上初始化该观察者。验证 300 秒后的插件卸载、selection_service PID 和 faultlogger。
- 0026–0028 保留扩展授权判断，排除空键的静默查询，区分缩略图待处理与统计失败。真机 API 10 CalendarData.hap 没有声明 CalendarAlerts 代理。不要直接替换为权限集合不同的 SceneBoard 包。
- 0029、0034 在不支持相应接口时使用非唤醒时钟并跳过两类可选内存回收。0030 修正扫描 IE 字符数与字节数混用。0031 的缓存只对当前 SurfaceBuffer 生效，跨进程共享仍依赖驱动。
- 0032 优先使用受管理的 battery 节点。验证 USB 时同时检查 main-charger/status、battery/current_now、battery/health、温度和 hidumper 3302。界面绿色不能代替电流测量。

用 `python3 profile1844.py BACKUP OUTPUT` 从原机备份树生成三个 cfg。需要从同一套原厂模块中取 at24、google-battery、google-cpm、google-charger，逐项核对运行内核及早期模块的导出符号 CRC。此机的 google-bms 已由早期启动加载。先在 init 阶段加载 at24，再在 boot 阶段按上述顺序加载另外三个。不要写电流、电压或温控节点。启动分区保持原样。

本轮 Mac 工作目录为 out/fix1844。old.sha 对应 backup 下的 15 个原件，new.sha 对应设备上的 19 项。回退时先校验设备及清单，再按 base.txt 和两个新增库的原始属性恢复原件。两个新增备份库为 /system/lib64 下的 libpasteboard_service.z.so 和 libdevicemanagerservice.z.so，均为 root:root、0644、system_lib_file。恢复原版 panther.cfg 后核对四个新增模块的散列再移除，并重启。不要在充电中强制卸载模块。

### 0035–0040 和 panther 开机配置

在 fresh14 已编译的 out/panther 目录运行。PORT 指向含本轮补丁的 OHOS-Pixel7 目录。脚本在隔离目录应用 0019 和 0035–0040，复用同一构建的对象和链接参数。源树须与补丁基线一致，勿在已应用补丁的树上重复执行。

```sh
work=$(mktemp -d "$PWD/fix1954.XXXXXXXX")
cp -R "$PORT/patches" "$work/"
python3 "$PORT/scripts/panther-services/build1954.py" "$work"
```

- 0035 改变 AudioRunningLock 的内部布局，须重编创建该类的所有源文件。用 python3 test_lock.py AUDIO_FRAMEWORK_SOURCE 0035_PATCH 在未打补丁的源码上做模拟电源服务测试。tone.c 使用 OHOS Native SDK 23 链接 -lohaudio -lm。route-test.sh 在设备 /data/local/tmp/fix1954-DtQL 运行 tone，低电平播放三秒并读 DAPM、PCM 和策略状态。该测试会发声，不会录音。
- 0036 在服务卸载时注销重复定时器。核对注册和注销的 ID，观察至开机 385 秒以上。0037 仅修正参数写入成功的分支。此机 misc 长度和参数起始偏移相等，不要在手机上手动运行写入命令。
- 0038 只跳过关闭不存在的事件。0039 适用于未安装厂商密钥扩展的系统。0040 保留未配置的安全等级为未知。
- 用 python3 profile1954.py BACKUP OUTPUT 从修复前的 system、vendor 备份树生成 11 个 cfg。仅适用于本次 panther 的 1 MiB misc、无独立 updater、未启用 RKC 和 pids 控制器、缺少 stune、blkio 目标组及定制挂载程序的组合。保留 cpuset。检查 USB 启动阶段、memcg 成员和启动完成参数。移植到其他基线时重新核对这些条件。

本轮 Mac 工作目录为 out/fix1954。backup 和 old.sha 是回滚依据，new.sha 用于设备校验。脚本不自动修改镜像。

### 0041–0043 音频写入与每帧图形日志

仅用于 panther 的 fresh14、A151 播放适配器、R143 渲染服务、B91 光栅后端和 R54 VDI 基线。0041 将 EP6 48 kHz 双声道请求约束到最多 80 ms 缓冲和四分之一缓冲周期，使用 ALSA 的邻近值协商。0042 在两处流检测达到上限后正常返回。0043 保留非空水印绘制和特殊图层遮罩操作，省略无状态 VDI 的普通遮罩请求。光栅后端不支持 buffer age，矩形列表采用全帧刷新，不声称具备增量刷新支持。该选择不适用于需要从特殊遮罩恢复到普通遮罩的有状态驱动。

从服务器 fresh14 的 out/panther 运行，PORT 指向本仓库。构建器校验四个原始库的 SHA-256，在单独目录使用对应的板级源文件、对象和 Ninja 参数。0041 和光栅源文件在此基线上有既存覆盖。直接对通用源树打补丁不能复现设备镜像。

```sh
work=$(mktemp -d "$PWD/fix2145.XXXXXXXX")
cp -R "$PORT/patches" "$work/"
cp "$PORT/scripts/panther-services/build2145.py" "$work/"
python3 "$work/build2145.py"
```

用 OHOS SDK 23 构建 probe2145.c，链接 -lohaudio -lm。它发出 24 秒低电平测试音，记录 48 个位置、时间戳返回值和欠载计数。实机再用 OHBili 连续播放至少 100 秒，比对实际进度、PCM、双侧扬声器、写入超时和每帧报错。保留播放开始时的慢写记录。Mac 对照数据和回滚原件位于 out/fix2145。

用 python3 test_stream2145.py AUDIO_FRAMEWORK_SOURCE 0042_PATCH 验证普通和快速音频流的检测次数与复位。输入为未打 0042 的源码根目录和补丁文件。

### 0044–0045 光栅全帧更新和默认连接

使用 fresh14 的 out/panther 和已经验证过的 0041–0043 隔离构建目录。BASE 是相对目录名，本次为 fix2145.jTNbXLDI。PORT 指向 OHOS-Pixel7。保留原来的对象覆盖及音频部署，仅重新链接两个图形库。

```sh
work=$(mktemp -d "$PWD/fix2202.XXXXXXXX")
cp -R "$PORT/patches" "$work/"
cp "$PORT/scripts/panther-services/build2202.py" "$work/"
python3 "$work/build2202.py" "$BASE"
```

- 0044 将不可用的年龄 -1 在入口转为需要全量重绘的 0。保留每层历史、可见性记录、滤镜和裁剪更新。全量更新时直接遍历有效历史槽位，避免循环下标换算，并保留移出当前边界的旧脏区。只有非采样、全屏且已覆盖可见脏区时才跳过额外区域合并。
- 0045 默认连接直接走已有的加锁获取和重连路径。显式令牌保留查询、失效诊断和回退。没有修改死亡通知注册逻辑。
- 在 Mac 使用 python3 test2202.py GRAPHIC_2D_SOURCE 0044_PATCH 0045_PATCH 测试。输入未打这两份补丁的源码。该测试抽取实际方法，矩形和远端连接使用模拟对象。真机对照数据位于 out/fix2202。

### 0046 可选直方图插件

Panther 的只读系统未提供 libhistogram.z.so。首次异步任务在工作线程检查默认路径，仅对 ENOENT 记录进程内缺失状态。后续调用沿用无法排队时的失败返回值，跳过建线程和 dlopen。显式注册的插件仍优先，其他错误仍交由加载器处理。安装新插件后需重启相关进程。

用未打补丁的 fresh14 out/panther 增量验证时，将 buildhist.py 和 0046 补丁复制到 mktemp -d fixhist.XXXXXXXX 创建的目录，在 out/panther 运行 python3 目录名/buildhist.py。运行 python3 testhist.py 目录名/src/manager/innerkits/src/plugin_interface.cpp 验证并发和插件加载分支。测试模拟文件探测及插件管理器。完整构建使用 patches/series。
