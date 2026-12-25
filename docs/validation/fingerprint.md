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

当前尚缺原厂 vendor 解包树的具体 ELF 依赖清单。优先核对量产组件与受信任执行环境接口，随后接入 OHOS 真实执行器，协调局部高亮与取消、超时、息屏时的恢复。不要仅通过添加 HDF 启动项来消除接口不支持错误。最终需由机主在手机上录入，核实正常认证、未登记手指拒绝、取消和重启后解锁；无需导出模板。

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

服务器 ~/github/pixel7-ohos-port/recovery 下的 CP2A.260705.006 原厂包通过同目录 SHA256SUMS 校验。另有 vendor/google/panther 仓库（TheMuppets，37c1244），下述检查取自其 proprietary/vendor 目录。两者来源不同，未逐文件核对。CP3A 仅用于原有恢复流程的版本核对，分析接口不依赖它。

etc/init/fingerprint-goodix.rc 纳入 /dev/fth_fd，启动链等待 ro.vendor.trusty.storage.fs_ready 和 ro.vendor.fingerprint.ta.name，使用 trusty_apploader 加载 TA。bin/hw/android.hardware.biometrics.fingerprint-service.goodix 为 Android AArch64 ELF，VINTF 声明 AIDL V3 IFingerprint/default。lib64/libgf_hal.so 依赖 libtrusty.so、libdmabufheap.so、biometricsuez.so、fp_utils.so 和 Pixel Display 等。

hdr01 复查存在 /dev/trusty-ipc-dev0，未见 /dev/fth_fd 和 /sys/module/fps_touch_handler，/vendor/bin 和 /vendor/bin/hw 下均未见 trusty_apploader。下一步分别核对触摸事件路径和可信应用加载条件，不能从控制通道成功推断可以录入。
