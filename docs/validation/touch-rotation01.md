# 多触点输入和自动方向模式

2026-12-25，Pixel 7 panther、OpenHarmony 7.0.0.39、内核 6.1.162，
rotation01，启动 f02efe23。未改写系统镜像或全局旋转设置。
[DevProbe](../../tools/devprobe/README.md) API 23 调试包 SHA-256
为 52189f8dcc8f0327f261ae9eef7ea4f11b67859690f9478a6fa4cd215b46cd96。
本机证据目录 out/p1-touch。两次自动化手势测试使用系统 uinput 软件注入。

## 设备和手势

caps.log 记录 SPI 10d10000 下 fts_ts 的 ABS_MT_SLOT 0 至 9，TRACKING_ID 0 至
65535，X 0 至 1079，Y 0 至 2399。探针仅查询能力，不读取输入事件。
irq.log 中 AWAKE、SLEEP、AWAKE 三个状态的 fts_irq 分别为 1、0、1。
只验证驱动申报能力和中断开关，未验证实体面板十指识别。

每组各三次。以 280→680 和 680→280 像素间距验证双指手势，以三个触点
同步向上移动 700 像素验证垂直滑动。VPR 为 3。记录触点 ID 生命周期、
手势识别回调和位移，容许相对误差 10%。

|场景|放大倍数|缩小倍数|三指上滑位移 vp|通过|
|---|---|---|---|---|
|multi.log|2.429、2.429、2.420|0.412、0.412、0.412|−233.3、−232.2、−233.3|9/9|
|息屏唤醒后重新启动应用，wake.log|2.429、2.417、2.423|0.412、0.418、0.415|−232.8、−233.3、−233.3|9/9|

## 重力和窗口方向

显示服务所在的 foundation 已订阅 GRAVITY 257，周期 200 ms。DevProbe
另以 100 ms 订阅。auto.log 和 autoend.log 记录静置时收到 367 个有效样本，
无无效时间戳或越界模长。auto-full.log 记录独立测试从强制横屏
Orientation 2、Rotation 1 切到 AUTO_ROTATION 5，实际为 Rotation 0，
窗口从 2400×1080 恢复至 1080×2400。重力分量约为 (0.37, 6.63, 7.22) m/s²，
与当前竖向放置一致。切回固定竖屏后退订，47 个有效样本，异常 0。
三次通道数为 1、2、1。此项无法排除默认竖屏回退，实际转动机身仍待验证。

rotation.log 中四向切换和桌面往返 5/5 点击成功，原上下文 WebGL 1 和 2
恢复读回 10/10。debug.log 记录源码断点命中、恢复 tap=1 和两条转发清理。
已卸载本次测试包，恢复息屏，GRAVITY 通道为 1。

## 复测

在仓库根目录按 DevProbe 文档安装同版测试包，确认仅本次安装的应用使用
该包名。保持竖向，VPR 3。OUT 指向本地测试目录。

```sh
sh tools/touch/caps.sh "$SERIAL"
hdc -t "$SERIAL" shell "$(cat tools/touch/multi-device.sh)" > "$OUT/multi.log"
python3 tools/touch/check.py "$OUT/multi.log"
hdc -t "$SERIAL" shell "$(cat tools/touch/auto-device.sh)" > "$OUT/auto-full.log"
python3 tools/touch/check.py --auto "$OUT/auto-full.log"
```

手工验收时不注入事件。在 Touch pad 页点 Auto rotate，垂直握持手机，
分别向两侧转动并回正，每个方向停至少 3 秒，观察重力主轴变化、显示方向
和应用宽高是否同步。随后在测试区做双指缩放、三指滑动，核对屏显和日志。
点 Portrait 停止采样，点 Done 返回。未进行该操作前保留未测状态。
