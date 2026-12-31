# Pixel 7 BCM47765 与 OHOS GNSS 适配

2026-12-25，panther hdr01，OpenHarmony 7.0.0.39、6.1.162，启动 23855815-64f8-41f9-b707-f2723b8a2554。初测时驱动节点可打开，GNSS 厂商接口加载失败。后续已完成 **CP2A 接收机固件下载、校验和就绪握手**，卫星定位仍未测。没有改变定位开关，没有发出定位请求，没有采集坐标。

## 实测

本机日志在 out/p1-trio。

| 文件 | 证据 |
|---|---|
| bus2/bus.log | ttyBCM 三轮打开、轮询、释放，poll 均为 0，bbd_patch 返回空。 |
| hdf.log、hosts.log | 本次查询未见 location_host 和 gnss_interface_service，vendor 中有 GNSS 接口服务和 HDI 驱动库。 |
| gnss.log | 在独立进程使用系统厂商接口装载器，service_table=null，vendorGnssAdapter.so 报 No such file or directory，probe_rc=10，进程返回 10。 |
| gnss-paths.log | nstandby 路径存在。未找到 SensorHub.patch、gps.xml、lhd.conf、scd.conf 和 pps_assert。 |

探针用 SDK 23 编译，SHA-256 为 9c5523d9030158229643f4050e617267cdacc0eb8e11d5b861f4bbc4d3c56443，设备 /vendor/lib64/libgnss_interface_service_2.0.z.so 为 6633ca7881628e15de2b946d7e78cf6b96398fccfca359de67cfe824be2a188d。使用相同设备、相同库复测，命令从仓库根目录运行。仅查询接口，不调用 enableGnss、startGnss 或缓存位置接口。独立进程的链接器环境与实际 HDF 宿主可能不同，装载通过也不能算搜星通过。

```bash
set -eu
d=out/p1-trio/retest
mkdir "$d"
bash tools/gnss/build.sh "$d/probe"
phone() { hdc -t "$serial" shell "$1"; }
test "$(phone 'param get ohos.boot.hardware' | tr -d '[:space:]')" = panther
phone 'sha256sum /vendor/lib64/libgnss_interface_service_2.0.z.so' | grep '^6633ca7881628e15de2b946d7e78cf6b96398fccfca359de67cfe824be2a188d '
dir=$(phone 'umask 077; mktemp -d /data/local/tmp/gnss.XXXXXXXX' | tr -d '\r')
[[ $dir =~ ^/data/local/tmp/gnss\.[A-Za-z0-9]{8}$ ]]
trap 'phone "test ! -f $dir/probe || unlink $dir/probe; rmdir $dir"' EXIT
hdc -t "$serial" file send "$d/probe" "$dir/probe"
phone "sha256sum $dir/probe" | grep -F "$(LC_ALL=C shasum -a256 "$d/probe" |cut -d' ' -f1)"
phone "cat /proc/sys/kernel/random/boot_id; chmod 700 $dir/probe && $dir/probe; echo ret=\$?" |tee "$d/gnss.log"
```

## OHOS 接入点

- 构建树 drivers/peripheral/location/gnss/hdi_service/location_vendor_interface.cpp 的 Init 用 dlopen 加载 vendorGnssAdapter.so，dlsym 的 GnssVendorInterface 是 GnssVendorDevice 数据对象。arm64 下对象含 size 和 getGnssInterface 指针，共 16 字节。接口表为 size 及 11 个函数指针，共 96 字节。ABI 依据同目录 location_vendor_lib.h，SHA-256 为 f0df806ff59b5cad6a793a25191b36f546e77c72afb638681fbe1261e39035b5。探针只验证表大小与非空槽位。gnss_interface_impl.cpp 的 EnableGnss 要求有效回调和厂商接口，成功后还查询 NI 模块。
- 对照 vendor/hihope/tablet_core_system/hdf_config/uhdf/device_info.hcs，location_host 下 GNSS 节点关联 liblocation_gnss_hdi_driver.z.so，serviceName 为 gnss_interface_service，驱动 moduleName 为 location_gnss。当前 panther 的 hdf_devhost.cfg 未包含 location_host，后续需同步 HDF 配置与真实厂商库。系统 locationhub.json 中 GNSS 为按需启动的 SA 2803，不能仅凭进程未常驻判断故障。

## 原厂传输路径

服务器 pixel7-ohos-port/device/google/pantah/device-panther.mk 的 user、6.1 分支选用 location 下的 lhd_user.conf.p10、scd_user.conf.p10 和 gps_user.6.1.xml.p10，安装至 /vendor/etc/gnss。lhd 配置明确指定 LhePatch=/vendor/firmware/SensorHub.patch、LheBbdPacket=/dev/ttyBCM、LheBbdControl=/dev/bbd_control，待机控制为 /sys/devices/platform/10940000.spi/spi_master/spi5/spi5.0/nstandby。内核 bbd.c 默认 bbd_patch 数组本身为空。ttyBCM 由 Broadcom SPI 驱动处理，不能直接假设 UART NMEA 输出。

gps_user.6.1.xml.p10 的 PPS 路径为 /sys/devices/platform/bbd_pps/pps_assert。内核 private/google-modules/gps/broadcom/bcm47765/Kbuild 将 CONFIG_BCM_GPS_PPS_DRIVER 单独编译为 bbd_pps_gpio.ko，非 bcm47765.ko 的一部分。bbd_pps_gpio.c 匹配 bbd-pps-gpio，probe 创建设备属性 pps_assert。PPS 缺失对定位的影响尚未验证。

接收机就绪后还需接通 gpsd、位置回调及 OHOS 服务。需在室外获得真实卫星状态与连续有效位置，并验证停止后不再上报。

## PPS 临时绑定

在上述启动中，普通 HAP 三次冷启动均报告 locationEnabled=false。经单独授权，使用 Google pantah-kernels/6.1/25Q1-13202328 的 6.1.99 预编译 bbd_pps_gpio.ko 进行临时测试。工具核验模块、目标 6.1.162 Module.symvers 的摘要及 17 个导入符号 CRC。跨版本模块仍有风险，本次未强制加载，未加入镜像。

out/p1-trio/pps.log 记录了 live、平台驱动绑定、间隔一秒两次读到相同的 1430.533279139#1、卸载和 RESTORED。复查模块、驱动链接和 pps_assert 均已消失，启动 ID 未变。结果仅证明节点可以创建，接收机待机期间未观测到计数递增。正式集成应使用目标内核对应的源码构建。

仅在明确允许临时加载、设备空闲且具备恢复条件时运行以下命令。启动前须确认没有其他进程管理该驱动。若未出现 RESTORED，先检查模块与设备状态，不自动重试。

```sh
bash tools/gnss/pps.sh "$serial" out/p1-trio/bbd_pps_gpio.ko out/p1-kernel/link02/Module.symvers
```

## CP2A 用户态组件

[服务器旧版 vendor 来源](fingerprint.md#cp2a-用户态对照)中 firmware/SensorHub.patch 共 336212 字节，ASCII 头部 AsicVersion=0x004776A0、BlobLength=164413、ChangeList=625212，SHA-256 为 ba8fe38ffd9e9b20c7b679eea1d6315e3315a5dd66b00bd3f930b00d57d5ea55。已通过下述真机握手验证。

bin/hw/lhd 使用 Android linker64，依赖 liblog、libutils、libhardware_legacy 等。原厂唤醒锁库等待 Android Binder 服务，阻塞了 BBD 初始化。上层 gpsd 与 lib64/hw/gps.default.so 可作为独立进程适配的候选，后者导出 HMI 和 gps_get_hardware_interface。独立的只读接口表探针已在 out/cp2a/runtime.log 中记录 112 字节、13 槽和零次 init/start。

### 只读检查 CP2A GPS HAL 实现表

Android 进程与 OHOS 的 vendorGnssAdapter.so 使用不同 ABI。CP2A 的 gps.default.so 导出两个 getter。gps_proxy_get_gps_interface 会注册消息处理器，gps_get_hardware_interface 仅通过 ADR 返回静态表。探针只调用后者，检查 HMI、两个 getter、表的相对地址、112 字节长度及 13 个重定位后的函数地址。没有假定这些槽的签名与标准 GpsInterface 一致。dlopen 会运行该库的静态构造器，探针不调用 init、start 或任何表项，不启动 lhd、gpsd 和 scd，不操作 BBD。

使用 Android NDK 35 级别工具链，默认 NDK 30.0.16248370，Linux 主机可设置 ANDROID_NDK_HOME 和 NDK_HOST_TAG=linux-x86_64。

```sh
mkdir -p out/p1-trio
bash tools/gnss/build-gps-table.sh out/p1-trio/gps-table
python3 -B -m unittest discover -s tests -p 'test_gnss*.py'
```

将 gps-table、tools/gnss/gps-table.sh 与私有 lib64/hw/gps.default.so 放入手机同一个独占临时目录。进入该目录后执行以下命令，结束后清理临时文件。

```sh
chmod 700 gps-table && sh gps-table.sh
```

脚本核验库 SHA-256 为 f05eb0d304642126e0161094a5dca6dc2aa0b1d17c3aef5b34565d0fbde41660，然后使用 /vendor/bin/panther_usf/linker64 和 /vendor/panther_usf 运行。预期为 `gps_table_bytes=112 slots=13 init_called=0 start_called=0`。返回 3 表示版本不符，10 表示动态加载失败，11 至 15 分别对应符号解析、导出地址、表地址、表长、槽地址异常。成功仅证明该版本接口可加载，回调结构、与 gpsd 通信及真实卫星定位仍需单独验证。

CP2A 表第一个槽（0x28ccc）跳转到 GpsiClient::Init(GpsCallbacks*)。该函数在 0x2343c 将 `.gps.interface.pipe.to_gpsd` 和 `.gps.interface.pipe.to_jni` 交给 IpcNamedPipe::Init。后续接入应核对运行时目录及这对命名管道。/dev/socket/gps 在读取配置的路径中出现，不能据此将它作为定位数据流。初始化会保留回调指针并用偏移 64 处的函数启动线程，回调存储必须在会话期间持续有效。

### 12 秒接收机握手及恢复

2026-12-25，启动 38ec3c97-ca30-4dd7-9e85-dd672cea4b03，日志 `out/cp2a/boot1/handshake.log`。本次只运行 lhd。传入的临时配置使用私有 nv 目录，关闭 PPS，日志经 liblog 导到标准错误。原厂 libhardware_legacy 在 /dev/vndbinder 上反复等待服务。隔离测试改用 lhd-wake.so 提供同名 ABI，通过 /sys/power/wake_lock 申请 20 秒限时锁，正常释放写 /sys/power/wake_unlock。仅在本次短时测试目录内替换，长期运行仍需适配常驻电源管理。

- `GlLhdInterface::Init` 后 45 毫秒打开 bbd_control 和 ttyBCM，观察到 0xB0 开头的回包。模块引用从 0 升到 3，nstandby 从 0 升到 1。SPI messages 全程为 0，此计数不能单独判定该设备是否通信。
- 芯片返回 ASIC 0x004776A0、ROM 408635。日志包含 `Patch loaded and verified (02/02 - 100%)` 和 `OnFirmwareDownloadDone() bOk=1 ulAsicVersion = 0x054776A0`。从初始化到 OnLhReady 和 ESW:READY 共 888 毫秒。原厂紧急固件路径、lk_enable 与 GPIO 2 仍有告警，本次使用指定的 SensorHub.patch 完成校验。
- 12 秒时外部 timeout 返回 124。约第 11.98 秒 lhd 向 bbd_control 发送 ESW:CRASHED，随后关闭 ttyBCM 并发送 ESW:NOTREADY。该时序与超时退出重合，原因尚未隔离，不能当作正常关机或长期稳定性证明。最终 nstandby、sspmcureq、模块引用均为 0，检查唤醒锁、进程和启动 ID 后报告 RESTORED。此处恢复指设备回到空闲，未读回芯片内存确认内容。

仅在明确允许接收机上电和临时加载固件、设备空闲、USB HDC 已连接时复测。私有目录需备有匹配的 stage/lhd、lhd.conf 和 SensorHub.patch。每次测试前归档已有 handshake.log。若未恢复，先人工核对进程、锁和芯片状态，勿自动重试。

```sh
d=out/cp2a
bash tools/gnss/build-lhd-stderr.sh "$d/lhd-stderr.so"
bash tools/gnss/build-lhd-wake.sh "$d/lhd-wake.so"
bash tools/gnss/handshake.sh "$serial" "$d"
python3 -B tools/gnss/check_handshake.py "$d/handshake.log" --patch "$d/SensorHub.patch"
```

离线检查只需最后一行。省略 `--patch` 时只检查日志中的下载与验证事件，不额外核对本机固件摘要。校验器按时间戳对齐重复的控制台摘录，要求同一 lhd 进程、设备打开、唤醒锁成功、对应芯片版本、固件验证、就绪、超时退出和最终空闲。若摘录包含 ESW:CRASHED 或 ESW:NOTREADY，仅允许出现在就绪之后、初始化后 11 到 14 秒的退出窗口，并以 shutdown_notice 标记。过滤日志无法排除未保留的事件。验收通过只覆盖接收机握手和退出后的状态检查。

## fth-pps01 无网络定位联调

[原厂文件复建](cp2a-runtime.md)后，从仓库根目录运行。依赖 USB HDC、NDK 30、SDK 23、Android 35 的 libbinder_ndk_cpp 头文件和 debugfs。VENDOR_IMG 指向提供 /panther/libc++.so 的 OHOS vendor.img。仅用于授权短时定位测试。

```bash
d=out/cp2a
bash tools/gnss/build-lhd-wake.sh "$d/lhd-wake.so"
bash tools/gnss/build-lhd-stderr.sh "$d/lhd-stderr.so"
VENDOR_IMG="$d/fth-pps01/vendor.img" bash tools/gnss/session.sh "$serial" "$d"
```

private_session.c 在独立挂载和网络命名空间使用 tmpfs，配置关闭 SUPL、RTO、RTI 和 HTTP LTO。测试未更改系统定位开关。客户端只读回调头及计数、有效标志，不输出坐标、卫星 ID 或 NMEA。临时唤醒锁有 20 秒上限，不能用于长时间导航。进程内 ISensorManager 和事件队列使用 CP2A 的接口实现，声明无 Android 传感器，保留回调但不生成样本。构建时核对 7 个虚函数槽。

out/cp2a/session.log 中 lhd 能打开两条 BBD 通道。gpsd 识别 sensor_abi_v1_local 和 sensor_queue_v1_local。初次启动因动态加载 libsitril-client.so 失败退出。即使设置 RILEnabled=false，启动仍调用 RIL。加入原厂客户端及 radioExternal 1.0、1.1 两份库后，不再出现 dlopen failure，仍出现 hwservicemanager、radioExternal 和 Failed to start RIL client，daemon_exit_gpsd=1。当前 OHOS 没有对应服务。客户端 init=0、mode=-1、client_exit=14，未执行 start，未获得搜星或定位结果。不能把没有启动解释为卫星数为零。

停止后接收机引脚、引用计数为零，临时目录和唤醒锁已清理，启动 ID 不变。session_result.py 对本次日志返回失败。后续需要可用的 radioExternal 与无线电服务，或支持独立 GNSS 的真实运行栈，再完成 OHOS vendorGnssAdapter.so、HDF 注册及应用验收。

## CP2A 独立定位复测与 OHOS 厂商接口

```sh
GNSS_DIAG=1 GNSS_ADAPTER=1 bash tools/gnss/session.sh "$serial" out/cp2a 25
```

当前隔离会话对 GpsApi 开放本地 RIL 回调注册，向请求方明确报告蜂窝服务不可用，不合成基站、传感器或位置数据。该模式仅测试独立 GNSS。系统 libgnss_interface_service_2.0.z.so 的 getter 必须返回适配库的同一张 96 字节接口表。OHOS 的库搜索目录只包含 vendorGnssAdapter.so，Bionic 客户端用独立进程与本地消息套接字交互。

真机两次 25 秒测试均收到状态 3、1、2、4 和 24 次空星表。第二次确认正式固件下载并校验通过，客户端运行期间 ttyBCM 中断增加 675，PPS、SPI 统计增量为零。会话退出后接收机待机，模块引用归零。未收到有效位置，验收脚本按预期拒绝通过。CP2A 原厂 /etc/gnss 没有 gps.conf，缺少可选紧急补丁也未阻止正式固件启动。仍需开阔区域验证星表和定位，以及集成守护进程的生命周期管理。

正式路径测试使用 installed 版本。runner 在私有挂载命名空间内将工作目录绑定至 /vendor/bin/panther_gnss，进程退出后真机系统目录不变。60 秒实测收到 59 次空星表，中断增量 935，未定位。另一次无硬件检查先通过系统 getter 加载库，再与绝对路径打开的接口表对比，得到 adapter_loader=system table_size=96。用户确认手机一直在室内，目前无法移到室外。开阔天空下冷启动定位仍待验证。量产路径还需要将厂商库和工作进程纳入镜像，为服务接入启动、停止和故障回收。

后续 15 秒诊断在无预加载的系统 getter 路径上复测，收到 14 次空星表，中断增加 464。固定事件确认 gpsd 选择主机测量引擎，向芯片发出 ASIC、时钟、LNA、射频模式与类型设置请求，lhd 报告 PPS 引脚复用。请求不代表射频配置生效，当前不能区分环境遮挡、射频问题及引擎参数差异。诊断过滤器丢弃原始日志参数。

诊断模式将厂商日志优先级提高至 LOG_DEBUG 后，20 秒内确认 rx_engine_loaded 及 rx_me_request。未输出厂商日志正文。19 次星表仍为空，测量引擎加载完成不能作为射频接收正常的证据。

客户端为回调重入增加保护，拒绝在接收线程同步 stop，避免等待自身退出。通道使用原子状态，异常断开时回收描述符与子进程，并处理非主动停止通知。主机断连测试覆盖这些分支。jsvm03 真机在室内复测 10 秒，收到 9 次空星表，中断增加 456，PPS 增量为 0。stop 返回 0，cleanup 完成，待机引脚、请求和引用归零。此次通过启停验证，定位验收仍失败。待设备移至开阔环境再测冷启动。

## gnss01 常驻 HDI 验证

2026-12-25，基于 rcp01 刷写 super，SHA-256 为 094ccf0484874d4fd49be5df7a6aeba7f0c52683922aef427baec239632524eb。保留 A 槽和 userdata。仅变更 vendor 内 HCB、宿主启动配置并安装 vendorGnssAdapter.so。构建与基线校验见[复测步骤](../../tools/gnss/hdi/README.md)。

刷前 `out/trio2/hdi-check/hdi.log` 只有私有实例通过，按名称查找远程服务失败。刷后执行 `bash tools/gnss/hdi/run.sh "$serial" out/trio2/hdi-gnss01-config --config`。启动 745f9a45 与后续临时内核启动 d5a7390f 的 system_a、vendor_a 均与候选一致。两次均为 listed=1、described=0，按接口描述符列举仍未命中。按名称获取的实际远端代理返回 2.0，remote_config_rc=0，宿主进程映射 /vendor/lib64/vendorGnssAdapter.so。第二次记录在 out/trio2/hdi-reboot/hdi.log。未启动定位，nstandby 保持 0。gps-client、lhd、gpsd 及运行目录尚未集成到宿主生命周期，不能通过系统应用定位。

### 接收机错误恢复

gps-client 在 IPC 模式下保留启动失败 15 和无效回调 17，避免在未进入正常等待时被缺少 STOP 的错误 22 覆盖。回调异常终止本轮等待。执行 `python3 -B -m unittest discover -s tests -p test_gnss_adapter.py`，用本机 socketpair 验证 C 客户端与 C++ 适配库的状态序列 3、1、2、4，空星表、错误以及重开。未改已部署的适配库。本轮设备仍在室内，未再次请求位置，室外非空星表及首次有效定位待验。

### 接收机包与已部署 HDI 复查

按[离线包构建步骤](../../tools/gnss/receiver-package.md)生成 out/trio2/receiver-check04。启动 37de4ab3，运行 `bash tools/gnss/check-package.sh "$serial" out/trio2/receiver-check04`，验证 24 个包内 ELF 对应的载荷和 18 项设备端依赖。真机 param 输出包含尾随空格，已适配。系统加载器解析候选库返回 table_size=96，待机值保持 0。见 out/trio2/receiver-check04/check.log。

同机执行 `bash tools/gnss/hdi/run.sh "$serial" out/trio2/hdi-recheck04 --config`，名称列举命中，描述符未命中，远端代理版本 2.0，remote_config_rc=0。详见 out/trio2/hdi-recheck04/hdi.log。此次没有启动接收机。仍需打通已安装宿主与接收机进程的生命周期，并在室外验证搜星和有效定位。

### 隔离接收机与 HDI 控制通道

启动 37de4ab3，按[接入包说明](../../tools/gnss/receiver-package.md)构建 --broker 版本。未安装候选或发布监听服务。执行以下命令复测。

```sh
bash tools/gnss/run-broker-check.sh "$serial" out/trio2/gnss-ipc01
bash tools/gnss/check-package.sh "$serial" out/trio2/receiver-broker02
```

IPC 进程以 location_host 对应 UID 1022 发起连接，校验两端凭据，经过私有挂载和网络命名空间将 FD 9 传给 FD 3，控制消息往返通过。另在私有挂载中校验接入包的适配库，系统加载器返回 96 字节接口，HDI 2.0 本地配置返回 0。已安装适配库摘要及 location_host PID 未变，nstandby 保持 0。见 ipc.log 和 check.log。此轮未启动 lhd 或 gpsd，没有位置请求。实际 HDI 启停和室外定位仍未验证。

## gnss01 接收机代理候选整包

以保留的 gnss01 为输入和回退包。新目录复测命令如下。

```sh
export PATH="/usr/local/opt/e2fsprogs/sbin:$PATH"
python3 -B tools/gnss/hdi/broker_super.py out/trio2/gnss01 ../out/jsvm01/rollback/lp.bin out/trio2/receiver-broker02 out/trio2/gnss-broker-super
(cd out/trio2/gnss-broker-super && LC_ALL=C shasum -a256 -c SHA256SUMS)
```

super.img SHA256 为 cfd70adee030ffb30cb7c2aa6f86c2c5f66eb6e5777a8b023d6e720f144101a3。四个逻辑分区回读一致，仅 vendor_a 相对 gnss01 变化。vendor.img 与单独生成的 gnss-broker-img/vendor.img 逐字节一致。构建报告见输出目录 super.json 和 broker.json。

未刷写。没有新增自动启动项。待启动环境稳定后，验证手动 serve、系统 HDI Start、回调、停止和待机恢复。室内空星表不能确定室外接收能力，开阔天空离线冷启动仍待测。

## 37de4ab3 隔离 HDI 真机接收机启停

7.0.0.39、6.1.162。系统应用与常驻 location_host 未切换适配库。使用临时私有挂载和网络环境，系统 GNSS HDI 2.0 实现与代理同进程。仅接收机代理以 root 启动，调用方在 Enable 前降到 UID/GID 1022。只记录回调次数、状态和耗时，不记录坐标或 NMEA。以下 --session 显式启动接收机并短时搜星，省略该参数只校验配置。

```sh
d=out/trio2/receiver-broker04
python3 -B tools/gnss/package_receiver.py --broker out/cp2a ../out/rcp01/candidate/vendor.img "$d"
bash tools/gnss/check-package.sh "$serial" "$d"
bash tools/gnss/check-package.sh "$serial" "$d" --session
export PATH="/usr/local/opt/e2fsprogs/sbin:$PATH"
python3 -B tools/gnss/hdi/broker_super.py out/trio2/gnss01 ../out/jsvm01/rollback/lp.bin "$d" out/trio2/gnss-broker-super04
```

最初直接传同进程回调对象，EnableGnss 内的 hdi_objcast 期望代理，测试进程触发 SIGTRAP。改由系统 GnssInterfaceProxy 和 liblocation_gnss_stub_2.0.z.so 完成参数及回调转换。保留系统 CFI。此路径仍不覆盖跨进程死亡通知，同进程测试有 AddGnssDeathRecipient 失败日志。离线 RIL 只提供本地接口，没有蜂窝辅助和 NI 接口。

broker03 的 out/trio2/live02/check.log 首次通过完整启停。系统日志 StopGnss 至 DisableGnss 约 22 秒。broker04 仅在本会话独占、守护进程退出、模块无引用、待机引脚和请求均为 0 后释放已知定时锁，保留未知锁的等待检查。两次均释放 LHD 和 GPSD，回调状态按 3、1、2、4 到达，停机后模块引用及待机引脚均为 0，系统适配库摘要及宿主 PID 未变。

| receiver-broker04 记录 | 启动 ms | 停止 ms | 8 秒内星表 | 最多卫星 | 位置回调 |
|---|---:|---:|---:|---:|---:|
| first.log | 6974 | 3443 | 7 | 0 | 0 |
| check.log | 6959 | 3424 | 7 | 0 | 0 |

super.img SHA256 为 c5c1b502f8d91b7111b791bd2029efc1db333fca3a76a3b3514eb32ffc899c22。四分区回读及 SHA256SUMS 通过。未刷写。仍需常驻 HDF、应用定位和室外冷启动验证。

恢复后 out/trio2/hdi-post04/hdi.log 记录系统远端配置返回 0，按名可用，按描述符仍未列出。宿主 PID 897，启动 ID 不变。

## 37de4ab3 跨进程 HDI 与客户端退出

在 7.0.0.39、6.1.162 临时内核上复用 broker04，按[私有 Binder 步骤](../../tools/gnss/hdi/death/README.md)复测。单独的 binderfs 设备只在两个测试进程所在的私有挂载空间可见。客户端 UID 1000，服务 UID 1022，真实系统代理和桩完成 IPC。每个状态、星表和位置回调均检查发送方 UID。接收机只做离线短时测试。以下目录相对于 out/trio2。

- binder01/normal.log 中库存服务正常启停，启动 7045 ms，停止 3521 ms，7 次空星表。binder01/abrupt.log 中当前客户端进程直接退出，宿主回收接收机并接受新客户端。
- binder01/stale.log 中旧客户端 A 已 Disable，仍保留回调对象。B 启动并收到首份星表后终止 A。系统日志 PID 6732 在 01:29:36.456 触发 ResetGnss 和 StopGnss，比 B 主动停止早约 5.7 秒。B 后续星表为 0，测试失败。代理正常恢复待机。
- 修复版用每次注册独立的死亡监听器识别当前会话。正常关闭注销监听器，当前客户端死亡时关闭接收机并清理回调。SDK 23 独立候选含跨库 CFI，重复构建 SHA256 为 deff31f33e772013f0dd78a8d7442c968a5a6e8266a3962502ad312f547d9be7。relink1/stale-check.log 中 A 退出后 B 继续收到 6 份星表，共 7 份，启动 7041 ms、停止 3420 ms，发送方身份异常 0 次。
- relink1/unit.log 覆盖源版本检查、生命周期模型、上游编译和两次独立链接。候选未替换系统服务，也未打入 broker04 整包。应用定位和室外有效定位仍待测。
- relink1/death-check.log 为同一 SHA256 的反向测试。当前客户端在 4 份星表后直接退出，未显式 Stop 或 Disable。接收机停止、待机及模块引用恢复为 0，原独立宿主继续运行，新客户端配置和关闭均返回 0。

## 37de4ab3 系统 location_host 连续启停

OpenHarmony 7.0.0.39、6.1.162 临时内核。按[broker06 复测步骤](../../tools/gnss/receiver-package.md)使用系统注册的 gnss_interface_service。初次直接在 HDC 所在命名空间挂载，系统宿主仍见旧库，检查失败并恢复。后续仅对原 location_host 的芯片服务挂载空间临时替换两个库。UID 1000 客户端通过服务管理器按名取得 HDI 2.0 远端实例，检查每个回调来自 UID 1022。未改系统定位开关，未启用网络辅助，不记录坐标。

| 轮次 | 系统宿主 PID | 代理 PID | 启动 ms | 停止 ms | 8 秒内星表 | 最多卫星 | 位置回调 |
|---|---|---|---:|---:|---:|---:|---:|
| 1 | 8507 | 8531 | 7025 | 3508 | 7 | 0 | 0 |
| 2 | 8507 | 8531 | 6981 | 3412 | 7 | 0 | 0 |

两轮状态均为 3、1、2、4，停止并关闭返回 0，每轮均恢复待机。见 out/trio2/receiver-broker06/system-test/twice.log。私有配置复测 private2.log 记录 service_candidate=2，系统复测 recheck.log 记录 candidate_mapped=1，恢复原库后宿主 PID 9125，remote_config_rc=0。NI 未实现，当前按名可发现，按描述符未列出。

out/trio2/gnss-broker-super06 仅更新 vendor_a，保留 HDF 配置。vendor.img SHA256 17e10c8272787b52627732a0efea890ee4a90ddbba9c8074ec4dff8c3bbf522a，super.img SHA256 3ebec5146614a5a4f398ac6530bef875ba2d0390e43bbede6ce67df7e66fb105。构建后逐分区回读和全部 SHA256SUMS 通过。候选未刷入。测试期间由脚本启动多会话代理，尚未配置系统自动管理。HAP、室外定位、重启后持久性未验证。

## broker07 系统复测与普通 HAP

同一次启动 37de4ab3，按[接收机包步骤](../../tools/gnss/receiver-package.md)使用 broker07 临时挂载。见 out/trio2/receiver-broker07/system-test/twice.log。系统宿主 9704 和代理 9728 连续完成两轮，启动分别 6978、6989 ms，停止 3419、3421 ms，状态均为 3、1、2、4，每轮 7 次空星表，均无位置回调，异常回调 UID 为 0 次。室内无法判断室外搜星和定位能力。恢复后宿主 10051，原适配库与服务库摘要前缀分别为 ee2288ae、6633ca78，nstandby=0，bcm47765 引用为 0。

[DevProbe GNSS](../../tools/devprobe/README.md) 普通签名 HAP 安装、启动和卸载通过，out/trio2/hap07/live.log 记录 enabled=false allowed=false capable=true。未打开系统定位或申请授权，尚未验证应用订阅。

out/trio2/gnss-broker-super07 仅改 vendor_a，条目从 474 增至 481。五个镜像 SHA256SUMS 通过，debugfs 读回 init 配置与源码一致。vendor.img SHA256 d06739260da5745fa8d2f8e086b24b3c77daeb1ac0195089cef3e70820561121，super.img SHA256 e1af7906657d22075ead2e833fa4739f3e5412cac7f56c0a8aec75c9bcab3c75。未刷入，开机监听和持久性待测。

## 37de4ab3 受限代理与 super08

旧 super07 配置仅含 SYS_ADMIN。在真机私有挂载空间中限制能力集后，wake_writable=0，原接收机校验失败。该镜像不应刷写。加入 DAC_OVERRIDE、BLOCK_SUSPEND 后，CapEff=0000001000200002，wake_writable=1，receiver_package=verified。参见 out/trio2/receiver-broker07-caps/system-test/{caps,twice}.log。

同一受限代理 10507、系统宿主 10482 两轮启动 7067、7066 ms，停止 3366、3384 ms。两轮均收到状态 3、1、2、4 和 7 次空星表，无定位，恢复宿主 10771。此处未验证 init 实际分配的能力及 SELinux 上下文。

out/trio2/gnss-broker-super08 五个镜像校验通过，读回配置匹配。vendor.img SHA256 87278c58d18215f60bec26fee3df0ebe811cb455a02417da8d053ac0d6fa7571，super.img SHA256 b44ef6eeeb16b3ef92fa76575664d45ad632a5b055b265205b4ad84a18ea87bb。未刷写。

## 37de4ab3 broker10 独立会话间隔

原 HDI 使用全局联合体并漏传普通定位的 minInterval，之前的缓存配置可能污染下次普通请求。改为每次调用创建清零的参数并传入大小、模式、间隔。两次独立编译服务库 SHA256 均为 2bc3c72a35b641ddb1985a44e622c30487a2cb22b4f2ca5bdbc1e188539902db。

按[interval 复测步骤](../../tools/gnss/receiver-package.md)在 OHOS 7.0.0.39、6.1.162 的系统 location_host 11013 上通过远端 HDI 调用，代理 PID 11037。见 out/trio2/receiver-broker10/system-test/interval.log。

| 会话 | 代理收到的间隔 ms | 启动 ms | 停止 ms | 空星表 | 定位回调 |
|---|---:|---:|---:|---:|---:|
| 指定 2000 ms | 2000 | 7078 | 3474 | 6 | 0 |
| Disable 后重新 Enable，省略配置 | 1000 | 6961 | 3348 | 7 | 0 |

两轮状态均为 3、1、2、4，异常回调 UID 次数为 0。原宿主配置已恢复，PID 11284，原库摘要匹配、待机引脚和模块引用均为 0。未开启系统定位。间隔验证仅覆盖代理收到的请求，应用回调、实际定位周期和室外定位仍未验收。系统框架有位置事件钩子，应用实测前还需核对其日志行为。

out/trio2/gnss-broker-super10 五个镜像校验通过，vendor.img SHA256 aa6cca537e142e912779d2d49e23fc1c307abbfb5064ada31916670ae1677176，super.img SHA256 986033ea3d1ec4bfb1b0665702f2111382133d72ac10b18502159d27c59f97e4。只更新 vendor_a，未刷入。

## gnss01 定位事件钩子

[只读镜像核查](../../tools/gnss/framework/README.md)确认框架把位置字符串传入阶段 15。固定的 gnss01 system 和 vendor 镜像中未发现该钩子的注册者。未检查运行时扩展及其他日志路径，不能据此断言系统无位置记录。本轮未开启系统定位，未申请应用定位权限。

## 37de4ab3 broker11 到期与显式重新启动

OHOS 7.0.0.39、6.1.162。原实现将到期与传输失败都映射成 22。新客户端在 HAL 已清理时发送到期标记，适配器仍需收到外层恢复成功的 STOPPED 才接受延迟的停止请求。到期不会自动续期。按[接收机包说明](../../tools/gnss/receiver-package.md)通过系统 location_host 临时验证。

| 包与轮次 | 启动 ms | 停止 ms | 空星表 | 有效位置 |
|---|---:|---:|---:|---:|
| 八秒测试包，启动后第 15 秒调用 Stop | 7052 | 3 | 7 | 0 |
| 八秒测试包，重开后第 4 秒主动停止 | 7009 | 3415 | 3 | 0 |
| 正式包，请求 2000 ms | 7059 | 3456 | 7 | 0 |
| 正式包，恢复默认 1000 ms | 6978 | 3464 | 7 | 0 |

out/trio2/expiry11.log 中系统宿主 19264 和代理 19288 两轮复用。第一轮在发出 Stop 前已收到完整状态 3、1、2、4，第二轮发出 Stop 前仅有 3、1。四轮 Stop 和 Disable 均返回 0。out/trio2/interval11.log 中正式包两轮使用宿主 19808、代理 19832。复原后宿主 20325，两个系统库与 gnss01 摘要一致，bcm47765 引用和 nstandby 均为 0。未打开系统定位。正式包只做短时复测，未实测完整 60 秒到期。

out/trio2/gnss-broker-super11 五个镜像校验通过。vendor.img SHA256 de8233e8cc8dce171e78cdec60d3bab140f38e717ee36be8375926c9de2ccf0d，super.img SHA256 02e2d8bce7082f06b45a7799633ad01fa19fb3425d6a9e9f731f18db14c0ad9b。未刷写或验证系统重启后监听。

### broker11 安装后检查

`python3 -B tools/gnss/hdi/test_managed.py` 在本地通过 4 项检查，含候选镜像配置。broker 与 bcm47765、bbd_pps_gpio 都由开机完成事件触发，不能据此假定监听就绪时驱动已就绪。刷入 broker11 后，首次请求前在设备上运行 `sh check-managed.sh`，脚本位于 tools/gnss/hdi。检查 UID、能力、命名空间、监听套接字归属、固件清单和接收机空闲状态，不开启定位。尚未刷入，未验证开机常驻。当前设备在室内，空星表不能确认接收机灵敏度，离线首次定位仍待室外验收。

### broker12 驱动未就绪时保留监听

开机早期收到 Start 时，先核对 ttyBCM、bbd_control 字符设备和空闲状态。未就绪时仅返回错误，不启动接收机，也不在后台补发请求。后续显式 Start 可重试。已经启动过硬件且恢复失败时仍停止服务。10 项套接字、7 项镜像、4 项启动测试通过，包含模拟节点延迟和故障。构建步骤见 [receiver-package](../../tools/gnss/receiver-package.md)。

gnss01 启动 37de4ab3，执行 `bash tools/gnss/hdi/trial.sh "$serial" out/trio2/receiver-broker12 twice`。两轮共用 location_host 21524、broker 21550，均为 1000 ms，各收到 7 次空星表，定位数 0，停止及禁用均返回 0。原服务恢复，host_ready=21811，system_restored=1。日志 out/trio2/receiver-broker12/live-twice.log。未更改定位开关。启动竞态仅离线覆盖，out/trio2/gnss-broker-super12 尚未刷入。

### 会话结束与新订阅候选 super14

gnss01 的定位框架收到接收机关闭回调后未更新运行标记。候选仅在 panther 收到 ENGINE_OFF 后标记需要清理，由下一条显式新请求先执行 StopGnss，成功后允许再次启动。不延长 60 秒上限，不自动重启旧订阅。未修改应用定位权限和系统开关。

真机、gnss01 与构建服务器的 liblbsservice_gnss.z.so 哈希均为 9511eb00aec0d67dc9b216bc6131db7d0f883fe98761a87904b814fb423ec3a0。按[隔离构建说明](../../tools/gnss/framework/README.md)在两个独立目录完成编译链接，取回的候选库逐字节一致，动态导入、导出及依赖与原版一致。三项离线测试通过。记录见 out/trio2/gnss-framework 下的 stable1/remote.log 和 remote.log。

out/trio2/gnss-session-super14/super.img SHA-256 为 56e997abbf907d65fd3cf677fec74473325211642814c39246f19ea50b0ff98f。相比 broker12 仅 system 分区的目标库内容变化，文件权限和标签保持不变。稀疏镜像回读和 SHA256SUMS 五项均通过。未刷入。待真机验证冷启动时代理就绪、到期后旧请求不自启、新订阅可启动、取消后恢复待机。室外搜星及首次有效定位仍待测。

## 2026-12-26 独立 GNSS 的服务发现与候选镜像 17

启动 37de4ab3，OpenHarmony 7.0.0.39，6.1.162。执行
`bash tools/gnss/framework/discovery.sh "$serial"`，结果见 out/trio2/gnss-framework/discovery/discovery.log。UID/GID 1021 下 gps_supported=1，location_host 列出 gnss=1、agnss=0、geofence=0。默认代理成功读取 2.0，未模拟系统能力令牌或完整 SELinux 上下文，未请求位置。

可选扩展缺失时原代码会在新增请求时重复发起连接和加载，并不直接阻止 EnableGnss。新版仅对 panther 调整就绪判断和预加载设备生命周期。按 tools/gnss/framework/README.md 复测。两次独立构建的候选库字节相同，与机上库的 477 项未定义动态符号一致。会话离线测试 4 项通过。

out/trio2/gnss-standalone-super17/super.img SHA-256 为 a70c62540378eedade0bd272b0a7f8e8561c6be2fa8963614ac3be18d1e1bf6f。与 broker12 相比，系统文件仅 /system/lib64/liblbsservice_gnss.z.so 内容变化。五项 SHA256SUMS 校验通过，未刷写。下一步需在安全启动条件下验证框架首次订阅、停止和再次订阅。当前室内空星表不能验收独立冷启动定位。

## 2026-12-26 前台应用的会话释放

启动 37de4ab3。使用 WITH_GNSS=1 构建和签名 DevProbe，安装后以前台 EntryAbility 启动。out/trio2/gnss-hap18/disabled.log 记录 PID 28330，启动 332 ms，enabled=false allowed=false capable=true。未触发权限申请或订阅，随后卸载并恢复熄屏。

页面离开、定位关闭和 20 秒超时先使旧回调失效，再逐项撤销监听。撤销失败时保留相应句柄，自动重试最多两次，未完成前禁止新订阅。执行 `python3 -B -m unittest discover -s tests -p test_gnss_hap.py` 验证异常路径。真实订阅及释放仍需在开关打开且已授权时复测。

## 2026-12-26 GNSS 接收机镜像 28

OpenHarmony 7.0.0.39，内核 6.1.162。构建方法见 tools/gnss/framework/README.md。远端 p0-1223 的 liblbsservice_gnss.z.so 与启动 e040a64d 回读相同。以 session.patch、stop_recovery.patch 顺序隔离构建，对照库与候选 17 的对照库一致。新候选 1c4cee4cc32ae6cb7c4671bb27c2800b6a82bc35b0c615850515e4e677546702 通过导出符号与动态依赖比对，取回后复核补丁、库及清单摘要，服务器临时目录已清理。本地 GNSS 测试 27 项中通过 26 项、跳过 1 项，框架 12 项全部通过。

gnss-recovery-super27 是中间镜像，以 wake-pair23 为基线，只更新框架 GNSS 库。gnss-receiver28 保留其 system 和两个 DLKM 分区，厂商分区使用 gnss-broker-super12 的 vendor.img，含代理、自启动配置、接收机包和 HDI 适配库。稀疏镜像回读及候选、回退镜像各五项摘要通过。候选 super.img 为 229ad01ffa10b36346ac92eb6d0e6d83905301bb436dff408a8b63e5b42fa118。回退镜像为 wake-pair23/candidate。证据目录为本机 out/trio2/gnss-recovery27。

启动 78749edb，fastboot 写入 super 七段，原内核与 boot_a 的 Build ID 一致。system 和 vendor 从 dm-0 和 dm-1 回读，两个 DLKM 未建立 dm-2、dm-3，改按 super 的 LP 扇区偏移直接读取。四个摘要均匹配，GNSS 库、显示库和 HAP 校验库与预期一致。开机后 location_host 896、broker 2225 就绪，未发起定位时 nstandby、sspmcureq 和模块引用均为零。

室内对照使用 20 秒版普通 DevProbe，进程 2662。通过系统控制中心的位置信息开关临时启用定位，仅授予使用期间精确位置。14:20:26.509 和 14:20:50.378 先后订阅成功，两次运行各收到 12 张空星表，均未出现有效 GNSS 或其他来源回调。第 5 秒 nstandby 两次均为 1，停止约 3 秒后两次均为 0，引用归零，应用两次均为 released=true。开关已恢复关闭。证据见 active1.log、end1.log、active2.log、end2.log、disabled.log。不据此判定异常断开恢复或有效定位已通过。

### 30 秒前台探针与断线前记录

启动 78749edb，重新签名并安装 30 秒版 DevProbe，PID 4009。14:23:35.259 记录 subscribed=1。out/trio2/window29/partial.log 中，首张星表在应用开始计时后 8364 ms 到达，最后可见回调为 26359 ms，共 19 张，卫星数均为 0，间隔范围 985–1009 ms，中位数 999.5 ms。此片段未出现首次有效 GNSS 回调。USB 断开前没有收到结束标志，不能断言测试全程在窗边，也不能判定天线或射频故障。用户在重启前读到页面累计 22 张星表、峰值 0、GNSS 回调 0。最后三张星表没有保留单次时间戳，不能由页面确认释放时间。用户从控制中心关闭定位。保持原 USB 连接重启至 0950fac9 后，系统参数确认用户 100 的定位开关为 0，nstandby 和模块引用均为 0，接收机进程已退出，测试包已卸载，桌面 EntryView 获焦。

用 `python3 -B -m unittest discover -s tests -p test_gnss_adapter.py -v` 复测。out/trio2/window29/adapter.log 的 4 项主机测试通过。回归用合成的 800 字节 GPS 和 2576 字节 GNSS 回调，依次传递 0、0、2、64 颗卫星。经 gps_client.c、进程间套接字和 adapter.cpp 后，厂商接口回调数目及字段符合预期，包括载频有效位。该结果只覆盖已假设的二进制布局及适配器传输，不证明真机收到过非空列表，也未覆盖 OHOS 框架到 HAP 的非空传递。
