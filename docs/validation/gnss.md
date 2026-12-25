# Pixel 7 BCM47765 与 OHOS GNSS 适配

2026-12-25，panther hdr01，OpenHarmony 7.0.0.39、6.1.162，启动 23855815-64f8-41f9-b707-f2723b8a2554。结论为**驱动节点可打开，GNSS 厂商接口加载失败，卫星定位未测**。没有改变定位开关，没有发出定位请求，没有采集坐标。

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

下一步核对匹配的原厂固件和用户态传输组件，完成上电、补丁加载、真实协议握手及关断回归，再接入 OHOS 服务。需在室外获得真实卫星状态与连续有效位置，并验证停止后不再上报。

## PPS 临时绑定

在上述启动中，普通 HAP 三次冷启动均报告 locationEnabled=false。经单独授权，使用 Google pantah-kernels/6.1/25Q1-13202328 的 6.1.99 预编译 bbd_pps_gpio.ko 进行临时测试。工具核验模块、目标 6.1.162 Module.symvers 的摘要及 17 个导入符号 CRC。跨版本模块仍有风险，本次未强制加载，未加入镜像。

out/p1-trio/pps.log 记录了 live、平台驱动绑定、间隔一秒两次读到相同的 1430.533279139#1、卸载和 RESTORED。复查模块、驱动链接和 pps_assert 均已消失，启动 ID 未变。结果仅证明节点可以创建，接收机待机期间未观测到计数递增。正式集成应使用目标内核对应的源码构建。

仅在明确允许临时加载、设备空闲且具备恢复条件时运行以下命令。启动前须确认没有其他进程管理该驱动。若未出现 RESTORED，先检查模块与设备状态，不自动重试。

```sh
bash tools/gnss/pps.sh "$serial" out/p1-trio/bbd_pps_gpio.ko out/p1-kernel/link02/Module.symvers
```

## CP2A 用户态组件

[服务器旧版 vendor 来源](fingerprint.md#cp2a-用户态对照)中 firmware/SensorHub.patch 共 336212 字节，ASCII 头部 AsicVersion=0x004776A0、BlobLength=164413、ChangeList=625212，SHA-256 为 ba8fe38ffd9e9b20c7b679eea1d6315e3315a5dd66b00bd3f930b00d57d5ea55。尚未验证与当前接收机匹配。

bin/hw/lhd 使用 Android linker64，依赖 liblog、libutils、libhardware_legacy 等。先检查运行库、唤醒锁和芯片版本，再验证 lhd.conf 指向的 BBD 外置补丁加载流程。上层 gpsd 与 lib64/hw/gps.default.so 可作为独立进程适配的候选，后者导出 HMI 和 gps_get_hardware_interface。未启动原厂进程，未向芯片写入补丁。
