# input01 的帧间隔、热切换与任务截图

同次启动 63249e33，panther 7.0.0.39、6.1.162，r2 内核与 input01 super。
使用 [DevProbe](../../tools/devprobe/README.md) 调试包，SHA-256
`a5b8253a10b974b1c2df490a8def80736db86f05c262aa42ad4dc2e05d19fa57`。
本机记录目录为 `out/p2-input01/`。未测冷启动和首个有效内容帧。

## 旋转动画

竖屏点击 (540,1469)，约 1 秒后以 [面板采集器](../../performance/panther/scroll/panel_intervals.py)
连续读取 21 次事件环。60 档使用 [cadence-device.sh](../../tools/graphics/cadence-device.sh)
相同的 mode 工具切档和退出恢复，在设备端直接采集。以 TE 核验档位，取 DECON_FRAMEDONE 相邻间隔。

|请求 Hz|TE Hz|动画回调 s|间隔数|中位 ms|P95 ms|最大 ms|超过 1.5 周期|
|---:|---:|---:|---:|---:|---:|---:|---|
|90|60.25|10.026|287|16.612|16.819|33.328|档位不符，不计|
|60|60.13|10.038|266|16.608|16.741|33.314|3/266，1.128%|

用 `python3 performance/panther/scroll/panel_intervals.py out/p2-input01/motion90.trace --hz 90`
复算。60 档使用 motion60b.trace 与 --hz 60。首次 motion60.trace 计数偏移存在两个解，
已排除。改用 shell 内建 read 读取计数后重测。90 档第 5 次读取的首条时间晚于末条，
前后两个相互重叠的快照完整覆盖该段，且满足计数上下界。未对乱序数据直接排序或插值。
两组都只覆盖动画中段，不能推断每次面板完成都有新内容。结束时面板与 RS 都恢复为 90 档，
underrun、ECC、IDMA 错误计数均为 0。高刷仍未通过。

## 热切换与任务截图

在 1080×2400 竖屏确认 Input test 位于 (540,1667)。先启动 DevProbe 并返回桌面，
用 aa dump -l 核实唯一匹配 org.panther.devprobe:entry:EntryAbility 的任务编号。
只取该任务在 /data/service/el1/public/AbilityManagerService/100/MissionInfo 下的
mission_编号.jpg 和 mission_编号_little.jpg，保存为 initial.jpg 和 initial_little.jpg。
下列命令清空 composer 统计并做四次往返。每次取图前重新核对编号。保持点击计数为一位数。
将切换后的两张图命名为 tap2.jpg 和 tap2_little.jpg，保留在本地。

```sh
cd performance/panther/switch
hdc -t "$SERIAL" shell "$(cat probe-device.sh)" > "$OUT/switch2"
grep -x DONE "$OUT/switch2" && python3 compare.py "$OUT/switch2"
python3 probe_snapshot.py "$OUT/initial" "$OUT/tap2"
```

switch2 中 8 次切换全部获焦。每次取命令前 uptime 起 800 ms 内记录，103 个合成帧，
首次合成距命令中位 276.6 ms。95 个同窗口间隔 P95 17.1 ms，最大 66.5 ms，
超过 50 ms 的有 1 个。首轮预热时启动命令报并发错误且输出缺换行，已排除。
任务截图对比使用预热前计数 0 和第二轮计数 2。用 ffprobe 核实尺寸，ffmpeg 解码 RGB，
任一通道变化超过 40 的像素在 540×1200 和 270×600 分别有 117 和 27 个，
全部位于计数数字区域。证明磁盘快照随应用内容更新。最近任务卡片实际显示、点击返回和截图延迟仍待验证。
结束后卸载了本轮安装的 DevProbe。
