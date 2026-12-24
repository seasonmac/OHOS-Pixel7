# snap02 的 Wi-Fi 唤醒与开关重连

2026-12-25，Pixel 7，OpenHarmony 7.0.0.39，6.1.162，snap02，启动 4ea5132e。USB HDC，本机记录位于 out/p1-snap-wifi。按 [Wi-Fi 探针说明](../../tools/wifi/README.md#唤醒和重连分段) 构建，链接输入取自本机系统 libwifi_sdk.z.so，SHA-256 前缀 47173530。只做域名解析和经 wlan0 到 api.bilibili.com 的 TCP 443 握手，未发送 HTTP 请求。未修改系统、网络配置或地址策略。

## 保持 Wi-Fi 开启

wake1.log 先探测网关再建立连接，五次从唤醒命令发起到 TCP 成功为 620、610、550、600、590 ms。为减少串行探测干扰，在最终脚本中将第一次 TCP 握手移到网关探测前。wake2.log 每轮等待 8 秒后确认 SLEEP，唤醒后两次 TCP 连接和网关应答均成功，最后确认 AWAKE，再恢复 SLEEP。Wi-Fi 服务 PID 始终为 909。下面各列是相对唤醒请求的累计时间，单位 ms。

|轮次|唤醒命令返回|首次 TCP 成功|网关应答|第二次 TCP 成功|
|---|---:|---:|---:|---:|
|1|460|520|590|650|
|2|430|500|580|640|
|3|420|570|660|730|
|4|460|520|600|670|
|5|470|540|620|690|

首次连接成功中位数 520 ms。首次 TCP 探针在唤醒命令返回后才启动，耗时含进程启动、可能命中缓存的 DNS、握手与输出，不能解释为链路中断时间。未验证深睡。

## 关闭再开启 Wi-Fi

cycle1 至 cycle6，先做三轮息屏，再做三轮亮屏。各轮保持同一 AP 和网关，基线和重连后新建 TCP 均成功。启用前已确认 Wi-Fi 关闭并等待 3 秒。用 radio-final.log 和各轮日志复算，结果在 phases.log。表中除最后一列为启用请求至 TCP 成功的总时长，其余列为独立阶段耗时，单位 ms。

|轮次|状态|首次打开至停止|停止到重开|重开至授权|首个 REQUEST 至首个 ACK|总耗时|
|---|---|---:|---:|---:|---:|---:|
|1|息屏|3751|351|684|62|5640|
|2|息屏|3732|338|694|1806|7210|
|3|息屏|3710|356|647|1808|7220|
|4|亮屏|3678|356|667|33|5450|
|5|亮屏|3734|391|725|60|5580|
|6|亮屏|3708|369|715|32|5570|

六轮均只有一次停止、设置地址、重开。第 2、3 轮的 REQUEST 记录分别跨 813、816 ms，首个 ACK 较其他轮晚约 1.75 秒。无法从驱动日志判断延迟发生在终端、空口还是 DHCP 服务端。轮数少且顺序固定，不能归因于息屏。每轮还有 3.68–3.75 秒位于首次打开和设置地址前的停止之间，需进一步对齐扫描完成、选网和发起连接时间。

StaStateMachine::SetMacToHal 每次连接都会调用 SetConnectMacAddr，mac1 至 mac6 的过滤日志用于核对连接流程。此次未复现 [之前的二次重开](development-1224.md#p1-更新镜像后的-wi-fi-重连)，不能认定慢恢复已修复。结束时 wlan0 为 up，已恢复息屏。尚未验证 AP 主动掉线、持续流媒体恢复或热点客户端。

## fence01 扫描与 DHCP 分段

2026-12-25，panther，OpenHarmony 7.0.0.39，6.1.162，bde5e630。Wi-Fi 服务 PID 925，bcmdhd4389，libwifi_scan_ability.z.so 与服务器 panther 构建一致，摘要前缀 0fff682b7e0d。按上文进行六轮开关，前三轮保持原息屏状态，后三轮每轮开始前 power-shell wakeup 并在前后核对 AWAKE。每轮都恢复原 AP、网关及新建 TCP 连接，只有一次设置地址和重新打开。结束时 wlan0 为 up，恢复 SLEEP。原始记录位于 out/p1-fence-wifi。

|轮次|首次打开至首次停止 ms|首次扫描完成至停止 ms|首个 DHCP REQUEST 至 ACK ms|启用至 TCP 成功 ms|
|---|---:|---:|---:|---:|
|息屏 1|3701|80|30|5500|
|息屏 2|3702|86|24|5600|
|息屏 3|3635|64|25|5440|
|亮屏 4|3648|88|52|5480|
|亮屏 5|3637|110|31|5470|
|亮屏 6|3669|112|1870|7290|

息屏时，驱动打开至首个 WLC_E_PFN_PARTIAL_RESULT 为 1275–1319 ms，部分结果跨度 359–410 ms，最后一次部分结果到 WLC_E_PFN_SCAN_COMPLETE 仍有 1878–1943 ms。部分结果可能属于其他网络，不能据此判定原 AP 何时可用。第三轮服务日志中 ScanRequest 到 AutoConnect 约 2385 ms，随后 8 ms 出现 SetMacToHal。服务使用墙钟，未与内核时间直接相减。

亮屏时，打开至 wl_run_escan 为 1288–1333 ms，随后 2226–2238 ms 出现 SCAN COMPLETE。第 5、6 轮重新打开后还有短扫描，不计入首次扫描。第 6 轮慢恢复主要增加在 DHCP 阶段，REQUEST 记录跨度 512 ms，不能从这些记录确定丢包位置。亮屏同样可能出现慢恢复。

在仓库根目录复算，需用同一启动的日志。

```bash
d=out/p1-fence-wifi
python3 tools/wifi/radio.py "$d/radio6.log" "$d"/cycle{1..6}.log
python3 -m unittest discover -s tests -p 'test_wifi*.py'
```

当前系统 ScanService::CheckNeedFastScan 仅对手表和电视启用历史频率策略，息屏 BeginPnoScan 使用另一条路径。单独用 Shell 调用 AdvanceScan 进行当前频率对照，返回 -128，服务报 VerifyGetScanInfosPermission 拒绝，未修改授权或扫描策略。后续应在系统扫描服务中对照首次自动选网使用历史可用频点、未命中立即恢复全频扫描的效果，验证 AP 换信道和无历史记录的情况。当前未验证加速收益或 AP 断开时的持续视频恢复。

## 首次历史频率扫描候选

服务器已验证 ARM64 编译，未部署。实际扫描服务由 wifi_scan_service 静态库链接到 libwifi_manager_service.z.so。真机 const.product.devicetype 为 default，候选用 ohos.boot.hardware 匹配 panther。仅当 Wi-Fi 打开后主接口亮屏、未连接、扫描策略允许且没有隐藏网络时，尝试已有的 GetSavedNetworkFreq。存在 1 至 4 个当前允许的历史频率才发起这次扫描。记录频点来自已保存网络，不一定是上次连接的 AP。

这次操作消耗原有的一次性快速扫描标记。没有历史、频点过多、存在隐藏网络或提交失败时走原有路径。排队成功后将下次系统计时器设为 1 秒，防止选网失败通知缺失时继续等一个常规扫描周期。连接状态改变时沿用 StopSystemScan 取消定时器。下一次扫描仍受系统扫描控制约束，不能保证恰好一秒获得结果。未变更 PNO、应用请求、DHCP、MAC 地址策略或权限。

### 编译与回归

[构建脚本](../../ports/phone/wifi/build.sh) 从构建机 out/panther 执行，参数为 [0077 补丁](../../patches/0077-panther-wifi-history.patch) 的绝对路径。使用原构建树及原 Ninja 规则，仅在独立目录编译和链接。补丁暂未加入默认 patches/series。原版对照必须使用原始源文件路径，复制到新路径会改变 LLVM bitcode 和最终库。候选从临时目录构建，摘要仅用于本次产物。

- 构建目录 history.JXyMzxFu，补丁 SHA-256 为 99ce18e27da22f83d773d368c547e3860ffe8e63427ad30aa3c6c5924e667ddd。
- 原版对象、归档及最终库逐字节一致。原版动态库与真机 SHA-256 均为 6b8be89442af7dbd7be93484d3ba2167ce5ec3f99f9c211d5bbcfa60aca7fd9f。
- 候选 SHA-256 为 46282208d02d318e4f11b6b9070ece7a74c78145d9b088d0356eb129cde1d44b。528 个已定义动态符号的名称、类别以及 NEEDED 和 SONAME 清单均与原版一致。
- 在仓库根目录执行 `python3 -m unittest discover -s tests -p 'test_wifi_history.py'`。测试从补丁提取决策函数和调度分支，使用模拟状态执行。仅覆盖调用选择和设置的间隔，未验证真实定时器和射频行为。

上机需确认服务实际映射候选、Panther history scan queued 出现、首扫频率限制生效，并对照上表测量重连。额外测试原 AP 换信道、隐藏网络和空历史回退，检查重复扫描与唤醒。完成验证前不计入真机修复。
