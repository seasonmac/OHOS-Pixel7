# 蓝牙测试应用与启动基线

Pixel 7，OpenHarmony 7.0.0.39，内核 6.1.162，snap02，启动 4ea5132e。DevProbe 调试包 SHA-256 为 28d50110767d19d9d65ff5ea07a31d94df906e902f92f0c35face9d3c5686225。原始记录放在本机 out/p1-ble，未提交 HAP、证书或日志。

## P1 蓝牙

BluetoothHost 的 BT 与 BLE 均为 enabled，nitrous_bluetooth 的 rfkill 为 1。使用 SDK 23 编译独立测试包，最低 API 15，只声明 ACCESS_BLUETOOTH。安装后能启动、载入页面、查询权限，初始结果 -1。未请求运行时授权，未触发扫描。BLE 广播接收、连接、配对、蓝牙音频仍未验证。默认 DevProbe 的权限不变。

在仓库根目录执行，先确认没有已安装的同名应用。仅使用本次签名的包。默认页面不会扫描。

```bash
export WITH_BLE=1
bash tools/devprobe/build.sh
# UNSIGNED 与 SIGNED 分别为构建和签名命令的最后一行
bash tools/devprobe/sign.sh "$SERIAL" "$UNSIGNED"
python3 tools/devprobe/check.py "$SIGNED"
hdc -t "$SERIAL" install "$SIGNED"
unset WITH_BLE
```

## P2 冷启动与热切换

保持应用未授权。测试开始时手机休眠，原屏幕超时 30 秒，无超时覆盖。脚本临时设为 90 秒，退出后恢复。launch1 和 launch2 因之前参数顺序错误触发的系统提示窗阻挡桌面而未采样，已关闭该提示。launch3 在第五轮自动调暗，整组排除。launch4.log 五轮均为背光 2521、请求 90 Hz，不代表实际达到 90 Hz。

```bash
hdc -t "$SERIAL" shell "$(cat tools/graphics/launch-device.sh)" > launch4.log
python3 tools/graphics/launch.py launch4.log
```

每轮先强制停止测试包并确认桌面获焦，使用 aa start -a EntryAbility -b org.panther.devprobe -W 冷启动。记录窗口 ID 和 PID，确认获焦后回桌面，再用同一命令热启动。冷启动各轮 PID 不同，热切换保持同一进程和窗口。冷、热 TotalTime 是 aa 输出。其余时间均从设备 shell 调用 aa 前的 date 计至对应事件，含工具开销，单位 ms。以应用 PID 对齐 ArkUI flush，以窗口 ID 对齐 WMS 的 FirstFrameCallback。RSS 单位 KiB，在命令返回约 1 秒后采样。

|轮次|冷 TotalTime|热 TotalTime|冷命令返回|ArkUI flush|WMS 首帧|冷 RSS|热 RSS|
|---|---:|---:|---:|---:|---:|---:|---:|
|1|264|82|373|463|482|205016|205336|
|2|243|71|394|517|525|203560|205464|
|3|225|108|330|453|468|204352|204404|
|4|242|132|399|521|532|203588|205544|
|5|258|88|419|505|511|203224|205180|

冷、热 TotalTime 中位数分别为 243 和 88 ms，WMS 首帧中位数 511 ms，逐轮比冷命令返回晚 92–138 ms。此处只测进程冷启动，缓存未清空。回调不证明物理面板呈现。结果仅适用于这个页面，不能外推 OHBili 或 SA30。

## 后续扫描验收

经使用者同意后再启动测试包，点 Scan BLE 并通过系统授权。保持应用前台，等待 Finished。仅统计广播记录数，未做设备去重，不保存标识和广播内容。每轮扫描约 5 秒，停止后观察 1.2 秒。每轮须有非空载荷及有效 RSSI、无迟到回调，最后成功注销回调。没有广播时需用已知测试信标复核。

```bash
hdc -t "$SERIAL" shell 'hilog -x -P $(pidof org.panther.devprobe) -T DevProbe' > scan.log
python3 tools/ble/check.py scan.log
```

本次已卸载临时包，核验无残留，手机恢复休眠，超时 30000 ms，蓝牙开关未变。
