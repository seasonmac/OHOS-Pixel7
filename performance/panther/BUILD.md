# 补丁回放与验证

在本目录运行。适用原构建树 OpenHarmony 7.0 panther 的隔离副本。仓库不含 OHBili 上游工程、签名材料、完整系统源码或构建输出。补丁按真机对应的历史源码整理，未加入默认产品构建。

## 基线

[sources.json](patches/sources.json) 的 root 相对于 OpenHarmony 源码根目录。每个文件列出原文和目标 SHA256，null 表示新增。worker 补丁直接相对于原始文件名，构建时对应工作目录内的 worker.c 和 ganesh.cpp。所有路径使用一次 -p1。

|组合|隔离副本中的补丁根目录|补丁及额外输入|
|---|---|---|
|设置历史路径|out/panther/codex-r119|[settings120](patches/settings120.patch)，仅复核历史增量|
|桌面候选|out/panther/codex-r143 和 out/panther/codex-r84|分别用 [rs271](patches/rs271.patch) 和 [worker251](patches/worker251.patch)|
|传输候选|同上，两份新的独立副本|分别用 [rs276](patches/rs276.patch) 和 [worker276](patches/worker276.patch)。两端包含 [solid276.h](graphics/solid276.h) 及 [sparse119.h](graphics/sparse119.h)|
|旋转修复|源码根目录|[rotation220](patches/rotation220.patch)，重编使用估值器的目标及 render_service_base|
|应用|out/panther/codex-r84/ijk162app|[app243](patches/app243.patch)，按原锁定版本安装依赖后应用，重新安装依赖会覆盖弹幕修改|
|播放器|out/panther/codex-r84/native162/cpp|[ijk243](patches/ijk243.patch)，重编 libijkplayer.so 后放回应用对应 ARM64 模块|

R271 与 R276 均从 R143 出发，不能叠打。R278–R280 使用 R220 加 R276 和 K276 工作进程。R271 对应 K251。两端的握手、保留位图和临时槽语义必须匹配。R143 的既有图形桥接、Skia、视频头文件和工作进程工具链仍为外部依赖。

## 自动检查

```sh
python3 -B verify.py
python3 -B verify.py --tree /path/to/openharmony-fresh14
```

需要 Python 3.9 以上、Git、C11 和 C++17 编译器。第一条校验补丁摘要、采样解析器、分块编码及 IJK 调度函数。第二条在临时目录复制涉及的源文件，逐项校验原文、正向应用结果和逆向还原结果，再提取原始及修复后的旋转计算方法验证浮点残差。两条命令都不修改基线。没有完整工具链时不能据此声称镜像重编或真机验收通过。

实际打包时先在独立副本中用 `git apply --check` 校验，再用 `git apply` 应用对应补丁，参数使用绝对补丁路径。配齐上述头文件和依赖后使用移植工程的独立构建流程，记录产物摘要。应用依原工程签名，不提交密钥。回退时先逆向检查 `git apply --reverse --check`，再逆向应用，移除仅为候选新增的头文件并重编。设备侧恢复同一基线的整组库和工作进程，重启服务后检查 maps 和文件摘要。应用回退使用原签名版本覆盖安装并核对 entry.hap。不要混用不同工作进程。

## 探针与复算

- GPU 使用 Android NDK 30.0.16248370，设置 ANDROID_NDK_HOME 后执行 `sh gpu/build.sh /tmp/panther-gpu`。默认主机 darwin-x86_64，可设置 NDK_HOST。使用已验证的 mali_comp.h，着色器源为 mali.comp。修改 GLSL 后需在可用的编译器上运行 `glslc -mfmt=c gpu/mali.comp -o gpu/mali_comp.h`。设备脚本 load267.sh 接收已上传的负载程序路径，需 panther 的 vendor linker、quickstep、热保护与可用的独立 tracing 实例。保留输出供 score267.py 分析。
- scroll/scan268.c 使用 OpenHarmony SDK 23 native 的 clang、目标 aarch64-linux-ohos、SDK sysroot 和 -O2 构建。scroll/gesture.py 参数按顺序为当前 RenderService PID、渲染 TID、合成 TID、composer_host PID、GPU 工作进程 PID。只生成单次设备脚本，--split 为短时分核，--back 为回滑。io280.sh 为模板，不能直接执行。实验前核对 panther、前台窗口、服务映射、0–7 原掩码、跟踪关闭及温度，确认 /data/local/tmp/scan268 为已校验的探针。结束后核验亲和性、跟踪实例及临时文件。此操作仅适用于专用测试机。
- 以下复算需要外部采集目录的可写副本，包含原有 .log、.mix、pid、worker、ids 及 covers 文件。脚本在副本内生成 CSV。R270、R271 的桌面及设置原始采集目录可另交给 scroll/report270.py。

```sh
python3 -B scroll/score280.py "$DATA/C2"
python3 -B scroll/score280.py "$DATA/C3"
python3 -B scroll/check280.py "$DATA/C2" "$DATA/C3"
python3 -B scroll/host280.py "$DATA/C2" "$DATA/C3"
```
