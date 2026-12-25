# 前台应用的 Wi-Fi 重连

2026-12-25，Pixel 7 bus01，OpenHarmony 7.0.0.39，内核 6.1.162，同次启动 6ad134d8。普通调试 HAP 仅申请 INTERNET 和 GET_NETWORK_INFO，前台每 200 ms 读取默认网络类型。首次进入 Wi-Fi 时对 https://api.bilibili.com/ 发起禁用响应缓存的 HEAD，不带账号或媒体请求。初次启动收到 200，耗时 500 ms。

三轮均主动关闭 Wi-Fi，断开后等待 3 秒再开启。同一接入点、网关、应用进程 13293 和焦点窗口 183。时间单位为毫秒。默认网络、Shell TCP 和应用收到 200 从请求开启 Wi-Fi 起算。其余列为区间时长。应用使用 STARTUP 毫秒，Shell 使用 /proc/uptime，采样有轮询和调度误差。

| 轮次 | 首次扫描 | 首个 DHCP REQUEST 到首个 ACK | 应用观察到 Wi-Fi | Shell TCP | HEAD 请求 | 应用收到 200 |
|---|---:|---:|---:|---:|---:|---:|
| 1 | 2245 | 87 | 5547 | 5850 | 408 | 5957 |
| 2 | 2236 | 105 | 5386 | 5760 | 677 | 6065 |
| 3 | 2260 | 1860 | 7061 | 7210 | 456 | 7518 |

三轮应用首次请求均成功。第三轮在首次扫描完成通知后又启动扫描，19 ms 后驱动停止，重开前收到一次扫描通知。仅统计首次完整扫描。第三轮 DHCP 等待明显延长，现有记录不能区分 AP、空口或本机延迟。未验证自然断流、漫游、媒体续传或重启持久性。未修改网络栈。测试后卸载本次 HAP，wlan0 为 up，设备恢复 SLEEP。

## 复测

在可中断的已保存网络、USB HDC 连接且 org.panther.devprobe 未安装时执行。先按 tools/wifi/README.md 构建助手，设置 serial 为目标 USB 串号。使用空目录。首轮前确认 start.log 中出现 keep=true 和首次 200。若中途失败，仍需执行最后的清理并核对网络状态。本次本机记录在 out/p1-netapp。

```bash
d=out/p1-netapp
mkdir -p "$d"
export WITH_NETWORK=1
bash tools/devprobe/build.sh >"$d/build.log" 2>&1 &&
  bash tools/devprobe/sdk-sign.sh "$(tail -1 "$d/build.log")" >"$d/sign.log" 2>&1 &&
  hdc -t "$serial" install "$(tail -1 "$d/sign.log")"
hdc -t "$serial" shell 'power-shell wakeup; sleep 1; aa start -b org.panther.devprobe -a EntryAbility; sleep 5; p=$(pidof org.panther.devprobe); test -n "$p" && hilog -x -P "$p" -T DevNet' | tee "$d/start.log"
```

```bash
(
set -e
for i in 1 2 3; do
python3 tools/wifi/reconnect.py "$d/cycle$i.log" --cycle-usb "$serial" >"$d/run$i.log"
hdc -t "$serial" shell "$(cat tools/wifi/radio.sh)" >"$d/radio$i.log"
hdc -t "$serial" shell 'sleep 2; cat /proc/uptime; p=$(pidof org.panther.devprobe); echo pid=$p; if [ -n "$p" ]; then hilog -x -P "$p" -T DevNet; fi; hidumper -s WindowManagerService -a "-a"|grep -E "^devprobe0 |^Focus window:"' >"$d/app$i.log"
tail -5 "$d/app$i.log"
grep -q "reply epoch=$((2*i+1)) " "$d/app$i.log"
done
)
python3 tools/wifi/check_app.py "$d" 3
for i in 1 2 3; do
  python3 tools/wifi/radio.py "$d/radio$i.log" "$d/cycle$i.log"
done
```

仅清理本轮新安装的包，按测试前状态恢复息屏。

```bash
hdc -t "$serial" shell 'aa force-stop org.panther.devprobe; power-shell suspend'
hdc -t "$serial" uninstall org.panther.devprobe
hdc -t "$serial" shell 'cat /sys/class/net/wlan0/operstate; hidumper -s PowerManagerService -a "-s" | grep "Current State"'
```
