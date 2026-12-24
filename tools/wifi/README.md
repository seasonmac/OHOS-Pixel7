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

## 唤醒和重连分段

先按上节编译三个助手。初始状态须为已联网、息屏、USB HDC 可用。--wake 不切换 Wi-Fi，先验证一次基线，再执行五轮息屏等待 8 秒和唤醒。唤醒命令返回后立即尝试新建 TCP 连接，之后检查原网关并再次建立 TCP 连接。首次失败就退出并请求恢复息屏。时钟采用 /proc/uptime，分辨率 10 ms。SLEEP 仅表示系统电源管理状态，未验证 SoC 深睡。

```bash
python3 tools/wifi/reconnect.py wake.log --cycle-usb "$SERIAL" --wake
python3 tools/wifi/reconnect.py wake.log --wake
```

以下是独立的开关重连测试，会中断 Wi-Fi。仅在没有活跃下载、共享和通话时执行。保持同一次启动，未发生内核挂起时才直接对齐驱动时间与 uptime。驱动日志仅导出固定事件和时间，禁止将原始 dmesg 提交仓库。

```bash
python3 tools/wifi/reconnect.py cycle.log --cycle-usb "$SERIAL"
hdc -t "$SERIAL" shell "$(cat tools/wifi/radio.sh)" > radio.log
python3 tools/wifi/radio.py radio.log cycle.log
```

radio.py 提取从启用到新连接成功的片段，校验打开、停止、设置地址、重新打开、授权、DHCP REQUEST 与 ACK 的先后顺序。若使用静态地址、没有完整日志或发生多次授权，需另行分析。重复的 REQUEST、ACK 日志可能来自不同驱动观测点，不能按行数认定重传次数。

新版 radio.sh 额外保留 PFN 和 escan 时间戳。radio.py 只分析首次打开至首次停止之间的扫描，排除驱动重新打开后的短扫描。pfn_ms 的第一列是从驱动打开到首次部分结果，包含准备时间。escan_ms 的第一列是从驱动打开到 wl_run_escan。两者起止点不同。旧日志没有这些事件时仍可分析其他阶段。截断、混合或中止的扫描不能用于比较。发现 PM: suspend entry 时拒绝直接对齐两种时钟，需另选未发生内核挂起的启动。

### 持续绘制期间的网关探测

在 DevProbe 已启动并执行五分钟 Vulkan 绘制期间，使用 [联合验证步骤](../../docs/validation/vulkan-soak.md)。under-load.sh 通过已有的 out/wifi/resolve 读取 wlan0 IPv4 网关，采集 120 次 ICMP 延时，不切换网络。under_load.py 使用设备运行时间和应用 PID 将网络样本限制在实际绘制监控窗口内。脚本完成标记只表示采集结束，需单独检查 timeouts 和延时分布。该测试不覆盖 DNS、HTTPS、AP 重连或热点客户端。
