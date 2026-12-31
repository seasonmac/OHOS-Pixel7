# Pixel 7 视频镜像增量构建和重启验证

适用已安装六款应用的 panther 开发机和 7.0.0.39 视频镜像。回退包中 system.img 的 SHA-256 以 a702d722 开头。本次替换四个文件，新增两个私有库和两层目录。保留原应用、内核、SELinux 策略和系统全局 HTTP 库。配套传输库由本地持有者提供，未收录二进制、安装包或设备信息。延续已解锁的开发机环境，基线 HAP 验证策略有既有局限，仅供隔离开发机测试，不用于生产。

## 构建

在 Linux 仓库根目录执行。BASE 指向已验证的完整回退镜像目录，LP 指向同一设备的 405504 字节 LP 元数据。CURL 指向搜狐所需的匹配传输库。HTTP_PRODUCT 和 SPAWN_PRODUCT 分别指向各自的 out/panther 目录，两个构建的原始链接输入不同。输出目录 WORK 为新建的绝对路径，使用私有权限。脚本只写工作目录，不操作设备。

```sh
set -eu
umask 077
node ports/phone/player-covers/test.mjs
python3 -B ports/phone/player-covers/test_config.py "$HTTP_PRODUCT/packages/phone/system/etc/sandbox/appdata-sandbox.json"
python3 -B ports/phone/player-covers/build.py "$HTTP_PRODUCT" "$WORK/cover-image" --curl "$CURL"
cc -Wall -Werror -Wextra ports/phone/player-start/test_launch.c -o "$WORK/check-launch"
(cd "$WORK" && ./check-launch)
python3 -B ports/phone/player-start/build.py "$SPAWN_PRODUCT" "$WORK/spawn"
g++ -std=c++17 -Wall -Wextra -Werror -fsanitize=address,undefined tests/video_mfc_drain.cpp -o "$WORK/check-drain"
"$WORK/check-drain"
OHOS_ROOT=$(cd "$SPAWN_PRODUCT/../.." && pwd)
python3 tools/video/fcodec_build.py "$OHOS_ROOT" "$WORK/codec" --sdk "$OHOS_ROOT/prebuilts/ohos-sdk/linux/26.0.0/native"
python3 -B scripts/video_rollup.py "$BASE" "$LP" "$WORK/cover-image" "$WORK/spawn" "$CURL" "$WORK/codec/libfcodec.z.so" "$WORK/images"
(cd "$WORK/images" && sha256sum -c SHA256SUMS)
```

[输入清单](../../baselines/video-rollup.json) 锁定本轮实际文件。appspawn 和 FCodec 构建可能包含源码路径，构建目录改变会导致摘要变化。不同环境应先复核源码、原库对照、ABI 和新产物，再单独审核清单更新。封装程序拒绝不匹配的文件。构建采用 [启动提频](../../ports/phone/player-start/README.md) 和 [首页封面](../../ports/phone/player-covers/README.md) 的正式系统路径，不能传入测试目录。

## 镜像与部署

- 对照刷前回读，核实 LP、四个逻辑分区和六个启动相关分区。原始完整目录留作回退。在副本上用 debugfs 写入，比较 5257 个系统条目的内容、链接、权限、属主和安全标签。对 system、vendor 运行只读 e2fsck，并按原布局回读稀疏 super 的四个分区。
- system.img 的 SHA-256 为 `eb1058cd74ddd300a77bfb38d6f64e5e5436af1aaf71f458d103af3a1a6ce851`。
- super.img 的 SHA-256 为 `38645f5d26583a0ee0bac35c40ffd340ab31102269b68627a7ad4e2fb2cdd744`。
- 仅写入已确认的 panther A 槽设备的 super，未重置槽位、刷写启动分区、擦除数据或改变锁状态。回退时需核对同一设备、分区、槽位和配套启动镜像，使用保留的原版 super，禁止切至不可用的 B 槽。
- 刷后和同镜像普通重启后系统均进入桌面，启动 ID 各不相同。两次回读均仅 system_a 相对刷前变化。143 个内核模块名称及安装包集合不变，6 个 HAP 和 1 个 HSP 与归档摘要一致。未使用临时测试挂载或重启 appspawn。保留系统正常的 ICU 数据挂载。

## 回归发现的动态分辨率问题

第一版仍使用原镜像的 FCodec。在爱奇艺同一集的两次独立启动中，自动清晰度由 896×448 升到 1280×640 时，内核记录 NALQ 的 res change，随后 ReceiveFrame 返回 I/O error。解码计数分别停在 840 和 1020，拖动进度后画面可以恢复，但当时没有硬解实例。不能用切换前的短时横屏成功证明连续播放。

对照 GS201 驱动的 mfc_media.h、mfc_data_struct.h、mfc_dec_v4l2.c 及 mfc_core_isr.c，固件在旧尺寸帧排空后会返回空的 CAPTURE 缓冲区。新适配仅在驱动的 MFC51_VIDEO_CHECK_STATE 明确返回 DEC_RES_DETECT 时重建输出队列，保留输入队列和待匹配时间戳。正常 EOS 和其他解码错误仍分别处理。改动覆盖使用同一 MFC 适配器的应用。没有修改内核。独立试验时同一线程从 660 帧切换分辨率，持续输出到 2100 帧。未将这次临时加载算入正式镜像回归。

## 最终镜像回归方法

第二次启动后从桌面图标发起冷启动，记录主进程、首页界面树和截图。首页判定以主推荐区域有可辨识的海报或视频封面为准。播放判定使用节目内容，排除开屏和贴片广告。依次采集竖屏、进入全屏、继续横屏、返回竖屏。检查同一 PID、窗口、解码线程、递增帧数、截图方向、音频 UID 和双声道非零数据。没有人工听音或测量音画同步。

- 爱奇艺自动从 896×448 切到 1280×640。格式变更前后解码线程一致，记录到第 2280 帧。未遇到第一版的停帧。该项实测覆盖本集的 H.264 升档，未覆盖全部视频编码和降档组合。
- 搜狐的 HTTP 和 HTTP3 curl 由进程内的两条只读挂载提供，来源均为 system_a 下的 compat/sohu 目录。全局原库保持不变。腾讯、搜狐的首页轮播和推荐列表均有图。没有清空应用缓存，未逐一检查所有 CDN 资源。

| 应用 | 节目 | MFC 可见尺寸 | 四次硬解帧数 |
|---|---|---|---|
| 爱奇艺 | 大王别慌张 2 | 1280×640 | 1680 → 1860 → 1980 → 2100 |
| 优酷 | 紫色大丽花 | 1280×536 | 180 → 300 → 420 → 540 |
| 搜狐视频 | 桥 | 1060×540 | 240 → 360 → 480 → 600 |
| 腾讯视频 | 斗破苍穹 | 864×362 | 300 → 420 → 540 → 660 |
| 哔哩哔哩 | 历史纵横谈第 234 期 | 852×480 | 180 → 360 → 480 → 600 |
| 央视频 | 光影赴约节目片段 | 864×486 | 360 → 480 → 600 → 720 |

同一启动周期内六个播放器都看到新的 rcp.abc 和原版 libruntime。只有搜狐使用两份私有 HTTP 库。退出播放器后 MFC 实例归零。验证限于普通点播和上述场景，未覆盖付费片源、长时间播放、断电冷启动或整机所有系统服务。

## 自动化检查

发布目录的 Python 单测在 Mac 上运行 382 项，355 项通过、27 项跳过。Linux 服务器运行 382 项，354 项通过、28 项跳过，另通过七个 shell 测试及 47 个启动采集模拟用例。Linux 的旧音频测试 test_stop_guard 从标准输入编译的 C++ 片段在 GCC 下缺少 initializer_list。仅对测试环境中的标准输入编译补入该头文件后重跑，未改系统音频代码。另在 Linux 上单独运行启动调频、封面配置、RCP 以及启用 ASan 和 UBSan 的 MFC 输出队列测试。

本次启动期间的系统服务采样覆盖上一版重启记录中的服务名。与刷机前已运行数小时的即时列表相比，UriPermissionMgr 和 CertManagerService 未出现在本次采样中，上一版对应重启记录也未列出这两项。仅凭动态服务列表不能判定服务功能异常，未对这两个服务做专项验收。爱奇艺启动时仍有既有的 hdsMaterial 导出缺失 JS 异常，原进程继续播放。最终回归未发现新 Native 崩溃文件。

## 启动复测

桌面首次点击前取设备时间，到主线程提交 ArkUI 首帧，爱奇艺约 2.71 s，优酷约 2.70 s，包含点击命令和桌面分发开销。下方进程冷启动对照使用同一份 bench.sh 和 measure.py，以 aa start 为起点，保留用户数据和缓存。首组复测受到自动锁屏干扰，爱奇艺第 3 轮和优酷第 4 轮末帧为锁屏，整组排除。临时延长亮屏后重测，结束时恢复设备默认超时。首帧不代表广告结束、首页完全显示或已可交互。

| 应用 | 优化前中位数 | 最终镜像五轮首帧耗时，单位 ms | 最终中位数 | 降幅 |
|---|---:|---|---:|---:|
| 爱奇艺 | 3245 ms | 1919、1507、1479、1511、1563 | 1511 ms | 53.4% |
| 优酷 | 3276 ms | 1751、1931、1811、1797、1674 | 1797 ms | 45.1% |

基线来自 [上轮计时](../../ports/phone/player-start/timings.csv) 的 A 组。十轮均有完整的首帧和页面回调，提频持续 2499 至 2502 ms，最终下限回到 421 MHz。爱奇艺在首次播放回归时首页推荐均有图，连续冷启动时部分下方卡片出现占位图，下拉刷新后可见区域海报恢复。尚未确定是内容源、缓存还是传输问题，不将其计为所有封面始终可用。
