# Panther 桌面与应用切换

在 OpenHarmony 7.0 的传统 WMS、1080 × 2400 内屏、6.1.162 上验证。此目录保留单独构建的两个组件及其测试方法。产品源码补丁 0069～0075 在仓库的 patches/series 中。

## 组件

- Launcher 使用 applications/standard/launcher 的 f75dfb6 和 launcher.patch。SDK 20 需系统接口声明，使用 phone_launcher@default、release 签名构建。原预编译 HAP 的目标 API 为 10，新 HAP 为 20。核对签名证书、签名配置、权限、资源 ID 和 Ability 后，替换 system/app/com.ohos.launcher/Launcher.hap。GN 默认读取 applications/standard/hap 下的预编译件，单改源码无法更新镜像。
- RenderService 的 rs-switch.patch 作用于 codex-r143 的定制源文件副本。保留 0065 的 rs_base_render_engine 对象、既有 UI First 与合成器设置。使用原有的单字节工作进程握手。只在具备全帧损伤、无镜像、无 HDR、无特殊图层且桌面完整可见时扩展整帧录制范围。图片 ID 变化时通过完整 RGBA 比较验证复用，比较预算每帧 16 MiB。
- 0069～0070 修正 WMS 窗口显示 ID 和锁屏时的空手势。0071～0072 处理媒体库无工作项的返回值和未初始化的 KV 存储析构。0073 在只读系统未提供扩展配置时走现有回退。0074 只在未启用 SceneBoard 的默认屏使用默认显示组。0075 保留 Wi-Fi 可选 BSSID 权限检查、脱敏及强制权限错误，需要成对更新 libwifi_device_ability 和 libwifi_manager_service。
- 单独发布媒体库时，确认系统库与应用加载的 arm64 库一致。重做系统镜像还需要重签 Media_Library_Ext.hap 并更新受校验的基线。

## 复测

让已解锁的测试机停在桌面，确认 OHbili 已安装。设置 HDC_TARGET 后运行以下命令。脚本会清空合成器帧时间统计，在桌面与应用之间切换，并在本地保存日志。请勿把真机日志加入 Git。

```sh
bash bench.sh cold
bash bench.sh warm
python3 compare.py cold/fps warm/fps
```

每组 4 次往返、8 次切换。只取每次命令前读取的 /proc/uptime 起 800 毫秒内的合成记录，剔除跨窗口间隔。首帧指标包括命令分发延迟，时间起点有 10 毫秒采样精度限制。合成时间不代表屏幕内容变化或用户触摸到实际显示的延迟。另用 HiTrace 的 graphic、ace、animation 标签观察 RenderFrame、Panther serialize、Panther worker 及窗口快照。核对 RecentView 获焦和卡片点击返回应用，记录窗口 ID、进程及窗口实际显示屏。

## 最近任务

渲染线程在每次录制前重置线程本地标记。遇到可见 RecentView 时，若此次为整帧录制且无专用视频数据包，直接在当前输出缓冲区回放 SkPicture。原图像缓存的发送端和接收端均不推进。位图绑定失败仍走原传输路径。此修改没有启用 251 缓存保留协议。

2026-12-16 三轮对照使用 OHbili 前台、CREATE_RECENT_WINDOW_EVENT 事件打开最近任务，再点击居中卡片。只统计包含 RecentView 绘制的 RenderFrame 区间。桌面优化版的 11 个样本中位数 235.83 ms，最大 396.06 ms。增加本地回放后 19 个样本中位数 73.41 ms，最大 102.42 ms。卡片点击均返回 OHbili。两个版本的面板回读均存在任务缩略图黑色问题。

普通热切换以最初系统为对照，每组 8 次。首个合成帧中位数从 341.2 ms 降为 195.6 ms，帧间隔 P95 从 116.4 ms 降为 50.0 ms。首组含冷启动的 8 次切换仍有 215.9 ms 帧间隔。样本较少，动态信息流图片及缓存会影响结果。不能据此推断所有操作都能达到 60 FPS。

## 快照黑屏与延迟提交

0076-snapshot-raster.patch 对齐 RSSurfaceCaptureTaskParallel::CreateSurface 和 Run 的 GL 编译条件。Panther 启用 GL、EGLIMAGE，未编入 RS_ENABLE_UNI_RENDER 的快照回读分支。原版本创建独立 GL 目标，PixelMap 无有效输出，待执行的绘制工作堆到后续清理缓存时。调整后使用已有的 MakeRasterDirect 写入 PixelMap，沿用截图权限及特殊图层处理，保留原来的清理频率。旧任务图片需切换一次应用刷新。

2026-12-16 同一台手机使用 6.1.162，除 librender_service.z.so 外的系统组件不变。三轮对照均从 OHbili 信息流进入最近任务，点击居中卡片，返回桌面后左右滑动。使用 hitrace 的 graphic 和 animation 标签，缓冲区 16384 KiB，检查文本头部 entries-in-buffer 与 entries-written 一致。运行 `python3 trace_stats.py <trace文件> ...` 比较完成的区间，单位为毫秒。不同线程的区间可能重叠。

|指标|修复前|修复后|
|---|---:|---:|
|清理缓存次数|6|6|
|清理缓存中位耗时|462.95|0.78|
|清理缓存最大耗时|934.19|2.27|
|PostAndWait 最大耗时|903.79|116.26|
|RenderFrame P95|80.01|40.07|
|RenderFrame 样本数|391|437|

原系统两张任务 JPEG 哈希相同，OHbili 图片全黑。更新后分别打开浏览器和 OHbili 再切出，面板回读确认两张缩略图均能显示页面，点击卡片后焦点从 RecentView 返回 ohbili0。图片及原始日志仅在本机保留。

本次验证的库 SHA-256 为 `fda3948d154d7f573a652af1c2e31e7c8d4c399bed1d5ab3a73a08e25659a197`。增量链接的基线为上轮定制库 `8932365fcdbb76c9d4c0f3795c5378eb4c6eae0e108f4753a2b4ac2782e196de`，仅替换 rs_surface_capture_task_parallel.o。源码补丁不会改动私有 system.img 的已打包内容。

两张卡片均刷新后追加 4 轮。修复后合计 7 轮、975 个 RenderFrame，缓存清理 15 次，最大 2.68 ms；PostAndWait 最大 188.86 ms，RenderFrame P95 为 59.09 ms、最大 196.65 ms。未复现原有 400 ms 以上的清理停顿，仍有超帧预算的绘制，尤其是图片负载较大的切换。

## 横屏手势修复

使用 applications/standard/launcher 的 f75dfb6bf7276e942793b75e7a9081bbcd015843
和同一 OHOS 编译树生成的接口声明。构建机上分别执行

```sh
git -C applications/standard/launcher archive --format=tar.gz f75dfb6bf7276e942793b75e7a9081bbcd015843 > "$WORK/l.tgz"
tar -C out/panther/obj/interface -czf "$WORK/obj.tgz" api sdk-js/ets_component
```

将这两份归档复制到 Mac，使用本地 SDK 20、DevEco Studio 和已核验的 haptic01
系统 Launcher.hap。脚本在独立临时目录复制 SDK，合入系统 API 和两个组件声明，
使用内置 Hvigor 插件，按顺序应用 launcher.patch 和 launcher-rotation.patch，
编译 release，校验前后签名、证书、profile 和 HAP 内容。

```sh
bash performance/panther/switch/build-launcher.sh "$WORK/l.tgz" "$WORK/obj.tgz" "$WORK/before.hap"
```

首行打印的目录中 after.hap 是候选签名包。签名包摘要可能变化，复编应核对
ets/modules.abc 摘要和证书。打包脚本固定本次实测 HAP 摘要，更新前必须复核。
