# Pixel 7 外设状态与 ST21NFC 驱动

## fth-pps01 至 gnss01 真机阶段结果

2026-12-25，OpenHarmony 7.0.0.39，6.1.162。指纹和相机使用隔离环境，GNSS 已安装适配库和 HDF 宿主，接收机进程仍在隔离环境验证。

| 功能 | 真机已验证 | 应用验收和阻塞 |
|---|---|---|
| [指纹](fingerprint.md) | 真机触摸处理器 V7 绑定和版本查询通过，熄屏只读查询 input_connected=1，释放后引用归零。CP3A 对应 Trusty，存储服务两种就绪通知、g7.app 加载、Goodix 版本 V26.02.01.86、HAL 初始化与释放均成功，独立查询返回显示类型 7，UID 1115 受限宿主隔离驱动绑定、私有 Binder 两次枚举复用同一执行器，HDI 2.0 属性一致，宿主退出收到一次死亡通知，可信身份查询返回 -2 | 库存驱动可加载，HCS 和 init 已生成离线候选，未登记，现有工厂使用示例执行器。Goodix 面板读数和 DRM 两帧只读预检通过，局部高亮控制库尚未接入或点亮。系统远端 UserAuth 4.1、PIN 3.0 可查，指纹服务未登记，普通 HAP 两次查询 ATL1 至 ATL4 均返回 12500005，未录入或认证。需打通 Android HardwareAuthToken 与 OHOS 可信执行器两侧的原厂接口 |
| [相机](camera-hdi.md) | CP2A、独立 Binder 环境、Mali、Janeiro、GXP，原厂 HAL 创建后摄 0 和前摄 1，读取 134 和 110 组输出配置，rcp01 上前后摄各收到一帧 640×480 YUV，缓冲区全部归还。gnss01 上隔离验证 VDI 回调生命周期，系统相机驱动分发返回 lcam001、lcam002，各五项能力，独立 VDI 已通过原厂双路会话打开和关闭。启动 37de4ab3 上两个 ID 各 8 帧 NV21 和单帧 NV12 合成数据通过 VDI 和 Surface 回环，重复请求三轮通过，覆盖取消后重提及关闭快门回调，另两轮各 ID 8 次时间戳结果回调通过，HDF 驱动 Dispatch 两路配流通过，私有 Binder 跨进程预览连续 3 轮共 48 帧合成采集和取消后续提通过。临时注册只枚举版后，普通 HAP 和 NDK 均识别前后摄，NDK 两路均查到 640×480 YUV 预览规格。普通前台 HAP 经系统 CameraKit 连续三轮打开、配流、接收和关闭前后摄，共 48 帧合成数据，追加三轮 48 帧均逐帧匹配时间戳。四轮合成 XComponent 显示验证中两路第 1 和第 8 帧采样均匹配，不截屏模式两路开始与结束回调通过，应用主动停止三轮共 150 帧合成数据时间戳和释放数匹配 | gnss01 未安装该驱动，撤销注册后为 7400101、0 台。原厂 HWL 到 HDF Capture 和 Surface 的跨进程联测程序已编译，工作目录布局通过 16 帧合成回环，尚未真机联测，仍缺原厂连续帧接入和常驻 HDF 配置，应用实拍预览、拍照、录像未通过 |
| [GNSS](gnss.md) | CP2A 正式固件握手、OHOS 厂商表解析、启动、回调及恢复待机均通过。gnss01 两次启动均通过 HDI 2.0 远端配置。UID 1021 确认可发现普通 GNSS，未配置 AGNSS 和围栏。独立 GNSS 框架候选 17 已构建，尚未上机。启动 37de4ab3 复测通过，broker06、07、10、11、12 分别临时挂载后，系统 location_host 与同一代理连续启停两轮通过，回调 UID 正确。broker11 验证 2000 ms 配置及重新启用后 1000 ms 默认值，8 秒测试包到期后显式重启成功 | 室内 60 秒收到 59 次空星表，0 次有效定位。独立 Binder 下已修复旧客户端退出误停当前会话，仍仅有空星表，broker12 开机监听镜像通过分区回读，GNSS 会话重启修复已隔离编译，尚未刷写。普通 HAP 确认定位开关关闭、未授权，未验证开阔天空条件，无蜂窝辅助 |

相机元数据来自启动 becdcc41，会话复测来自 1b621a10。两次中间启动 af63a840 使用系统 NDK 枚举返回 7400101、0 台。三个启动 ID 分别与同一设备上的 JSVM 镜像回读记录对应。所测图形分配器接口库和 libui.so 哈希与原基线一致。测试脚本不写入这些镜像。

## fence01 历史基线

2026-12-25，panther，OpenHarmony 7.0.0.39，6.1.162，fence01，启动 bde5e630。原始记录在本机 out/p1-peripherals。普通 debug HAP 使用 SDK 23，只声明 ACCESS_BIOMETRIC 和 GET_NETWORK_INFO。未请求定位、指纹录入、读卡、通信或修改无线电状态。三次独立冷启动返回值一致。测试后卸载 HAP 并恢复息屏。

| 项目 | 系统声明和 API 结果 | 底层与后续验证 |
|---|---|---|
| NFC | NFC.Core=false，isNfcOpen 抛出无业务码异常 | 8-0008 初始无驱动。下述绑定测试通过。仍需 NFC 服务、HDI、控制器初始化和标签读写 |
| GNSS | Location.Core=true，isLocationEnabled=false | spi5.0 的 bcm4775 无驱动。未查位置，开关状态不能证明定位可用 |
| 指纹 | UserAuth.Core=true，FINGERPRINT/ATL1 返回 12500005，类型不支持 | odm:goodixfp 未绑定。待接入驱动、认证执行器并由用户录入测试 |
| SIM 和蜂窝 | Telephony.CoreService=true，1 个逻辑槽，槽 0 返回 1，isRadioOn 返回 8300003 内部错误 | cpif 和 spi9.0 未绑定。SIM_STATE_NOT_PRESENT 无法证明物理卡槽状态。需先补齐基带驱动和 RIL，再用测试 SIM 验证 |
| OTG | USBManager=true，设备数 0 | HDC 连接时 Type-C 为 device，主机模式和外设读写未测 |

## 复测

设备原为息屏且无同名包，按 [DevProbe](../../tools/devprobe/README.md) 准备环境。仅对本次新安装的包执行卸载。device.sh 检查三个进程各项记录完整性，功能状态须按返回值判定。见 run.log。

```bash
export PERIPHERAL_STATUS=1
bash tools/devprobe/build.sh
bash tools/devprobe/sign.sh "$serial" "$unsigned"
hdc -t "$serial" install "$signed"
hdc -t "$serial" shell "$(cat tools/peripherals/device.sh)"
hdc -t "$serial" shell bm uninstall -n org.panther.devprobe
unset PERIPHERAL_STATUS
```

## NFC 临时绑定

本机原厂 vendor_kernel_boot 和 fence01 的 init_boot、Module.symvers 均校验摘要。ST21NFC、BCM47765、Goodix 分别通过 64、78、53 项导入 CRC 核对，包含 exynos-pmu-if 的实际导出。只有 ST21NFC 在本轮加载。三次均创建 /dev/st21nfc 字符设备 10:92，I²C 8-0008 绑定 st21nfc，卸载后模块、绑定和节点均消失。见 nfc1.log 至 nfc3.log。没有打开字符设备或读取标签。

```bash
factory=.build/device-reference/vendor_kernel_boot.img
base=out/p1-camera/fence01
kernel=out/p1-kernel/link02
work=out/p1-peripherals
python3 scripts/peripheral_check.py "$factory" "$base/init_boot.img" "$kernel/Module.symvers" "$work/modules"
bash tools/peripherals/nfc.sh "$serial" "$work/modules/st21nfc.ko"
export PATH="/usr/local/opt/e2fsprogs/sbin:$PATH"
python3 scripts/nfc_incremental.py "$base" out/p1-rs/stock/lp.bin "$kernel" "$factory" "$work/nfc01"
```

nfc01 候选镜像构建完成，super.img SHA-256 为 a65380fbf5c3d2cffdd67b3af390f328bdf14c7e403bb7c18838dff3900593dd。仅新增 vendor/modules/st21nfc.ko 和 vendor/etc/init/panther.cfg 的启动完成后加载命令。system、两个 DLKM 和 init_boot 摘要与 fence01 相同。未刷写，持久加载、重启、休眠唤醒及应用层读卡均未验收。

## bus01 三个驱动持久加载

2026-12-25，OpenHarmony 7.0.0.39，6.1.162。以下结果更新上面的 fence01 初始状态。nfc01 未刷机，实际使用从 fence01 直接构建的 bus01。

1. 原系统 bde5e630 临时加载 goodixfp 和 bcm47765。Goodix 平台驱动和 Broadcom SPI 驱动均绑定，创建 goodix_fp、ttyBCM 和四个 bbd 节点。普通 HAP 冷启动三次，指纹仍报 12500005，定位开关为 false。同时加载 ST21NFC 可正常绑定和释放。见 bind1.log、bound-run.log、nfc-bound.log。BCM47765 导入 misc_register，未见 misc_deregister，未尝试热卸载。正常重启至 227ee5ac 后三个模块和节点均消失，见 reboot.log。
2. 使用上面的 factory、base、kernel、work 和 PATH，执行下列构建。与 fence01 比较，仅在 vendor 增加三个模块和启动完成后的三条 insmod，保留原相机加载顺序。重新从 vendor.img 读取并核对配置与三个 ELF。super.img SHA-256 为 840be5f77d5b5e0713a6356b655a00e25723d9c7d76f211c40859581e4b09254，回退为 out/p1-camera/fence01/super.img。
3. 普通 reboot bootloader 仅重启至 624a1bfb，按 [r2 记录](debug-r2.md) 验证并临时加载 pixel-reboot.ko 后通过 HDC 进入 bootloader。核对 panther、非 userspace、已解锁、A 槽 successful=yes 和 super 容量 0x1fc800000。仅刷 super，七段写入完成，未切槽或擦除数据。见 fastboot.log、flash.log。
4. 首次启动 b0b224dc，同镜像软件重启 6ad134d8。两次 HDC、桌面、RenderService、wlan0 均恢复，三个模块均为 live，驱动链接、七个字符节点和四个文件摘要都符合预期。vendor_a 回读 a62a815a774fbc28fb4829695996998069201bc84bd03bd5b517ee598fe721fc。system_a、boot_a、init_boot_a、vbmeta_a、LP 和两个 DLKM 的摘要刷前刷后相同。见 before.log、after.log、after2.log、installed.log 和 installed2.log。

```bash
# 临时加载只适用于尚未集成模块的 fence01，测试后正常重启
bash tools/peripherals/bind.sh "$serial" "$work/modules"
# 另建新目录，已存在的产物不会覆盖
python3 scripts/nfc_incremental.py --combined "$base" out/p1-rs/stock/lp.bin "$kernel" "$factory" "$work/bus01"
# 刷入后在两次不同启动分别采集，第二次使用 installed2.log
hdc -t "$serial" shell "$(cat tools/peripherals/installed.sh)" >"$work/installed.log"
python3 tools/peripherals/verify.py "$work/bus01/peripherals.json" "$work/installed.log" "$work/installed2.log"
```

第二次启动后重新安装相同签名的外设 DevProbe，息屏后唤醒并执行三次冷启动。三轮均完整记录，NFC.Core=false，指纹返回 12500005，定位开关为 false，radio0 报 8300003。卸载测试包并再次息屏，三个驱动仍绑定，wlan0 网关 3 发 3 收。见 bus-hap.log、post-wake.log 和 wifi.log。未进行 GNSS 定位、NFC 控制器初始化或标签读写、指纹录入或解锁。下一阶段应核对 GNSS 固件与定位服务、NFC 服务与 HDI、指纹认证执行器。无线电故障另需补齐基带链路。

## ST21NFC 控制器初始化

2026-12-25，bus01，启动 6ad134d8。通过 /dev/st21nfc 在真机执行硬件复位、NCI 2.0 初始化、请求保留配置的软复位、再次初始化和软复位。未启动寻卡，没有读取标签或安全元件。测试程序不写入系统分区。接口参考 [ST 驱动定义](https://android.googlesource.com/kernel/msm/+/refs/heads/android-msm-coral-4.14-android11/drivers/nfc/st21nfc.h)、[ST HAL 初始化命令](https://android.googlesource.com/platform/hardware/st/nfc/+/92c17628900e19440482e6f3631d8a59359f33b4/st21nfc/hal_wrapper.cc)及 [Linux NCI 2.x 响应字段](https://github.com/torvalds/linux/blob/master/include/net/nfc/nci.h)。本机 ioctl 分派与 GET_WAKEUP、PULSE_RESET 对应。

| out/p1-peripherals 记录 | 硬件复位至初始化响应 | 软复位至初始化响应 | 两次初始化 | 两次复位均保留配置 |
|---|---:|---:|---|---|
| nci7/run.log | 74 ms | 8 ms | 通过 | 失败 |
| nci8/run.log | 77 ms | 9 ms | 通过 | 失败 |
| nci9/run.log | 74 ms | 10 ms | 通过 | 失败 |

6 次 CORE_INIT_RSP 均为状态 0，长度 24，接口为 01、02、03、00、90。6 次 CORE_RESET_RSP 的状态均为 0，随后 CORE_RESET_NTF 的触发值为 2、配置状态为 1，控制器报告配置已重置。仅记录运行时协议状态，未验证控制器中配置项的实际差异。接入服务时须处理配置重建。启动复位前不应假定存在已初始化会话。

nci1 至 nci6 是探索记录，未计入最终样本。原探针在收到连接额度通知或厂商通知时误判命令响应。修订后只跳过结构合法的 CORE_CONN_CREDITS_NTF 和 6f 02 通知，后者观察到 21 与 30 字节两种长度。其他异常包和超时终止测试。两次初始化完成打印 INIT_OK，配置重置单独返回 7，不能当作整项通过。after-nci.log 显示驱动仍绑定，nci-power.log 显示已回到 Idle，Active Reader/Writer 累计进入次数为零。HAP 的 NFC.Core 仍为 false，系统服务、HDI 和读卡均待验证。

复测前确保无 NFC 服务占用或正在进行的 NFC 业务，使用新目录。此操作复位 NFC 控制器，可能清除运行时配置。

```bash
bash tools/peripherals/nci.sh "$serial" out/p1-peripherals/nci-new
# 等待控制器空闲后检查状态
hdc -t "$serial" shell cat /sys/bus/i2c/devices/8-0008/power_stats
```

## NFC 复位后参数恢复

2026-12-25，bus01，启动 6ad134d8。用 NCI 的 TOTAL_DURATION 验证一个运行时参数，单位毫秒，参考 [NCI 参数说明](https://www.nxp.com/docs/en/application-note/AN13892.pdf#page=34)。没有开启 RF 发现。默认探针仍只检查初始化和配置保留。显式使用 --duration 才会短暂改变轮询周期，须在控制器空闲且无服务占用时运行。

[参数恢复代码](../../ports/phone/nfc/duration.h) 在控制器初始化后读取参数 0x00，仅在当前值不同于目标值时下发 CORE_SET_CONFIG，检查响应状态、失败参数数目，再用 CORE_GET_CONFIG 核对结果。读失败时不写，目标值相同时不重复下发。调用方负责串行化和分离异步通知。当前由独立探针调用，尚未接入系统服务。

| out/p1-peripherals 下的记录 | 初值 | 写入并回读 | 复位后读值 | 重新写入并回读 | 恢复操作耗时 | 结束前核对原值 |
|---|---:|---:|---:|---:|---:|---:|
| duration1/run.log | 1000 | 1010 | 1000 | 1010 | 5 ms | 1000 |
| duration2/run.log | 1000 | 1010 | 1000 | 1010 | 7 ms | 1000 |
| duration3/run.log | 1000 | 1010 | 1000 | 1010 | 4 ms | 1000 |

耗时从调用 ensure_duration 到返回，包含读值、写入与回读，不含复位及初始化。三次都收到 config=1，原生配置保留仍失败。三轮均验证了恢复后再调用无需写入，随后恢复原值、读回并复位。duration-power.log 显示控制器已空闲，读写器模式进入计数为零。没有验证其他参数、持久保存、应用读卡或模拟卡。

```bash
bash tools/peripherals/nci.sh "$serial" out/p1-peripherals/duration-new --duration
```

有效记录需同时包含 test_ms 对应 verified=1、复位后读值、replay 结果、与 original_ms 一致的 restored_ms、DURATION_OK 和 rc=0。发生超时或中断时不能假设已恢复。

### 系统服务缺口

在本机产品配置中未见显式 nfc 组件，真机 /system 和 /vendor 按文件名检索仅发现 st21nfc.ko，hidumper 未列出 NFC 服务。公开上游 [组件清单](https://github.com/openharmony/communication_nfc/blob/master/bundle.json) 列出服务、SA 配置和应用接口，[默认适配器](https://github.com/openharmony/communication_nfc/blob/master/services/src/nci_adapter/nci_native_default/BUILD.gn) 依赖 SN100x 协议栈。需按服务器实际源码版本核对默认协议栈与 ST 的兼容性及 [NFC HDI 生命周期](https://github.com/openharmony/drivers_interface/blob/master/nfc/v1_0/INfcInterface.idl)。本轮没有修改系统能力声明，也未验证上游 master 与本机版本一致。
