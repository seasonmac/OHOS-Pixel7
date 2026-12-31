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

## 静止画面的 TE 引脚中断

从仓库根目录执行，使用 cadence-build.sh 生成的 mode。初始档位须为 90。
先切 60 预热，避免长期静止后中断被关闭。每次切档后等一秒，再取两个约一秒的区间。

```sh
sh tools/graphics/irq.sh "$SERIAL" > out/p2-input01/irq3.log
python3 tools/graphics/irq.py out/p2-input01/irq3.log
```

|RS 与面板请求 Hz|GPIO IRQ/s|te_count/s|完成帧增量|
|---:|---:|---:|---:|
|90|60.98|60.49|0|
|60|60.10|60.10|0|
|90|60.87|60.39|0|

三组 op_hz 均为 90，DSIM hs_clock 读数 1102。force_te_on 为 0。
exynos_drm_decon.c 的 decon_request_te_irq 注册 GPIO 上升沿中断，
decon_te_irq_handler 递增 te_cnt 并通知 DRM。对照 /proc/interrupts 的 gpp0 3
exynos-crtc-0，汇总 8 个 CPU。两计数源来自同一中断，读取有时差。
irq.log、irq2.log 首轮静止太久出现中断停计，未用于计算。irq3.log 显示退出已恢复 90。
无连续应用绘制时 IRQ 仍只有约 60 Hz，单独优化应用绘制无法解决这项异常。

启动日志显示 s6e3fc3-p10 上报未知版本 0x1c，debugfs rev 为 2147483648。
pantah-stock 的 samsung/panel/panel-samsung-drv.c 对未知版本使用 PANEL_REV_LATEST。
panel-samsung-s6e3fc3-p10.c 中 change_frequency 按目标频率发 0x60 和 0xF7，
此处无版本判断。尚不能区分面板自身限制、初始化差异或信号传递问题。
保留原驱动，未尝试改写面板寄存器。下步需要同面板原厂驱动的 TE 对照或该版本面板时序资料。

## snap02 面板工作频率对照

2026-12-25，Pixel 7，OHOS 7.0.0.39，6.1.162，snap02，启动 4ea5132e。亮屏后 DRM state 显示 1080x2400x90，像素时钟 252747 kHz，面板 time_in_state 的 90 档累计时间随之增长。该计时反映驱动状态，无法证明实际刷新频率。

对照沿用原来的 90、60、90 测试。实验在中间的 60 档额外将 op_hz 从 90 切至 60，再恢复到 90。两次写入之间等待 0.5 秒并回读。只适用于 sdc-s6e3fc3-p10 且原始 op_hz 为 90 的机器。panel-samsung-drv.c 的 exynos_panel_set_op_hz 跳过同值设置。根据 panel-samsung-s6e3fc3-p10.c，实际切换会分别调用 NS60 和 HS60 命令集，然后由普通切档请求 90。没有直接发送寄存器命令，也没有强制调用 HS90 命令集。dmesg 中 240.401207 和 240.910179 秒分别记录 set op_hz at 60 和 90。

|组别|请求 Hz|GPIO IRQ/s|TE/s|
|---|---:|---:|---:|
|对照|90|59.90|60.39|
|对照|60|60.10|60.10|
|对照|90|60.00|60.00|
|实验|90|61.17|60.19|
|实验|60|60.87|59.90|
|实验|90|60.10|59.62|

所有窗口内帧完成计数不变，DSIM hs_clock 均为 1102。两组都未达到 90 Hz。工作频率往返未解决问题，不加入开机流程。尚不能确定版本 0x1c 面板是否接受 90 Hz 时序。退出后 refresh_rate 和 op_hz 均为 90，error_count_te 为 0，已恢复休眠。

以下操作会短暂切档并亮屏。测试时初始状态为休眠，结束后手动恢复。原始记录保留在 out/p2-snap/rate。

```sh
sh tools/graphics/irq.sh "$SERIAL" > control.log
sh tools/graphics/irq.sh "$SERIAL" --cycle-op > cycle.log
python3 tools/graphics/irq.py control.log cycle.log
hdc -t "$SERIAL" shell power-shell suspend
```

## bus01 切档命令与 TE 中断

Pixel 7 panther，7.0.0.39、6.1.162，启动 6ad134d8。面板 sdc-s6e3fc3-p10，驱动版本枚举 2147483648（PANEL_REV_LATEST），op_hz 90，DSIM 时钟读数 1102。沿用 mode 工具，经 RenderService 切档，未直接读写面板寄存器。使用独立 tracefs 实例记录驱动发送、命令队列和 IRQ，另从控制器事件环核对命令编号。

| 组 | 请求顺序 Hz | 各档切换后 GPIO IRQ 实测 Hz | 两次 90 档相邻 IRQ 间隔中位数 μs | 后续静态 90 / 60 / 90 档 IRQ Hz |
|---|---|---|---|---|
| d | 60、90、60、90 | 60.25、60.19、60.20、60.30 | 16605、16588.5 | 60.39 / 60.29 / 59.81 |
| e | 60、90、60、90 | 60.25、60.20、60.23、60.19 | 16600、16616 | 59.90 / 60.39 / 59.42 |

8 次切档均匹配驱动命令顺序和 DSIM 编号。60 档参数为 60 00，90 档为 60 08，随后均有 F7 0F 和最后一包的刷新标志。队列头计数依次为 1、2、3、4。末包记录之后 4–307 μs 内均有 DSIM 中断。4 次 90 档切换后共 114 个 GPIO 间隔，范围 15990–16918 μs，没有出现稳定的 11.11 ms 周期。**90 Hz 未通过**。观察范围内未发现命令选择错误或未进入 DSIM 的情况，无法证明面板采纳了该参数。

核对服务器 pantah-stock/private/google-modules/display/samsung 下的驱动。panel/panel-samsung-s6e3fc3-p10.c 的 change_frequency 选择参数，panel/panel-samsung-drv.c 在调用主机传输前记录 dsi_tx。exynos_drm_dsim.c 的 dsim_write_data_locked 创建包后记录 DSIM_COMMAND，函数返回前记录 pending 计数。dsim_cmd_flush_locked 另行等待 FIFO 清空并关闭 packetgo。上述队列数字和中断均不能证明清空成功或面板应答。dmesg 未见 FIFO 等待失败，TE 和 unknown 错误计数始终为 0。下一步需要在同一块屏上获得原厂系统的 TE 或独立光学对照，或取得该版本面板的模式读回定义。暂不猜测寄存器值，不将 90 档标为可用高刷。

### 复测

使用匹配的 mode 工具，初始息屏、90 档。每轮自动恢复 90 档与息屏。本机 out/p2-panel/d.log、e.log 及同名 JSON 为完整数据，a 至 c 是逐步增加事件的试采，不计入统计。只有命令、队列、IRQ、计数窗口和清理检查齐全才生成完整结果，查看 high_refresh 判断是否达到目标频率。退出后复核实例数及全局 tracing_on 都为 0，HDC 正常，Wi-Fi up。

```sh
sh tools/graphics/cadence-build.sh
sh tools/graphics/irq.sh "$SERIAL" --trace-panel > panel.log
python3 tools/graphics/panel_trace.py panel.log
```

## hdr01 原厂模块与完整 HS90 对照

2026-12-25，Pixel 7 panther，OHOS 7.0.0.39，6.1.162-android14-11-panther-ohos61。**90 Hz 未通过**。没有把切档实验设为开机默认。未在本机启动原厂 Android，本节对照使用原厂镜像中的实际模块、Google 源码及 OHOS 运行轨迹。

### 驱动来源

从 baselines/phone162.sha256 锁定的 Android 17 CP3A.261005.002.A1 vendor_kernel_boot.img（d41fc28a…）提取模块。三个模块的 GNU Build ID 均与真机 /sys/module 下对应值一致，详见 out/p2-p10/build-id.log。

| 模块 | Build ID |
|---|---|
| panel-samsung-s6e3fc3-p10 | cd69533a1a8bff31887a8695e3c617efe07ff680 |
| panel-samsung-drv | 4044fd5f0bb931e91122a9b982a93ba8446ab8f3 |
| exynos-drm | 5eb216dd258ed33c63c86d23d7deaa8a0f316da2 |

参考 baselines/pantah-kernel.xml 中 Google display/samsung 的 5a7677a080329e38b6cdd4c174bfc97c0fb3c627，服务器 Git HEAD 一致。该源码来自 Android 16 分支。为避免跨版本假设，直接按 Android 17 模块的 ELF 符号、重定位及版本掩码解析命令表。启动加载器读到产品 ID 0x0000f00a，面板扩展值 0af0000c，DB 字节 f0 按 P10 公式得 0x1c。启动加载器与内核均使用 0x80000000（LATEST）。这些值无法独立证明屏幕来源或实际能力。

### 真机时序

- 两次从 Off 唤醒均按顺序匹配原厂 26 条初始化命令。11 到 35 间隔分别为 121.702、120.737 ms，满足 120 ms。随后发出 F0 解锁、60 08、F7 0F、F0 上锁，最后点亮 29。TE 为 60.21、60.20 Hz。
- 原 op_hz 对照在 60 档恢复 90，驱动选择 HS60。本轮先在 60 档进入 NS60，再请求显示模式 90，等待 refresh_rate 更新后立即恢复 op_hz 90，确保走 HS90。第一次试采 hs1 发现 RS 返回成功早于实际切档，已改为限时等待，不计入结果。
- 三次均依次匹配 4 条 60 档短命令、23 条 NS60、4 条 90 档短命令、23 条 HS90。每次 HS90 末包后均取 120 个 GPIO TE 间隔，分别为 60.22、60.21、60.21 Hz，中位数 16.6045、16.6040、16.6050 ms。跟踪无覆盖。发送事件只能证明主机提交的内容，无法证明面板接收或执行。
- hs4 追加四次前台桌面往返滑动。每次取手势开始后 550–1250 ms 的硬件事件。TE 165 个间隔中位数 16.606 ms，P95 16.788 ms。DECON 完成 163 个间隔中位数 16.606 ms，P95 16.795 ms，按实测周期 1.5 倍计长帧 3/163。显示 underrun、ECC、IDMA 错误计数均为 0。不能归因为仅静态画面降频。

### 异常与恢复

首次启动 e9782723 的独立 debugfs DCS 查询没有返回有效数据。持久化日志记录连续 dsim_read_data 超时，随后的 60 档请求出现 packet header FIFO 等待超时、命令写失败 -110、DPP0 在 DECON0 死锁、APC Watchdog 自动重启。该读取途径不再使用。没有证据说明正常切档也发生同样的超时。设备恢复到启动 23855815-64f8-41f9-b707-f2723b8a2554 后清理临时文件，HS90 实验均在此启动中完成。结束核实 90/90、Off、HDC、桌面、RenderService 在线，独立跟踪实例已清理。未刷写分区或清除用户数据。

### 复测

仅限已获准短时切档的 panther 测试机，初始 90/90、息屏。沿用 cadence-build.sh 的 mode 与 SDK 23，准备原厂 vendor_kernel_boot.img 和 lz4。脚本不向面板寄存器发起读取。验证输出中的 high_refresh 为 false 即未达标。

```bash
d=out/p2-p10-retest
mkdir "$d"
python3 tools/graphics/panel_factory.py "$image" "$serial" "$d/verified.ko"
hdc -t "$serial" shell "$(cat tools/graphics/panel-device.sh tools/graphics/panel-wake.sh)" >"$d/wake.log"
sh tools/graphics/irq.sh "$serial" --hs90-motion >"$d/hs.log"
python3 -m tools.graphics.panel_stock "$d/verified.ko" "$d/wake.log" "$d/hs.log"
```

本机 out/p2-p10 下 wake1、wake2、hs2–hs4 的 .log 及 12、23、24 的 .json 对应上述数据。异常日志 read1.log、pstore.log。下一步需要同机 Android 实际高刷记录或已确认支持 90 Hz 的同型号屏幕作交叉对照。不能由命令表相同推断两套系统的所有时钟、供电和传输时序相同。
