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
