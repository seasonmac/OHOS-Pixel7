# OHBili SecondaryRender 横屏裁切

2026-12-25，Pixel 7，OpenHarmony 7.0.0.39，6.1.162，optical02，启动 81ef725f。仅对 OHBili-SecondaryRender 0.1.1 做离线播放器验证。手机上的主版和二次渲染版均未替换。两者 entry.hap SHA-256 前后分别保持 09e0b1e0…7f92、7351ffbd…7009。仓库以补丁方式构建，保留相邻工程原始源码。

## 结果

PlayerView 中 XComponent 原先按容器宽度的 100% 和视频宽高比计算高度。2400 像素宽的 16∶9 视频高度为 1350，超过可见高度 270 像素。补丁读取实际容器尺寸，容器比视频宽时按高度计算宽度并居中，同时忽略无效视频尺寸。无需变动解码库或全屏控制层。

用相同无声 AVC 片源对照。包含 24 像素白边、六种背景和中央动态图，1920×1080，30 fps，24 秒，SHA-256 为 8f58b7a9c93527c2bba598f0550745e845999559874c094e95f94c718c4d9351。测试以独立包名运行原工程 PlayerView、IjkPlayer 和弹幕控件，替换启动入口与网络片源，断开网络权限。两次分别冷启动，约第 4 秒转横屏。未登录或请求线上内容。

| 项目 | 原布局 view0 | 修订布局 view1 |
|---|---:|---:|
| 竖屏首个 EGL 缓冲 | 1080×608 | 1080×608 |
| 横屏 EGL 缓冲 | 2400×1350 | 1920×1080 |
| 横屏两次检查，每条预期白边命中数 | 0/800 | 800/800 |
| 两侧预期黑边成对命中数 | 0/800 | 800/800 |
| 从第 1 到第 481 次交换的耗时 | 15.994 秒 | 16.005 秒 |
| 最后记录的播放进度 | 16.840 秒 | 17.799 秒 |
| 三次进程 RSS（KiB） | 289960、294956、294716 | 290152、294808、294592 |

两版均有 OMX.Exynos.AVC.Decoder SetSurface=0，内核 MFC H264 解码实例与中断增长，SurfaceImage 和 XComponent ID 不同，Mali-G710 使用 OES 纹理和 DMA-BUF。交换速率约 30 次/秒，不代表物理呈现帧率。RSS 为单轮采样，不能证明性能提升。

**optical02 系统横屏截图异常，后续已在 [snap02](snapshot.md) 修复。** 窗口与 DisplayRect 为 2400×1080，snapshot_display 仍输出 1080×2400，图像局部偏移。故额外用 edge.c 在测试窗口获焦时只读映射 DRM plane 48 当前线性 RGBX 缓冲，检查读前读后 FB ID 相同，只输出采样计数。面板原生方向为 1080×2400，横屏完整画面应占 y=240…2159。白边在 x=12、1067 和 y=252、2147 采样，黑边在 y=120、2280 采样。两种布局同口径复测。结论限于扫描输出缓冲，未做外部摄像验证。尚未验证主版、在线播放、音画同步、其他宽高比和 SA30。

## 复现

Mac 需要相邻 OHBili-SecondaryRender 工程和已经安装的 oh_modules，含 lib/ijkplayer.har（SHA-256 为 53372881b7d4637eb4454b54839bd5ac12441c141ed3a15e96864385b70deaa1）。使用 SDK 23 编译临时副本，保留最低兼容版本 12。完整包不设置 VIDEO_CLIP 和 IJK_CONTROL。完整包已通过原项目 tests/check_render.py 的 HAR/HAP 校验，未安装。产物在 out/p2-ijk/OHBili-SecondaryRender-fit-unsigned.hap，摘要 e4801e6c6ee1cb03b350c5bd9f091fb3b31732356e8db8119bfb5cd0b7dcdc03。

```bash
export IJK_ROOT="$PWD/../OHBili-SecondaryRender"
unset VIDEO_CLIP IJK_CONTROL IJK_LOOPBACK
export IJK_RETRY=0  # 重现早期仅修改布局的版本
bash tools/video/ohbili-build.sh
mkdir -p out/p2-ijk
export VIDEO_CLIP="$PWD/out/p2-ijk/test-edge.mp4"
bash tools/video/clip.sh "$VIDEO_CLIP" --border
IJK_CONTROL=1 bash tools/video/ohbili-build.sh
# 对照包验证并卸载后，再构建修订包
IJK_CONTROL=0 bash tools/video/ohbili-build.sh
```

两次离线测试均按 [DevProbe](../../tools/devprobe/README.md) 签名安装，检查设备无同名包后再安装。每次使用独立目录，分别设 caseName 为 view0、view1。以下命令只针对测试包。

```bash
bash tools/video/capture-ijk.sh "$serial" "out/p2-ijk/$caseName"
bash tools/video/release.sh "$serial"
hdc -t "$serial" shell bm uninstall -n org.panther.devprobe
# 两轮完成后
python3 tools/video/check_ijk.py out/p2-ijk/view{0,1}/run.log
```

原始日志与快照只存本地 out/p2-ijk/view0 和 view1。实际测试先运行修订包，再运行对照包。退出后 MFC 实例归零、video6 释放、测试包已卸载、恢复竖屏和息屏，亮度 179，自动关闭。
