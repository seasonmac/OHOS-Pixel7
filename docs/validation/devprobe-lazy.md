# DevProbe 首页延迟创建 WebView

2026-12-25，Pixel 7，OpenHarmony 7.0.0.39，6.1.162，bus01，启动 6ad134d8。默认首页只在首次点 WebGL 时导入 @ohos.web.webview 并构造控制器。同一页面内再次打开复用控制器。加载期间屏蔽重复请求和启动旋转动画，异常后可重试。修改仅作用于开发测试 HAP。

## 测量方法

本机记录放在 out/p2-lazy。base 是 a4b34c2 的原版，lazy 是优化版。以相同 SDK 23 离线构建并使用调试证书签名。两个签名 HAP 的 SHA-256 分别为 52ce6a5766f0370f1144586779567e751ecc2f25c978a983c3997e26bf1b4bf6 和 35476987c47359181fa0ae3e93ef71222e9e2ee9607160017f7e0aba4ef97f5f。

按原版、优化版、优化版、原版顺序，各组五次强制停止后启动、回桌面和热切换。未清空系统缓存。每轮核对进程、窗口、焦点、亮度和刷新率。冷启动计时起点为设备上执行 aa start 前的时间戳，首帧指标取同一窗口的 WMS FirstFrameCallback，不能代表面板实际显示时间。RSS 在 aa 返回约一秒后采样，包含共享页，不能直接当作系统可回收内存。面板亮度读数 2521，档位 90，实际刷新率本轮未测。

## 首页结果

每版各 10 次冷启动与 10 次热切换，以下均为中位数。

| 指标 | 原版 | 延迟加载 | 变化 |
|---|---:|---:|---:|
| 冷启动 aa TotalTime (ms) | 253.5 | 247.5 | −6 |
| 热切换 aa TotalTime (ms) | 97 | 109.5 | +12.5 |
| 冷启动命令返回 (ms) | 394.5 | 412 | +17.5 |
| 热切换命令返回 (ms) | 262.5 | 259 | −3.5 |
| loadContent 回调 (ms) | 473 | 475.5 | +2.5 |
| loadContent 回调至 page ready (ms) | 108 | 20.5 | −87.5 |
| ArkUI 首帧 flush (ms) | 598.5 | 502.5 | −96 |
| WMS 首帧回调 (ms) | 614.5 | 521.5 | −93 |
| 冷启动 RSS (KiB) | 265862 | 203962 | −61900 |
| 热切换 RSS (KiB) | 265882 | 203962 | −61920 |

两组首帧回调中位数分别提前 89、88 ms。主要改善出现在 loadContent 回调至首页就绪阶段。热切换 aa TotalTime 两组分别增加 8、5 ms，命令返回时间未同步增加，不推断热切换提速。所有测试包已卸载，设备恢复息屏。

## WebGL 回归

每版另做一次独立进程启动，在竖屏点击 WebGL，再完成四向旋转、返回桌面和重新拉起。两版都在 Mali-G710 通过 WebGL 1 和 2 的首次回读、五次点击和十次恢复回读。从发送点击命令前到 WebGL 2 首次回读成功，原版 1408 ms，优化版 1265 ms。该计时包含输入工具耗时，每版仅一次，不据此推断首次打开 WebGL 更快。

## 复测

使用 [DevProbe](../../tools/devprobe/README.md) 分别构建默认版本，先确认没有同名用户应用。每次切换版本时卸载本次安装的测试包并安装对应版本。初始为竖屏息屏，旋转检查结束后停止应用并恢复息屏。保留两版各自的 launch.log、launch2.log 和 rotation.log。

```bash
hdc -t "$serial" shell "$(cat tools/graphics/launch-device.sh)" >"$run/launch.log"
hdc -t "$serial" shell "$(cat tools/graphics/rotation-device.sh)" >"$run/rotation.log"
python3 tools/graphics/rotation.py "$run/rotation.log"
python3 tools/graphics/launch.py "$run/launch.log" --main
python3 -m tools.graphics.launch_compare out/p2-lazy/{base,lazy}/launch.log out/p2-lazy/{base,lazy}/launch2.log
```
