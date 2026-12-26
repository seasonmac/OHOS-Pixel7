# Pixel 7 屏下指纹接入

2026-12-25，Pixel 7 panther，OHOS 7.0.0.39、6.1.162，hdr01，启动 23855815-64f8-41f9-b707-f2723b8a2554。用户确认原厂 Android 可用。当前 OHOS **驱动控制通道通过，认证仍受阻**。

## 真机与离线证据

- 本机 out/p1-trio/bus2/bus.log 三轮 GF_IOC_INIT 返回 0、Netlink 协议号 25、创建套接字成功、打开时 IRQ 已注册并在关闭后释放。hosts.log 对应驱动报告 IRQ 480。未测试手指事件、图像采集、录入或认证。
- out/p1-trio/hdf.log 的 12 个用户态服务中有 PIN 和 UserAuth，没有 fingerprint_auth_interface_service。系统已安装 libfingerprintauthservice.z.so，安装文件不能证明 HDI 已发布。
- 从手机 /vendor/lib64 读回的 libfingerprint_auth_interface_service_2.0.z.so 摘要为 ccacbd08a436d2c0e295b26df29d94e196295fcd32bb8928df3b7517ade1a273，导出 FingerprintAuthInterfaceImplGetInstance，包含示例日志标记。DT_NEEDED 仅列出 HDF、指纹 stub、工具和运行时等 7 项，不能用它排除动态加载依赖。
- 服务器 clean/.build/openharmony 下 base/useriam/fingerprint_auth/services/src/fingerprint_auth_service.cpp 按 fingerprint_auth_interface_service 匹配 HDI。drivers/peripheral/fingerprint_auth/hdi_service/src/all_in_one_executor_impl.cpp 的执行器标识写死，公钥全零，注册流程忽略框架数据。禁止将此示例作为真实指纹能力发布。

## 原厂组件线索

服务器 pixel7-ohos-port/device/google 下的 Android 配置提供了以下接入线索，未据此认定某个专有文件已安装。

| 来源 | 结果 |
|---|---|
| pantah/device-panther.mk 第 286–293 行 | Goodix UDFPS 选用 g7_trusty，量产配置引入 udfps_common.mk 与 udfps_shipping.mk |
| 同文件第 397–400 行 | 支持光感前馈与 HAL 控制局部高亮 |
| gs201-sepolicy/whitechapel_pro/file_contexts | 指纹设备 /dev/goodix_fp，TEE 设备 /dev/trusty-ipc-dev0。列出 android.hardware.biometrics.fingerprint-service.goodix 和旧版 @2.1-service.goodix 两种命名 |
| 同目录 hal_fingerprint_default.te | 包含指纹设备、TEE、Netlink、系统 DMA-BUF 堆访问 |

下文已核对 CP2A 原厂组件。仍需验证受信任执行环境接口，随后接入 OHOS 真实执行器，协调局部高亮与取消、超时、息屏时的恢复。不要仅通过添加 HDF 启动项来消除接口不支持错误。最终需由机主在手机上录入，核实正常认证、未登记手指拒绝、取消和重启后解锁；无需导出模板。

## 复测

从仓库根目录使用同一启动的 HDF 查询和库副本。主机工具只检查 ELF、摘要和日志，不运行厂商库。可选参数 `--vendor` 指向已解包的 Android vendor 根目录，扫描文件名相关的 HAL、配置和库，未展开的 APEX 仅列出名称。SDK 23 llvm-readelf 路径可用 OHOS_NATIVE_HOME 覆盖。

```sh
d=out/p1-trio
python3 tools/fingerprint/audit.py "$d/hdf.log" "$d/libfingerprint_auth_interface_service_2.0.z.so"
python3 -m unittest discover -s tests -p 'test_fingerprint*.py'
```

本次返回 published=false、sample_detected=true、status=blocked，退出码 2。退出码 0 只表示需继续真机验收，不代表指纹成功。缺失或截断的服务表按输入错误处理。

## 普通应用和总线复测

out/p1-trio/peripherals-hap.log 中三个独立进程均返回 fingerprint=error:12500005。设备有 /dev/trusty-ipc-dev0 和局部高亮节点，尚未验证可信应用通信。

仅在指纹和定位均空闲时，从仓库根目录运行 `bash tools/peripherals/bus_probe.sh "$serial" out/p1-trio/bus-new`，输出目录需不存在。打开 Goodix 节点会复位传感器并申请中断。探针不注册 Netlink 接收者，不读取指纹数据。随后检查 BCM47765 待机轮询。每轮结束均检查驱动引用、局部高亮和接收机待机状态，复测时 SPI 消息和错误计数始终为零。

## CP2A 用户态对照

服务器 ~/github/pixel7-ohos-port/recovery 下的 CP2A.260705.006 原厂包通过同目录 SHA256SUMS 校验。以下信息来自其 vendor.img（build.prop 显示 panther Android 17、15641320）。另存的 TheMuppets 37c1244 的 Goodix 服务、libgf_hal.so、g7.app 摘要均与原厂包不同，不能混用。

| CP2A vendor 路径 | SHA-256 |
|---|---|
| bin/hw/android.hardware.biometrics.fingerprint-service.goodix | 442c0eac746d64422f47bd89ba5280a349a4c0c9d24f3315e8528f1788ae14d6 |
| lib64/libgf_hal.so | cabb4cb6fd8fa5d069ebd021beb546c0f2584f18346edb0a705192269407b5c2 |
| lib64/libtrusty.so | 4fd4467627bc629e2e4f862832cc67f70c7bd0f8e632cfa489d57bfac8d4e183 |
| bin/trusty_apploader | d01fee9a05bb75cab194c7c18555e0c28f396ea320c62b0762adce1365cddaab |
| firmware/g7.app | 28020a62c5c5bb8e6ac3bdabb37fd99180fb4e2384a1985efdb051ab8039486e |

- build.prop 设置 ro.vendor.fingerprint.ta.name=g7.app、persist.vendor.udfps.als_feed_forward_supported=true 和 persist.vendor.udfps.lhbm_controlled_in_hal_supported=true。
- etc/init/fingerprint-goodix.rc 声明 disabled 的 late_start 服务，用户 system，组 system input。early-boot 调整 Goodix、fth_fd 及 Trusty 工作队列参数所有者。仅当 ro.vendor.trusty.storage.fs_ready=1 且 ro.vendor.fingerprint.ta.name 已设时，用 trusty_apploader 在后台加载指定 TA 并使能服务。后台命令返回不能证明加载成功。bin/storageproxyd 引用该就绪属性，OHOS 需要验证对应的可信存储就绪条件。
- etc/vintf/manifest/fingerprint-goodix.xml 声明 AIDL V3 IFingerprint/default。libgf_hal.so 直接依赖 libtrusty.so、libdmabufheap.so、biometricsuez.so、fp_utils.so、Pixel Display V4 和 Binder 等。fp_utils.so 引用 /dev/fth_fd 和 persist.vendor.udfps.fth.touch_dev_path。服务引用 persist.vendor.udfps.fps_touch_handler_supported，但原厂 vendor/build.prop 未显式设置此值，不能据此认定 FTH 是唯一路径。

## 触摸输入路径

仓库基线 pantah-stock 的 gs201-panther-common.dtsi:20 引入 gs201-ravenclaw-fingerprint.dtsi:31 的 fps_touch_handler。private/google-modules/fingerprint/goodix/fps_touch_handler/fps_touch_handler.c:115、253、863 确认平台驱动在 probe 时创建字符设备并注册 input handler。仅匹配支持 EV_ABS 且 uniq 前 18 字节为 google_touchscreen 的输入设备，绑定名为 fth_touch。该驱动接收多点触摸事件，旧源码采用 V6 触摸区域，当前真机模块使用 V7。它与 goodixfp 的传感器中断通道分开。

从仓库根目录只读复查。脚本仅检查路径、设备树和输入设备元数据，不打开字符设备，不读取事件，不输出设备唯一标识。

```sh
hdc -t "$serial" shell "$(cat tools/fingerprint/paths-device.sh)"
```

out/p1-trio/fp-paths.log 的 6.1.162-android14-11-panther-ohos61 真机结果为 dt.status=okay、dt.compatible=google,fps-touch-handler、fth_eligible=1、fth_bound=0。设备树和触摸设备满足上述匹配条件。未见 /vendor/modules/fps_touch_handler.ko、已加载模块、驱动绑定和 /dev/fth_fd。Goodix、DMA 堆、Trusty IPC、两项工作队列参数及局部高亮节点均存在。所查 vendor 路径下未见 storageproxyd、trusty_apploader、g7.app、libtrusty.so、libgf_hal.so、fp_utils.so 和 Goodix 服务。未加载 TA 或测试指纹数据。

本地 .build/device-reference/vendor_kernel_boot.img（SHA-256 前缀 afd9f50c66d2）的 ramdisk 有 goodixfp.ko，未见 fps_touch_handler.ko。服务器 pantah-stock 编出的模块属于 6.1.124，不能直接装入当前内核。

## CP2A 触摸模块离线验证

原厂 CP2A 的 vendor_dlkm.img（SHA-256 为 2e8062989bd5c66c5456eba341dd8fc5e5d9eaa8937e5501bcff18914cbbddb9）在 /lib/modules/modules.load 明确列出 fps_touch_handler.ko 和 goog_touch_interface.ko。前者依赖后者提供 goog_lptw_notifier_register。Android 声明加载模块，尚不能推断 HAL 在每次认证中都使用此通道。

在 Linux 构建机使用只读 debugfs 提取两个模块并通过管道传给本机校验。下例不写出模块，需要 Python 3.11 和本机 lz4。若需本地暂存，可给 fth_check.py 追加 `--dest out/cp2a/fth`，目标目录必须不存在。请勿提交厂商文件。

```sh
ssh "$builder" 'python3 -B - ~/github/pixel7-ohos-port/recovery/panther-cp2a.260705.006-factory-ed94a24e.zip' \
    < tools/fingerprint/fth_extract.py | python3 tools/fingerprint/fth_check.py - \
    out/p1-camera/lwis01/init_boot.img out/p1-kernel/link02/Module.symvers
```

本次实测用 6.1.162 的 Module.symvers 和 init_boot 内模块导出符号逐级检查。goog_touch_interface.ko 的 121 项导入和 fps_touch_handler.ko 的 55 项导入全部通过 CRC 核对。模块的 vermagic 指向 6.1.157，CRC 通过只证明这些导入符号匹配。不要强制加载。

## 临时绑定和 FTH/PPS 增量镜像

out/cp2a/fth/bind.log 显示 hdr01 同一启动下临时按 goog_touch_interface、fps_touch_handler 顺序加载后，fth_bound 从 0 变为 1，平台设备绑定且 /dev/fth_fd 为字符设备。卸载后恢复到 0，日志有 RESTORED。此次没有打开指纹设备。GNSS 的 PPS 临时验证见 [GNSS 记录](gnss.md)。

从仓库根目录复建。基线为 [hdr01](hdr-linear01.md) 的完整输出目录，触摸模块按上节将 --dest 设为 out/cp2a/fth，PPS 使用已核验的 25Q1-13202328 预编译模块。输出必须为新目录。

```sh
export PATH="/usr/local/opt/e2fsprogs/sbin:$PATH"
python3 -m unittest discover -s tests -p 'test_fth_pps_incremental.py'
python3 scripts/fth_pps_incremental.py out/p2-meta/images out/p1-rs/stock/lp.bin \
    out/p1-kernel/link02 out/cp2a/fth out/p1-trio/bbd_pps_gpio.ko out/cp2a/fth-pps01
(cd out/cp2a/fth-pps01 && shasum -a 256 -c SHA256SUMS)
```

脚本固定六份输入镜像、LP 元数据、内核和三个驱动的摘要，校验触摸模块 121 和 55 项导入及 PPS 的 17 项导入。复用原有增量打包程序，校验模块全集、文件权限和标签、ext4 文件系统及 sparse super 解包内容。启动配置仅在 bootevent.boot.completed=true 的原有相机、Goodix、BCM47765 和 NFC 之后追加 goog_touch_interface.ko、fps_touch_handler.ko、bbd_pps_gpio.ko。前两项顺序保证先注册所需的通知接口。

本次 out/cp2a/fth-pps01 的 fth-pps.json 仅含 /vendor/etc/init/panther.cfg 和 /vendor/modules 下这三个文件。system、init_boot、system_dlkm、vendor_dlkm 保持 hdr01 摘要。vendor.img 为 3464ace5c544a5bf88fd54220bb9312548fd988a221609a95c2e0ab0e447ea88，super.img 为 3491cb96ed576637f11923aede50040dee4368ca12d3aefad6e343c687366e97。增量打包沿用 debugfs 文件时间，复建时以各自清单核验。

打包清单中 device_tested=false 记录构建时状态。之后已在 A 槽只刷写 super，重启进入 38ec3c97-ca30-4dd7-9e85-dd672cea4b03。out/cp2a/readback.log 中回读 system_a、vendor_a、init_boot_a、boot_a、vbmeta_a，只有 vendor_a 改变且与候选相符。三个模块均为 Live，fth_bound=1，/dev/fth_fd、pps_assert 已出现。HDC、桌面、休眠唤醒、三次 Goodix IRQ 申请释放、相机三摄总线和 24 次缓冲区导入释放通过。NFC 控制器可初始化，仍有已知配置保持问题。未验证手指触摸、息屏解锁和断电冷启动。此镜像未引入 Goodix HAL、TA 或 GNSS 服务，不能据此认定指纹认证或定位已通过。

复核 out/cp2a/boot1/peripherals-hap.log，三个进程均返回 fingerprint=error:12500005。HDF 用户态服务表仍无 fingerprint_auth_interface_service。当前仅验证 Goodix 控制、触摸绑定和[厂商库加载](cp2a-runtime.md)，未启动 Trusty 存储代理或加载指纹可信应用，未读取模板。需核对目标 Trusty 环境和专用存储，完成高亮联动及 OHOS 执行器后再由机主进行录入和认证。

## Trusty 传输和存储设备

out/cp2a/tipc-live/trusty.log 记录只读打开 /dev/trusty-ipc-dev0，向 com.android.trusty.apploader 发起一次 TIPC_IOC_CONNECT。poll 掩码从 0x0c 变为 0x04，关闭后打印 APPLOADER_CONNECTED_CLOSED。对应内核 private/google-modules/trusty/drivers/trusty/trusty-ipc.c 的 tipc_poll 在未连接时额外置 POLLERR。探针不发送应用消息，不连接 storage.proxy，不打开 SCSI 设备。结果仅证明加载器端口可达。

原厂 CP2A 的 vendor/etc/init/hw/init.gs201.rc 定义 storageproxyd，class 为 early_hal，用户和组为 system，传入 /dev/trusty-ipc-dev0、/dev/sg1、/data/vendor/ss 和 ufs。post-fs-data 创建 /data/vendor/ss 和 /mnt/vendor/persist/ss，将 /data/vendor/ss/persist 指向后者，再重启代理。代理支持 UFS RPMB 可靠写操作。仅把数据目录改成临时目录无法保证不写 RPMB。探针运行时未见上述目录、/dev/sg1 和加载器二进制，不应自行填入就绪属性。

目标内核未启用 CONFIG_CHR_DEV_SG。tools/fingerprint/sg_check.py 从本机 6.1.162 原厂 vendor_kernel_boot.img 提取 sg.ko，固定输入与产物摘要，95 项内核导入符号全部通过。out/trio2/sg01/sg.log 记录临时加载后 /dev/sg0 至 sg6 出现，其中 sg1 指向 UFS LUN 49476，模式为 0660，属主和组均为 usb_host。临时测试只检查设备与 sysfs 后卸载，记录 BOUND 和 RESTORED。原厂服务用户 system 的访问能力仍需核实。

```sh
bash tools/fingerprint/trusty-probe.sh out/cp2a/tipc-offline-repeat
# 第二个位置参数为 USB 设备序列号，增加仅连接和关闭的测试
bash tools/fingerprint/trusty-probe.sh out/cp2a/tipc-live-repeat "$serial"
python3 tools/fingerprint/sg_check.py .build/device-reference/vendor_kernel_boot.img \
    out/p1-kernel/link02/Module.symvers out/cp2a/sg-repeat.ko
```

## 原厂版本与离线解包

CP2A 的 android-info.txt 和 FBPK 头均为 cloudripper-17.0-15199429，tzsw 段为 Project: cloudripper, Build: 15179829, Built: 01:29:57 Apr 10 2026。实机上报 cloudripper-17.0-15902555 和 Project: cloudripper, Build: 15729144, Built: 23:32:29 Jun 25 2026。两套版本不同。g7.app 的 TrustyApp 封装标记不能证明兼容性。CP2A 只用于离线分析与 linker64 --list，不启动其存储代理或加载 TA。

CP2A Linux 端依次校验 vendor 和 system 镜像，按 DT_NEEDED 递归收集 vendor、system 和 runtime APEX 内的 ARM64 依赖。本机暂存脚本核对固定清单和各文件摘要，从中仅选两个程序和四个设备缺失的库用于链接器检查。g7.app 留在私有压缩包中，不部署。以下命令不向服务器回写产物。

```sh
umask 077
ssh "$builder" 'python3 -B - ~/github/pixel7-ohos-port/recovery/panther-cp2a.260705.006-factory-ed94a24e.zip' \
    <tools/fingerprint/trusty_inputs.py >out/cp2a/trusty-inputs-repeat.zip
python3 tools/fingerprint/trusty_stage.py out/cp2a/trusty-inputs-repeat.zip out/cp2a/trusty-offline-repeat
```

CP3A 使用本地 Python 3.11 或更新版本、e2fsprogs 和 OHOS SDK 23 的 llvm-readelf。脚本检查原厂包摘要、android-info.txt、FBPK 头和 tzsw 范围内的完整构建字符串，随后校验 vendor 产品及 TA 配置。输出包括原厂配置、私有 ELF、g7.app、依赖清单和 SHA256SUMS，不执行其中任何组件。此检查不能证明存储迁移或指纹模板兼容。

```sh
python3 tools/fingerprint/cp3a_inputs.py out/trio2/panther-cp3a.261005.002.a1-factory-857f0cec.zip out/trio2/cp3a-fp
(cd out/trio2/cp3a-fp && shasum -a 256 -c SHA256SUMS)
python3 -m unittest discover -s tests -p 'test_fingerprint*.py'
```

## 私有进程的启动就绪通知和唤醒锁

CP2A 原厂 storageproxyd（aa0957ab87259faee867af327fc17eb1ad21c7fa7d16850b29e15cdd9efaf3f5）在 0xb420 调用 acquire_wake_lock(1, "ufs_seq_wakelock")，在 0xb7fc 释放同名锁。0xc798、0xc7b4 分别按条件上报 fs_ready_rw 和 fs_ready，经 0xcd78 调用 property_set，值为 "1"。不能按固定到达顺序等待，也不能从一个事件推断另一个。CP3A storageproxyd 的对应调用为 0xb2d0、0xb6ac 和 0xcbf8，已核对两个键、参数 1 与同一锁名。

```sh
bash tools/fingerprint/build-storage-bridge.sh out/trio2/storage-bridge.so
# Linux 主机上执行。使用真实进程和套接字，电源节点写入改由测试管道捕获。
cc -std=c11 -Wall -Wextra -Werror -O2 tests/test_fingerprint_storage.c -o out/test-fingerprint-storage
timeout 5 out/test-fingerprint-storage
```

Android NDK 编译的 API 35 ARM64 目标的 storage-bridge.so 导出 property_set、acquire_wake_lock、release_wake_lock 及两个仅处理 IVold 的 ServiceManager 查询函数。仅在已获授权且满足可信存储前提时供 storageproxyd 私有子进程使用。父进程创建两组 AF_UNIX、SOCK_SEQPACKET、SOCK_CLOEXEC 的 socketpair，随后 fork。storageproxyd 子进程继承 fd 198 用于就绪事件，fd 197 用于同步唤醒锁请求和确认。仅在该子进程设置 LD_PRELOAD 指向 storage-bridge.so 的绝对路径，直接 exec 当前目录内的 CP3A linker64。其他进程不继承这两条通道。

- 通过 SO_PEERCRED 核实对端是当前父进程。仅原程序调用两个指定键并写入精确值 1 时向 fd 198 发送对应的单条消息 `ro.vendor.trusty.storage.fs_ready=1` 或 `ro.vendor.trusty.storage.fs_ready_rw=1`。无换行或结尾 NUL。无启动时主动通知，不改全局属性，其他键值、无效描述符或消息发送失败均返回错误。
- 父进程按数据包长度与内容匹配，分别记录两种事件。超时、子进程退出、截断或不符合预期的消息均应停止后续动作。两个事件仅说明该代理报告的文件系统状态，不证明 TA 可用。
- 原厂代理用户 system 无权直接写当前 /sys/power/wake_lock 和 wake_unlock。适配库经 fd 197 发送单字节请求，申请为 1，释放为 0。父进程独立线程写入内核接口，成功才回送相同字节。锁名为 panther_ufs_seq_ 加父进程 PID。申请时设 60 秒内核超时，释放时写同名锁。失败向调用方返回错误，避免长期持锁。主机测试覆盖事件顺序、非父进程、非消息套接字、错误键值、丢失描述符、锁超时格式和释放路径。未通过此测试启动存储代理、访问 RPMB 或加载 TA。


## CP3A 私有会话复测

从仓库根目录调用 `bash tools/fingerprint/storage-live.sh "$serial" out/trio2 deps`。第三个参数必须明确指定，无默认执行动作。运行前确认 cp3a-fp 已解包。脚本会重新编译 Android 适配库，核验固定的 SHA256SUMS 摘要 f5ba8a8a357c49bc67b2e26bf478a4e2141810cad2df77d82648b343c5aeee55 及每项文件，按两程序的 DT_NEEDED 递归选择 CP3A 依赖和 linker64。设备侧核对 panther、内核、bootloader、Trusty，并复核传输摘要。运行目录属主 root、组 1000，目录与各程序模式 0750，库和 TA 模式 0640。日志位于新建的 storage-模式.随机后缀/live.log。

| 显式模式 | 操作和验收 |
|---|---|
| deps | 两程序仅运行 linker64 --list，要求均能解析，libtrusty.so 来自当前私有目录。无 SG 模块、会话程序或 TA 上传。 |
| storage | 另编译 OHOS 会话程序，临时加载已验证的 sg.ko，核对 sg1 类型、设备号及目标 UFS LUN，运行 ./session storage。要求单行 STORAGE_OK、会话正常退出和 RESTORED。不传 TA。 |
| app | 在 storage 的基础上另传已校验的 g7.app，执行 ./session app，要求单行 APP_OK、会话正常退出和 RESTORED。 |
| version | 仅在同次启动已加载匹配 TA 后，对已就绪的存储代理使用独立的 goodix-version 进程。不传 TA 和指纹服务。要求 GOODIX_VERSION_OK、VERSION_QUERY_OK 和 RESTORED。 |

storage、app 与 version 仅限已确认同版本、已授权真实持久化写入的场景。RESTORED 仅指临时 SG 模块和可见挂载检查通过，无法撤销 TEE、RPMB、persist 或 /data 内已写入的状态。APP_OK 不代表指纹录入或认证成功。此流程不操作指纹模板。


## CP3A Goodix 用户态依赖

本地 out/trio2/cp3a-fp/report.json 的 bootloader 与 tzsw 版本均与真机相符，包含 51 个 ELF。g7.app 的 SHA-256 为 7c8d2e691a2114971f9db3cd7446b96023064b5e4351c91ccf806b87ecffb7d8。storageproxyd 与 trusty_apploader 的运行依赖共 23 个 ELF，out/trio2/storage-deps.TSybK0qp/live.log 记录两者均通过 --list，依赖来自独立目录。

CP3A 的 fingerprint-goodix.xml 声明 AIDL V3 IFingerprint/default。服务导入 AServiceManager_addService 和 AIBinder_setExtension，libgf_hal.so 导入 AServiceManager_getService、IPowerExt、tipc_connect、tipc_send，fp_utils.so 导入 AServiceManager_isDeclared、AServiceManager_waitForService、Pixel IDisplay 和 ASensorManager。Android 的服务名与 OHOS HDF 发布接口不同。后续需区分 HAL 初始化、服务发现、光感、局部高亮、触摸区域和可信应用通信各阶段，避免把动态装载成功当作认证通过。

独立验证使用 `bash tools/fingerprint/goodix-check.sh "$serial" out/trio2`。同一私有树按 Goodix 入口解析出 45 个 ELF。仅传这些文件及 load-private，排除 g7.app、storageproxyd 和 trusty_apploader。检查相关节点存在性，在 --list 后以无 /dev 的独立根目录和 UID 65534 检查 libgf_hal.so 的 RTLD_NOW 重定位和入口符号归属，不调用 HalContext::init。

## CP3A 真机存储代理与 g7.app

OHOS 没有 Android vold。未适配时代理在 Binder 服务发现阶段等待。私有适配只对 android.system.vold.IVold/default 报告服务缺席，其他服务名立即返回进程错误。代理沿原厂路径自行检查 /proc/mounts。父进程额外检查 /proc/self/mountinfo、userdata 设备号、唯一可写 F2FS 挂载及 checkpoint 状态，在启动和提交应用前各检查一次。未构造监听器、全局属性或就绪事件。

本机真机验证先执行 deps 和 storage，随后按授权执行 app。sg1 为 21:1、类型 30、UFS LUN 49476。进程以 system 身份先报告 fs_ready_rw，再报告 fs_ready。原厂 trusty_apploader 返回 0，出现 APP_OK、SESSION_EXIT_OK、RESTORED。Goodix 独立重定位也通过。代理 SIGTERM 处理器在 CP3A 的 0xe3a0 置停止标志，0xe358 只在已置位时报告终止，0xe394 将负值映射为退出码 1。父进程仅在主动停止并捕获对应 -1 消息时接受该退出码。

测试保留原厂 /data/vendor/ss 目录及 persist 链接，允许 TEE 自主管理持久化存储。临时挂载和 sg 模块已清理。未读取指纹模板。该结果只验证 TA 加载，不能替代录入、匹配或 OHOS 用户认证验证。新下载的 CP3A 压缩包已清理，保留本地经清单校验的组件。

## Goodix 版本查询

out/trio2/goodix.log 中 CP3A 私有库检查实际返回 relocated=libgf_hal.so uid=65534 entry_called=0。版本探针单独使用 CP3A 的 libgf_hal.so，摘要固定为 1599b83c73859616b40fed2b4288be1259968b362b1ab06577d74358b6dcebc8。构建时限定 9 个原厂导入符号。ABI 声明依据此二进制的 ARM64 对象尺寸、成员位置和 libc++ 字符串布局，不能直接复用于其他版本。

```sh
bash tools/fingerprint/build-goodix-version.sh out/trio2/cp3a-fp/private out/trio2/goodix-version
```

仅在 SG、Goodix 及存储均满足条件时使用 storage-live.sh 的 version 模式。探针使用实际 Device::open 与 controlSpiClock、CaEntry::startTap 和 HalContext::getTaVersion。打开设备会复位传感器并临时占用中断。此阶段不启动 Android 指纹服务或完整 HalContext::init，不开启 Netlink 监听、触摸事件、模板枚举或认证，不构造 TEE 命令。完整引擎中的电源、显示和传感器接口仍未验证。

首次 out/trio2/storage-version.PQ8KHqez/live.log 记录 device_open=0、spi_clock=0、ca_start=0、clock_release=0，TA 返回 V26.02.01.86。之后额外调用的 shutdownTap 返回 1012，整轮未通过。CP3A 库的主动退出路径要求 4 字节响应，失败原因为何尚未确认。完整 deinit 会先调用 Device::remove 和 close，再调用 shutdownTap 且忽略它的返回值，不能借此证明主动退出成功。

修订探针仅释放当前客户端。离开作用域时 HalContext 析构经 destroy 回收 Device 与 CaEntry，TrustyApp 析构释放映射和描述符。程序按设备号检查自身 /proc/self/fd，要求 Goodix 和 Trusty 描述符从各 0 个变为各 1 个，再恢复为各 0 个。通过仅表示客户端查询与释放成立，不表示 TA 已退出。

复测 out/trio2/storage-version.60ouk2WF/live.log 返回同一版本 V26.02.01.86，三轮描述符检查分别为 0/0、1/1、0/0。GOODIX_VERSION_OK、VERSION_QUERY_OK、SESSION_EXIT_OK 和 RESTORED 均出现。首次主动 shutdownTap 返回 1012 的问题仍独立保留，复测没有重复调用它。

## CP3A Goodix HAL 独立初始化探针

`storage-live.sh` 的 `init` 模式仅适用于已加载同版 TA 的设备。传输包不含 g7.app 和 Android 指纹服务。NDK 构建脚本锁定上面的 libgf_hal.so 摘要，检查 Goodix 导入仅有 HalContextExt 的构造、init、析构、Thread::join 和 getDisplayType。原厂初始化会启动内部事件线程。探针不建立用户会话，不设置回调，不请求采集、枚举、录入或认证。

CP3A 的 DataSynchronizer::injectMtCali 路径会尝试读写生产校准分区。为避免触及该分区，客户端进入单独的挂载和网络命名空间，切换到临时根目录，关闭继承的存储连接并降权后再加载原厂库。客户端只能看到只读程序目录、只读板级标识（plat 下的 platform、product、stage、major、minor）与 panel_name，以及 null、goodix_fp、trusty-ipc-dev0 和 dma_heap/system。缺少 Binder 节点时，私有适配库只返回服务不可用。没有访问块设备、触摸输入或背光控制的路径。独立的 storageproxyd 保留原有检查和持久化能力，不能保证 TEE 内部没有写入。

成功要求 `hal_init=0 ready=1`、`hal_released=1`、`HAL_INIT_OK`、`SESSION_EXIT_OK` 和 `RESTORED` 同时成立。ready 检查初始化线程已结束且 Goodix 和 Trusty 各有一个描述符，released 要求析构后两者均归零。前后检查模块引用计数和局部高亮状态均为零。通过仅证明本次客户端初始化及释放成功，不能据此确认校准、TA 主动退出或用户认证可用。

### 隔离初始化真机结果

2026-12-25 在新启动的工程机上，先以 app 模式核验并加载 CP3A g7.app，随后在授权范围内运行 init。原厂 HalContextExt::init 返回 0，初始化完成线程已结束，连接期间各持有一个 Goodix、Trusty 设备描述符，正常析构后全部释放。出现 hal_init=0 ready=1、hal_released=1、init_status=0、HAL_INIT_OK、SESSION_EXIT_OK 和 RESTORED。模块引用和局部高亮状态测试前后均为 0。仅客户端被隔离，TEE 可通过正常存储代理自行持久化。未读取或比对内部校准内容。

本次不包含指纹录入、认证或模板操作。服务器 OHOS drivers/peripheral/fingerprint_auth/hdi_service/src/all_in_one_executor_impl.cpp 仍为示例实现，Enroll 返回 OPERATION_NOT_SUPPORT，Authenticate 返回 NOT_ENROLLED。需要另行对接实际执行器和 UserAuth 凭据流程。

## UserAuth 与 CP3A 的凭据边界

以下路径相对于服务器 `clean/.build/openharmony`。已核对 `baselines/openharmony.xml` 对应的 drivers/interface（fc80a41187c4）、drivers/peripheral（141a70d855a6）和 base/useriam/fingerprint_auth（2db6d3f63e4b）。CP3A 一侧依据本地已校验的 `out/trio2/cp3a-fp/private` 静态检查，未调用录入或认证。

| 环节 | OHOS 7.0 源码依据 | 原厂接口与缺项 |
|---|---|---|
| 注册 | `drivers/interface/fingerprint_auth/v2_0/FingerprintAuthTypes.idl:115` 定义 sensorId、executorMatcher、角色、安全等级、publicKey 等，`IAllInOneExecutor.idl:72` 的 OnRegisterFinish 接收 frameworkPublicKey 等注册信息。 | `fingerprint-goodix.xml` 声明 Android AIDL V3 IFingerprint/default。`android.hardware.biometrics.fingerprint-V3-ndk.so` 的 createSession 使用传感器 ID、用户 ID 和回调。Android 会话没有实现 OHOS 执行器注册契约。 |
| 录入 | `drivers/peripheral/user_auth/hdi_service/idm/src/enroll_specification_check.c:50` 的 CheckIdmOperationToken 校验本地 PIN 令牌、有效期、挑战、用户及安全用户标识。随后 HDI `IAllInOneExecutor.idl:103` 的 Enroll 接收 scheduleId、extraInfo 和 callback。 | `libgf_hal.so` 的 GoodixFingerprintEngine 导出 generateChallenge、enroll(HardwareAuthToken const&, int)、revokeChallenge，resetLockout 同样要求 HardwareAuthToken。OHOS PIN 校验不产生绑定到该挑战和 Android 安全用户的 HAT，不能将 extraInfo 或 PIN 令牌直接转发。 |
| 认证 | `IAllInOneExecutor.idl:116` 的 Authenticate 还带有 templateIdList 和 endAfterFirstFail。`IExecutorCallback.idl:61` 的 OnResult 回传 result 和 extraInfo。`drivers/peripheral/user_auth/hdi_service/coauth/src/executor_message.c:391–415` 的 CreateExecutorResultInfo 以 needSignature=true、KEY_TYPE_EXECUTOR 解析并验证结果。 | GoodixFingerprintEngine::authenticate(long, int) 对应 Android 操作请求。V3 的 onAuthenticationSucceeded 返回标识和 HAT。该回调本身不能证明 OHOS 调度、用户和模板范围匹配，也不能替代已注册执行器的签名结果。 |

下一步应先确认厂商支持的可信接口能否完成两项工作。一是依据合法的用户验证为本次 Goodix 挑战取得有效 HAT，二是验证 Goodix 的认证结果、绑定 OHOS 用户和调度、由真实执行器产生 UserAuth 接受的结果。还需明确多用户标识、模板生命周期、锁定和撤销的归属。现有提取物中未找到直接完成上述对接的接口。取得支持前不发布示例执行器，不将初始化、普通回调或无签名结果报告为认证成功。

## 屏下指纹光斑与局部高亮

- **位置**。原厂 `pantah-stock/private/google-modules/display/samsung/panel/panel-samsung-s6e3fc3-p10.c:146–172,547` 在面板初始化时配置 LHBM 区域。第 163 行给出中心 (0x21C, 0x6B1)，即竖屏 1080×2400 下的 **(540, 1713) px**，尺寸字段 size=0x63。已有 `out/p2-p10/wake1.log:168` 和 `wake2.log:169` 均记录主机发送 `68 21 c6 b1 63`。未确认当前面板实际显示的光斑边界。
- **尺寸与坐标换算**。上述 size 的十进制值是 99，驱动注释未说明它与像素半径的换算。CP3A 的 GoodixFingerprintEngine::getSensorLocation 从运行时对象读取坐标与半径。下文给出了 CP3A 的静态几何配置，面板实际光学范围还要独立核对。`FingerprintAuthTypes.idl:225` 的 SaCommandParamEnableSensorIllumination 以屏幕宽高的千分比表示圆心，半径用像素。`base/useriam/fingerprint_auth/services_ex/src/sensor_illumination_task.cpp:195–205` 转换圆心并保留半径。原生竖屏圆心对应 (500, 713.75)‰，整数候选 (500, 714)‰，需核对转换后的像素及旋转映射。
- **控制顺序**。原厂 `device/google/pantah/device-panther.mk:399–400` 启用 HAL 控制 LHBM。CP3A 的 CustomizedSensor::setSensorUIReady、FingerprintCore::onEnrollDownEvt 和 onAuthDownEvt 都有请求开启的分支，setPointerUp 等有关闭分支。实际分支受配置和事件影响。请求经 `fp_utils.so` 的 DisplayController::SetLhbm 调用 Pixel Display V4 的 setLhbmState(bool)。隔离 init 没有显示 Binder 服务，未验证此链路。OHOS 可复用 RegisterSaCommandCallback、ISaCommandCallback::OnSaCommands 及 `services/src/sensor_illumination_manager.cpp:55–95` 的启用、点亮、熄灭、禁用和断连清理。绘制图层与控制硬件高亮应分别验证，并确保只有一个控制方。
- **当前面板限制**。同目录 `panel-samsung-drv.c:3508–3552,4859–4864` 要求面板已启用，在可获取 vblank 时等待一个 vblank 再延迟半帧。P10 启用局部高亮受峰值刷新模式限制，判断依据是当前 DRM 模式。即使内部拒绝请求，属性写入也可能返回完整长度。现有 [90 Hz 记录](input01-graphics.md) 中切至 HS90 后物理 TE 仍约 60 Hz，不能按固定 90 Hz 延时推断高亮生效，也不能据此断定面板不支持高亮。

可先独立检查 OHOS 光斑图层的坐标、取消、超时、灭屏和断连后的清理。确认半径和显示控制接口后，再在单独授权的短时显示测试中检查亮屏与实际模式、局部高亮状态、光学位置和恢复。任一条件不满足即停止，保留驱动刷新率限制和超时保护。上述核对没有操作设备或读写面板寄存器。

### CP3A 的 Panther 传感器配置

最初通过的隔离 init 仅挂载了 plat/platform，未检查显示类型。后续版本增加只读 product、stage、major、minor。CP3A 的 fp_utils.so 中 DevCdtInfo 使用大端板级标识。实机已核对 platform=3、product=4、stage=6、major=1、minor=0。libgf_hal.so 的 getDisplayType 在 0x69ad4–0x69ae8 选择 platform=3 且 product=4 的分支，0x69f50 返回类型 7。

静态核对 CustomizedSensorConfigProvider::getConfig 的跳转表，类型 7 进入 0x74a28，从 0x23408 取中心 (540, 1713)，0x74a30 取半径 100 px。0x74b30–0x74b54 以圆心分别加减该半径计算触摸区域边界。该配置与面板中心一致，不能把它与面板 size=0x63 直接等同。

新探针在原有 init 完成后仅追加 getDisplayType 查询。主机 `tools/fingerprint/static_config.py` 在会话清理后校验原厂 ELF 摘要，根据 `live.log` 中实际返回的唯一 `hal_display_type` 解析跳转表及常量，非 Panther 分支报错。结果单独保存为 `static_config.log`。不直接调用 GoodixFingerprintEngine::getSensorLocation，因为它会通过 getConfig 进入可能调用 FpsTouchHandler::Configure 的分支。静态结果不能代替 Android Binder getSensorProps 回包或实测光斑。

在 jsvm03（启动 1b621a10）上复测，原厂板级标识为 platform=3、product=4、stage=6、major=1、minor=0。再次加载 g7.app 后，隔离初始化返回 hal_init=0 ready=1，原厂 getDisplayType 返回 7，析构和恢复检查均通过。主机依据真机返回值从 CP3A 校验过的配置中解析到 static_config display_type=7 x=540 y=1713 radius_px=100。这是所选配置的参数，未验证面板实际光斑。

### OHOS 独立读取 Goodix 显示类型

`bash tools/fingerprint/build-display.sh out/trio2 out/trio2/display-work` 仅在主机构建，需要 CP3A 提取目录及本次 OHOS 构建生成的 `v2_0/fingerprint_auth_types.h`。可通过 FP_HDI_GEN 指定包含 v2_0 的目录。脚本核对两者的摘要，输出到新目录。归档沿用 `storage.tar` 文件名，内容仅包含 fp-display、goodix-display、原厂 linker64 和 libgf_hal.so 的依赖闭包及清单，不含 g7.app、存储代理、Android 指纹服务和内核模块。

OHOS 父进程 fp-display 在私有目录中启动一次性隔离子进程。子进程只能访问只读库目录、板级标识、面板名和 /dev/null，唯一导入的 Goodix 方法是 getDisplayType。父进程要求子进程正常退出，并通过私有 SOCK_SEQPACKET 套接字恰好收到一个 32 位选择器。仅当选择器与已核对的 Panther 分支匹配时才使用从同版 ELF 提取的静态几何配置。进程不会初始化芯片或启动 TA。

- `drivers/interface/fingerprint_auth/v2_0/FingerprintAuthTypes.idl` 定义 SENSOR_INFO=5，输出为 Property.sensorInfo 字符串。`base/useriam/fingerprint_auth/services/src/fingerprint_auth_all_in_one_executor_hdi.cpp:269,386` 与 `user_auth_framework/frameworks/native/executors/src/framework/framework_executor_callback.cpp:60–62` 将它映射到 ATTR_SENSOR_INFO。
- `applications/standard/auth_widget/entry/src/main/ets/common/vm/Constants.ts:141` 定义 FingerPosition。`common/components/FullScreen.ets:155–159,179–180,198,765` 接受 UNDER_SCREEN_SENSOR，解析 JSON 字符串并用位置千分比计算显示位置。原生竖屏下保留数值 500、713.75 和半径 100 px，区别于照明命令所用的整数千分比。尚未验证小组件实际布局。
- `tools/fingerprint/display_property.h` 使用真实生成的 HDI 类型，仅允许单独请求 SENSOR_INFO，不接收用户或模板参数。未调用 `user_auth_framework/services/ipc/src/user_auth_service.cpp:397–402` 的 GetPropertyHelper，因为该入口即使只请求 SENSOR_INFO 也尝试获取用户模板标识。本次没有注册执行器，不能据此认定系统认证服务已可用。

jsvm03 的独立读取已在真机通过。隔离子进程返回 hal_display_type=7，OHOS 父进程生成 UNDER_SCREEN_SENSOR，横纵坐标千分比 500.0、713.75，半径 100 px。退出后 goodixfp 引用为 0，临时目录已清除。此路径不打开指纹设备，也不加载可信应用。

### 只读属性接口复测

同一 CP3A 构建流程现在额外生成 libpanther_sensor_info.a。单线程辅助进程传入已校验的私有目录 fd，调用 panther_read_sensor_info 获取显示选择器和 sensorInfo。C 接口不跨库传递 STL 对象，GetSensorInfo 在调用方构造 HDI 属性。异常退出、短包和多包均拒绝返回属性。

执行 `bash tools/fingerprint/run-display.sh "$serial" out/trio2/display-ro05`。启动 37de4ab3 上返回 7、540×1713 坐标、半径 100 px，sensorInfo 与前一版一致，返回 DISPLAY_OK。日志在 out/trio2/display-ro05/display.log。未加载 TA 或接触模板，仍待接入认证执行器。

### HDI 2.0 执行器属性与服务发现

```sh
bash tools/fingerprint/hdi/build.sh out/trio2 out/trio2/fp-hdi01
bash tools/fingerprint/run-display.sh "$serial" out/trio2/fp-hdi01 hdi
```

启动 37de4ab3，已核对系统代理库和三项运行库摘要。生成的 IAllInOneExecutor 本地虚调用返回版本 2.0，空属性请求被拒绝。GetProperty 只读请求 SENSOR_INFO 返回 0，sensorInfo 与独立 Goodix 查询一致。程序未向系统注册服务或执行器，未提供认证身份。HDF 管理器按名称和描述符分别列举，均返回 0 但 listed=0、described=0。脚本返回 12 表示远端服务发现未通过。证据在 out/trio2/fp-hdi01/display.log，其中 DISPLAY_OK 只标记本地查询完成。

### 系统指纹驱动与服务入口

```sh
python3 -B tools/fingerprint/hdi/audit_driver.py out/trio2/gnss01/{system,vendor}.img out/trio2/gnss-hdi/hc-gen
bash tools/fingerprint/hdi/build-driver.sh out/trio2/fp-driver01
bash tools/fingerprint/hdi/run-driver.sh "$serial" out/trio2/fp-driver01
```

gnss01 共核对七个库。HCB 未声明指纹宿主、模块或服务，hdf_devhost.cfg 也缺宿主。启动 37de4ab3，设备上驱动、服务端 stub 和服务库摘要均匹配，驱动版本 1，生命周期和工厂符号来源检查通过。现有工厂使用示例执行器，未调用 Bind 或工厂，goodixfp 引用数保持 0。见 out/trio2/fp-driver01/audit.log 和 live.log。接入时还需真实可信执行器信息、注册回调和认证指令，不能直接把示例服务发布到系统。

## 37de4ab3 驱动绑定及属性分发

7.0.0.39、6.1.162。使用新目录构建，指定唯一设备 serial。

```sh
bash tools/fingerprint/hdi/build-bind.sh out/trio2 out/trio2/fp-bind01
bash tools/fingerprint/run-display.sh "$serial" out/trio2/fp-bind01 bind
```

out/trio2/fp-bind01/{device,display}.log 记录 CP3A Goodix 显示类型 7。仅在子进程挂载命名空间中将示例工厂替换为只读属性服务。系统驱动 Bind、Dispatch 获取执行器列表、代理查询 SENSOR_INFO 均返回 0，传感器几何信息与原厂查询一致。驱动和挂载已释放，系统库哈希未变，goodixfp 引用数为 0。未注册全局服务，未执行录入或认证。还需对接可信执行器和 UserAuth。

## 宿主离线配置

[生成步骤和约束](../../tools/fingerprint/hdi/README.md)。out/trio2/fp-config01 为独立配置，指纹宿主索引 11。out/trio2/fp-config-camera01 保留相机索引 11，指纹使用 12。两种 HCB 经 hc-gen 反编译、重编译后均一致。系统已有 UserIAM SA 943 的配置。当前 UID 1115 的宿主无法直接复用要求 root 的隔离助手，库存工厂创建的是示例执行器。候选标记 deployable=false，未写入镜像。

## 37de4ab3 受限宿主交接

按[宿主验证步骤](../../tools/fingerprint/hdi/README.md)运行，见 out/trio2/fp-host03/{display,device}.log。早期 fp-host01/02 的目录权限预检未能证明隔离，程序在属性交接之前终止。第三版让子进程单独遮盖 Android 运行目录并清空能力，两个 openat 均以 EACCES 失败。UID/GID 1115、附加组 0、能力 0。父进程只传一次真实 Goodix 显示类型 7，子进程自行完成 Bind、GetExecutorList 和 GetProperty，结果均为 0。驱动和挂载均释放，库摘要未变。仅验证独立进程的属性路径，尚未接入系统宿主或可信认证。

## 37de4ab3 私有 Binder 跨进程属性

按[构建和运行说明](../../tools/fingerprint/hdi/README.md)执行 pair 模式。out/trio2/fp-pair02/display.log 中客户端 PID 8281、UID 1000，宿主 PID 8282、UID 1115。实际驱动分发、GetExecutorList 和 GetProperty 观察到同一个客户端 UID/PID。HDI 2.0 返回一个只读执行器，SENSOR_INFO 与原厂显示类型 7 的面板配置匹配。宿主退出后收到一次执行器死亡通知，Binder 节点、挂载和系统库恢复通过。该执行器无 UserAuth 信任身份，未注册到全局 HDF，未调用录入或认证。

## 37de4ab3 系统 IAM 服务复查

OHOS 7.0.0.39、6.1.162。运行 `bash tools/fingerprint/hdi/run-iam.sh "$serial" out/trio2/fp-iam03`。第一次探测时两个已登记的对照服务也没有描述符索引，因此仅当描述符查询成功且结果为空时才允许回退到已登记的准确服务名。第二、三轮结果一致，见 out/trio2/fp-iam03/live.log。

UserAuth 和 PIN 远端实例分别返回 4.1、3.0，fingerprint_auth_interface_service 未登记，FP_HDI_ABSENT。未访问用户凭据。仍需原厂可信执行器完成 OHOS UserAuth 注册和签名交互，尚未验证录入及认证。

## 37de4ab3 原厂面板参数

在屏幕点亮稳定后执行 `bash tools/fingerprint/run-display.sh "$serial" out/trio2/fp-panel01 panel`，结束后恢复息屏。display.log 中原厂 HAL 与独立内核读数均为 90 Hz 档位、90 Hz 工作频率、全局高亮 0。局部高亮为 0，超时 3000 ms，未提供动态延迟节点。中心 (540, 1713)，半径 100 px。前后状态相同，Goodix 引用为 0。本次未触发光斑或手指采集，未测量面板实际刷新率。

## 37de4ab3 局部高亮预检

[光斑控制库与构建步骤](../../tools/fingerprint/illumination/README.md)。仅在亮屏后运行独立只读 fp-preflight。见 out/trio2/fp-spot01/live.log。CRTC 175 的计数推进两帧，间隔 33,142,212 ns，局部高亮为 0，内核超时 3000 ms。此样本符合约 60 Hz，即使系统报告 90 Hz 档位，也不能按 90 Hz 固定延时。测试后息屏，Goodix 引用和局部高亮均为 0。

控制库按实际帧数检查，未接入全局服务，未在真机上点亮光斑或采集指纹。主机策略测试不能证明实际高亮退出和故障恢复。

## 37de4ab3 普通应用 UserAuth 查询

OHOS 7.0.0.39、6.1.162。[构建与复测](../../tools/fingerprint/availability/README.md)仅使用 ACCESS_BIOMETRIC。out/trio2/fp-hap03 和 fp-hap04 下的 start.log、live.log 和 uninstall.log 记录两次安装、冷启动与卸载。冷启动 TotalTime 分别为 257 和 275 ms，core=true，pinControl=recognized，指纹 ATL1 至 ATL4 均为 12500005。按 SDK 23 getAvailableStatus 定义，系统不支持该认证类型，与指纹执行器未注册一致。未进入录入或认证。

### CP3A 接口核验

[接口对照及复测](../../tools/fingerprint/contract/README.md)覆盖 17 项编译期断言和四个原厂库的 14 个导出方法。现有接口未提供可直接对接 UserIAM 的可信执行器注册和结果签发路径。不能将 Android HAT 当成 OHOS 调度结果。未注册模拟执行器，未录入或认证。

### CP3A 传感器状态

Goodix init 探针现在核对版本、传感器类型、对象以及线程和 UI 标志，限定在已核验的 CP3A 二进制。见[读取范围](../../tools/fingerprint/contract/README.md)。40 项离线测试通过。新增断言尚未上机，旧版 HAL 初始化成功不能证明这些断言通过。

### 触摸处理器 V7 真机查询

gnss01 启动 37de4ab3，屏幕关闭。按[原厂触摸参数核验](../../tools/fingerprint/touch/README.md)执行 `bash tools/fingerprint/touch/run.sh "$serial" out/trio2/fp-fth01`，109 号查询成功，返回 7，引用计数恢复为 0，局部高亮保持关闭。见 out/trio2/fp-fth01/live.log 和 paths.log。按下区域 (440,1613) 到 (640,1813) 和抬起区域 (340,1513) 到 (740,1913) 来自离线推导，见 out/trio2/fp-fth02/profile.json。未写入配置，未读取触摸事件或启动认证。

## 2026-12-26 输入链路只读复测

OpenHarmony 7.0.0.39，6.1.162，启动 37de4ab3。熄屏时执行
`bash tools/fingerprint/touch/run.sh "$serial" out/trio2/fp-fth03 status`。
live.log 记录 version=7、input_connected=1、refs_released=1。这里只查询版本和输入绑定，没有读取手指事件。CP3A 默认区域 440,1613 至 640,1813 来自配置，不代表当前驱动状态。

区域控制库仅离线验证。驱动没有旧区域读回接口，关闭文件也不会自动恢复。实际设置前必须独占设备且已知初始状态为禁用。本轮未写区域、未点亮局部高亮，未录入或认证。

## 2026-12-26 私有 HDI 执行器生命周期

OpenHarmony 7.0.0.39，6.1.162，启动 37de4ab3。按 tools/fingerprint/hdi/README.md 构建并执行
`bash tools/fingerprint/run-display.sh "$serial" out/trio2/fp-pair03 pair`。
display.log 中客户端 28588、UID 1000 经 HDI 2.0 两次枚举到同一个远端对象，两次读取相同的原厂 SENSOR_INFO。私有执行器明确返回 GetExecutorInfo=-2，不能提供可信身份。退出收到一次死亡通知，两个进程均返回 0，fp_binder_restored=1，system_unchanged=1。仅验证属性与端点生命周期，未注册全局服务，未访问指纹模板。
