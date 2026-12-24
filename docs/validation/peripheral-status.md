# Pixel 7 外设状态与 ST21NFC 驱动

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
