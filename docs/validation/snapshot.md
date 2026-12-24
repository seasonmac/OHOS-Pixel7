# 内屏旋转与全屏截图

2026-12-25，Pixel 7，OpenHarmony 7.0.0.39，6.1.162。使用 [OHBili 离线二次渲染测试](ohbili-fit.md) 的修订版测试包和同一段带白边的无声视频。只在测试窗口获焦时截图。原始快照、日志和镜像保留在本地 out/p2-snap。

## 定位

optical02 启动 81ef725f。横屏稳定后，snapshot_display 报告显示尺寸 2400×1080，默认输出却为 1080×2400，指定 -w 2400 -h 1080 失败。hidumper -s RenderService -a RSTree 显示逻辑节点 Bounds[-660 660 2400 1080]、Rotation[-90]、screenRotation=0、nodeRotation=1。渲染服务 CreatePixelMapByDisplayNode 日志为 size[1080, 2400]、rot[0]、corr[0]。面板实际输出通过边界检查。

节点矩阵已经把横屏内容映射到物理屏幕，截图再次扣减节点坐标导致偏移。全屏截图保留原生缓冲大小，跳过这次平移，再用节点方向补正回读图像。仅作用于编号 0、无屏幕校正、屏幕旋转字段为零、未指定裁剪矩形的旋转显示节点。保留原有图层过滤与窗口截图逻辑。

snap01 启动 daf8e1d9。out/p2-snap/run2 两次横屏扫描输出均正常，截图尺寸仍错误。原因是 CreateResources 在创建 SDR PixelMap 后才对 screenId_ 赋值。修订版直接读取已判空的父节点 GetScreenId()。

## 构建与回归

渲染服务由 ports/phone/rs/rs_surface_capture_task_parallel.cpp.patch 接入原构建。此次在服务器 out/panther 下独立目录从原始源码应用补丁，只重新编译该翻译单元，复用 rsOwner.Hdm4lPrl/rs 其余目标文件链接。两版均以 optical02 为输入，仅替换 system 内的 librender_service.z.so。保持 A 槽，不清除用户数据。

```bash
export PATH="/usr/local/opt/e2fsprogs/sbin:$PATH"
python3 scripts/snapshot_incremental.py out/p1-als/optical02 out/p1-rs/stock/lp.bin out/p1-kernel/link02 out/p2-snap out/p2-snap/snap02
# 安装测试包后，每轮使用新目录
bash tools/video/capture-ijk.sh "$serial" out/p2-snap/run3
python3 tools/video/check_snapshot.py out/p2-snap/run3
bash tools/video/release.sh "$serial"
```

检查播放进度、硬解和实际扫描输出后，再核对每次截图的显示尺寸、返回尺寸与 JPEG 解码尺寸。横屏左右边界在 x=252 和 2147，上下边界在 y=12 和 1067，两侧黑边在 x=120 和 2280。每项 800 个样本，至少 760 个满足白色各通道不低于 220 或黑色各通道不高于 30。

## snap02 真机结果

服务器 rsSnap.5pGEXOGM，渲染库 SHA-256 为 9ec332279e63d59a25d854e551464a04afe81ae38a307ac10f6f47f02b2127fc，super.img 为 83aeffa3b75e884e9fd3a4f3bfe613f3516d0dc34e7506e4431706cecef9d49a。刷写记录在 flash-snap02.log。

首次启动 22e46bf5，库摘要与构建结果一致。run3 中竖屏 1080×2400，横屏两张 2400×1080，渲染服务 rot 从 0 变为 1。两次横屏各四条白边和成对黑边均为 800/800，DRM 扫描输出计数也全部为 800/800。显式指定 -w 2400 -h 1080 另测一次成功，未单独分析这张图的像素。MFC 中断计数 201、367、525，最后一次记录播放位置 17912 ms，退出时编解码实例归零。

同一镜像再次重启，启动 4ea5132e。A 槽 system、vendor、init_boot、两个 DLKM 及 LP 元数据回读与预期一致。run4 的截图尺寸及两次边界采样与 run3 一致，MFC 中断为 197、363、531，最后一次记录播放位置 17933 ms。回读分区与本轮播放重叠，数据不用于性能对比。

卸载视频测试包后安装 [旋转回归](rotation01.md) 使用的 DevProbe（SHA-256 前缀 5f300cc7），执行以下命令，日志保留在 out/p2-snap/rotation.log。

```bash
hdc -t "$serial" shell "CHECK_SCREENSHOT=1
$(cat tools/graphics/rotation-device.sh)" > out/p2-snap/rotation.log
python3 tools/graphics/rotation.py out/p2-snap/rotation.log
```

方向 1、2、3、0 分别返回 2400×1080、1080×2400、2400×1080、1080×2400。返回桌面再切回测试应用，进程保持 2586，5 次点击和 10 次 WebGL/WebGL2 恢复回读通过。卸载测试包后已恢复竖屏和休眠。四向脚本仅验证截图尺寸，白边与黑边的像素验证限于方向 1。尚未验证 HDR、局部裁剪、多屏以及旋转动画中途截图。
