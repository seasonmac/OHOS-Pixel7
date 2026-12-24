# Pixel 7 Wi-Fi 连续观测

在已授权的测试网络上连接 Pixel 7。使用指定 HDC 串号，选择一个允许测试解析的域名。从仓库根目录执行以下命令。

```bash
bash tools/wifi/build.sh
python3 tools/wifi/watch.py "$SERIAL" "$TEST_HOST" out/wifi/online.jsonl --count 180
```

脚本核对 panther 和启动 ID，在手机临时目录放置经 SHA-256 核验的 ARM64 解析助手，结束后清理本次文件。每轮从 /proc/net/route 读取 wlan0 的 IPv4 默认网关，若未找到则使用 RTM_GETROUTE 查询策略路由表，经 wlan0 发送一次 ICMP 请求，同时用 getaddrinfo 查询测试域名。不会访问该域名上的网页，不采集 SSID、MAC、网关地址或解析所得 IP。目标采样间隔两秒，慢查询会延长间隔，使用 uptime 计算实际跨度。解析超时上限八秒。

- no_route 仅表示在两种查询中均未发现可用的 wlan0 默认网关。策略路由或 IPv6 网络需另查。error 表示无法可靠使用 ping，脚本中止。
- no_reply 可能源于网关禁用 ICMP，先在正常联网状态下确认其响应。resolved 包含系统缓存命中，解析可能走其他网络。测试时记录默认网络和蜂窝数据状态。
- 对照 carrier_changes、收发字节变化及 gateway_changed 判断断流是否伴随链路切换。分别采集稳定连接、断开重连和在线视频播放。结合 DhcpArpChecker 的周期记录核实至少三个自愈周期，单凭采样数和解析结果不能判定播放通过。
- 断开 USB 或重启会终止这一轮，保留部分 JSONL 供定位。必须核对完整的序号、启动 ID 和观测条件。

## 自动重连和亮屏自愈

只在 USB HDC 连接、允许短暂中断手机 Wi-Fi、已保存且允许自动连接的测试网络上使用。不要在通话、热点共享或下载过程中执行。脚本不编辑已保存的网络。使用对应版本手机的 libwifi_sdk.z.so 做链接输入，构建时指定绝对路径。station.c 的接口布局按 OHOS 7 panther 核对。

```bash
mkdir -p out/wifi
hdc -t "$SERIAL" file recv /system/lib64/platformsdk/libwifi_sdk.z.so out/wifi/libwifi_sdk.z.so
WIFI_SDK_DIR="$PWD/out/wifi" bash tools/wifi/build.sh
python3 tools/wifi/reconnect.py out/wifi/cycle.log --cycle-usb "$SERIAL"
python3 tools/wifi/reconnect.py out/wifi/cycle.log
# 从息屏且没有已有超时覆盖的状态执行
python3 tools/wifi/reconnect.py out/wifi/periodic.log --cycle-usb "$SERIAL" --periodic
```

默认用 Wi-Fi C 接口关闭 Wi-Fi，确认关闭后等 3 秒再开启。监控进程以约 100 ms 间隔查询 GetLinkedInfo，仅在内存中比较 BSSID。重连到不同接入点或网关会判为不可比。接口 up、系统报告连接、路由、网关 ICMP 及新建 TCP 连接分别计时，时间原点是启用请求。各时间为首次观测值，包含轮询和探针本身开销。TCP 套接字绑定 wlan0，连接 api.bilibili.com 解析到的第一个 IPv4 地址的 443 端口，不发送 HTTP 请求。over_8s 标记用于保留早期约 8 秒观察窗口的对照。域名解析可能命中缓存。

--periodic 模式不切换网络，临时延长亮屏超时并恢复。验证 36 个网关和 TCP 样本以及同一亮屏窗口内三个约 60 秒间隔的系统 ARP 探测事件，日志事件按时间去重。信号弱、息屏或自愈正在运行时系统可以跳过探测，缺少事件不能判为通过。两种模式均保留失败日志，需另行测试真实 AP 掉线和流媒体续播。
