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

仓库基线 pantah-stock 的 gs201-panther-common.dtsi:20 引入 gs201-ravenclaw-fingerprint.dtsi:31 的 fps_touch_handler。private/google-modules/fingerprint/goodix/fps_touch_handler/fps_touch_handler.c:115、253、863 确认平台驱动在 probe 时创建字符设备并注册 input handler。仅匹配支持 EV_ABS 且 uniq 前 18 字节为 google_touchscreen 的输入设备，绑定名为 fth_touch。该驱动接收多点触摸事件，用户态需配置 V6 触摸区域。它与 goodixfp 的传感器中断通道分开。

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
