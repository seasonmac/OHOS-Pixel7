# Pixel 7 视频首页封面

适用于 7.0.0.39 视频测试镜像。这里保留设备所用的 ArkTS RCP 兼容层源码快照。较早的 `../rcp` 构建目录缺少该设备已在使用的会话和跟踪接口，不能直接拿来覆盖。

- 腾讯视频 9.05.10.13075 的 GET 可携带空的 content。原来对 null 调用 Object.getPrototypeOf，在 net.http 之前抛 TypeError。只把 null 和 undefined 都作为无请求体处理。保留空字符串、二进制和 JSON。该兼容层是共享模块。
- 搜狐视频 10.1.60 的 ImageKnifePro 使用 Native RCP。Pixel 的 HTTP3 版 curl 不支持其 ARES_SOCKET_FUNCTION 选项。仅补选项会使原生 RCP 的 BoringSSL 回调收到不兼容的 OpenSSL 上下文。直接替换两条调用共用的 curl 又会导致系统 net.http 在反方向崩溃。
- 仅在搜狐的应用挂载命名空间配对两条路径。按包名和 appIdentifier 使用 appspawn 现有 individual 配置。Native RCP 和原拦截器使用 Mate X6 配套传输库。将 Pixel 的 NAPI HTTP 模块重新链接到 libcurl_shared.z.so 和 libhttp_interceptor_http.z.so，保留平台 OpenSSL 回调。没有增加 GID、设备权限或应用数据挂载，也没有修改证书验证或 HAP。
- 这个范围覆盖搜狐进程中所有使用相应库的调用。应用或系统升级后应复查调用方、证书回调和导入版本。该方案未验证自定义代理、付费内容和自定义证书。

## 在构建服务器复现

从仓库根运行。需要现有 panther 产物、Ninja 依赖以及与设备上 RCP 配套的原始 Mate X6 系统库。外部二进制由使用者自行提供，不入库。构建会检查 SHA-256 和对照链接结果。

```sh
cd ports/phone/player-covers
product=../../../.build/openharmony/out/panther
node test.mjs
python3 -B test_config.py "$product/packages/phone/system/etc/sandbox/appdata-sandbox.json"
python3 build.py "$product" "$OUT" --curl "$MATCHED_CURL"
```

OUT 指向尚不存在的目录。使用已有 GN 对象隔离链接，先要求对照产物与服务器原库逐字节一致，再检查候选的导出、导入和动态依赖。两处文件名切换及 33 个 curl 导入的版本标记是预期差异。服务器原始 libhttp.z.so 和真机原库来自不同构建。对照链接只验证服务器输入。真机单独核对版本和运行结果。

默认生成镜像用的配置。集成镜像时使用下面的文件对应关系。此脚本只生成产物，不会修改原镜像。

| 输入 | 镜像路径 |
|---|---|
| rcp.abc | /system/etc/abc/collaboration/rcp.abc |
| appdata-sandbox.json | /system/etc/sandbox/appdata-sandbox.json |
| candidate/libhttp.z.so | /system/lib64/compat/sohu/libhttp.z.so |
| 原始 MATCHED_CURL | /system/lib64/compat/sohu/libcurl_shared_http3.z.so |

## 临时验证与回退

本轮用设备上 root 专用的 `mktemp -d /data/cover-test.XXXXXXXX` 目录，将目录名传给构建参数 `--test-dir`。将配套传输库和候选 HTTP 模块分别作为目录中的 mx.so 和 libhttp.z.so，root 所有、只读，并核对摘要。仅对表中前两项做文件绑定挂载。不要将任一 so 覆盖在全局系统库上。空闲时重启 appspawn 使配置生效，桌面和应用会中断。核对搜狐进程的 /proc/PID/root 下两个目标文件的摘要及 maps 中两组 curl 和拦截器。其他五个应用的两个目标文件应保持原摘要。

回退时仅卸载与本轮来源匹配的两个文件挂载，再重启 appspawn，或随系统重启自动失效。不要将测试目录路径写入正式镜像。

## 12 月 28 日真机记录

腾讯诊断轮记录到 50 次在请求体判断处抛出的 TypeError。修正后的一轮有 49 个 GET 和 52 个 POST 返回 200，首页及下滑后的卡片有图。两轮请求集合不同。另有请求选择 HTTP/3 的兼容性限制，本次未调整协议选择。

搜狐基线出现 35 个不同图片 ID 的 1007900048。淘汰了两种会触发 TLS 上下文类型不匹配的试验方案。最终方案首次取样收到 17 个 GET 200，另有 3 次连接重置（1007900056，osErr 104）。重开后轮播和首屏电影卡片全部显示。首轮个别图片较慢，不能据此认定所有 CDN 请求成功。

最终产物摘要如下。

- rcp.abc `fba11bdd5446c2368e750ba337dae569acb8a7119041da8e955d4e4c3d7c236a`
- candidate/libhttp.z.so `11985c8975136fa92d56132d2b9810168e8e31a5b645f20d18ba95ea19baa025`
- 镜像路径版 appdata-sandbox.json `16706581b5ec1639e5e41ad1e7465c7d6df947859493fc23fca8964fecc74506`，真机测试版仅源路径不同。

同一启动周期下，记录播放器竖屏、横屏、横屏持续播放、返回竖屏四个时间点。核对应用 PID、焦点窗口、截图尺寸、音频 UID 活动状态、进程双声道非零采样以及同一解码线程的 MFC 计数。广告切换的取样不计入下表。

| 应用 | 内容 | 解码尺寸 | MFC 帧计数 |
|---|---|---|---|
| 腾讯视频 | 斗破苍穹 | 864×362 | 420 / 540 / 600 / 720 |
| 搜狐视频 | 桥 | 1060×540 | 300 / 480 / 600 / 720 |
| 优酷 | 紫色大雨花 | 1280×536 | 180 / 360 / 420 / 540 |
| 爱奇艺 | 大王别慌张 2 | 1280×640 | 420 / 540 / 660 / 780 |
| B 站 | 历史纵横谈第 228 期 | 852×480 | 180 / 360 / 480 / 600 |
| 央视频 | 新闻来了 | 864×486 | 300 / 420 / 540 / 660 |

六个进程实际看到的新版 rcp.abc 一致。只有搜狐使用私有网络库。其余五个进程的 libhttp 和 HTTP3 curl 摘要仍以 e9de3233 和 dd7767c1 开头。回归时另有 bdmap 运行库临时挂载，六个进程看到的 libruntime SHA-256 均为 `63549e3bfbca6388ed9ad41c317e74c3b5b686f99f083e561b1191fee50d8431`，该项不在此变更内。最终版无新增 Native 崩溃。爱奇艺同一进程在启动时仍记录 hdsMaterial 导出缺失的 JS 异常，部署前也有相同调用栈，未阻断此次播放。未实测扬声器听感、长时间稳定性或完整镜像重启。
