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
