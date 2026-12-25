# bus01 应用断点和 ArkTS CPU 采样

Pixel 7，OpenHarmony 7.0.0.39，6.1.162，启动 6ad134d8。SDK 23，独立 DevProbe。签名测试包 SHA-256 为 c3785fa789a1628eb9f2c02e37a0d171fc375260412a5e675cbfcc75ecd72e01。按 [DevProbe 步骤](../../tools/devprobe/README.md#主线程-arkts-cpu-采样) 在竖屏真机安装，使用同次构建的源码映射。仅在显式指定 CPU_PROFILE 时运行额外负载。未更改系统运行时和其他应用。

## 调试协议采样仍有崩溃

首次通过调试协议 Profiler.start 采样时在点击断点处超时。第二次先完成断点并停用 Debugger，开始采样后可看到第二次点击，随后仍超时。两份故障日志都显示 OS_DebugThread 进入 CpuProfiler::GetStackSignalHandler 和 GetStack 后发生 SIGABRT。第一份在 FrameIterator::GetFunction 报未知帧类型，第二份在 FrameIterator::Advance 报不可达分支。设备 /data/log/faultlog/faultlogger/ 下对应 DevProbe 文件时间戳为 20261225073724784 和 20261225073832370。主机日志 out/p2-arkcpu/a.log、out/p2-arkcpu2/b.log。证据不足以判定线程选择或栈检查的具体根因。脚本已移除触发崩溃的采样路径。DevEco 图形界面及其他应用仍待验证。

## 可用路径

同一进程内，HDC 调试转发先绑定 Index.ts 第 555 行，对应 Index.ets 第 254 行。首次点击返回断点 ID，继续后输出 tap=1。停用断点调试后第二次点击，由应用主线程调用 hidebug.startJsCpuProfiling，32 次分片执行计算并成对停止，最终日志值 71743。按源文件验证 profileSlices 到 profileBatch 的父子节点和样本，要求时间增量之和与总时长一致，采样线程 ID 与应用 PID 一致。采用 samples 计数，未用节点 hitCount 替代。采样时间包含分片等待，样本比例不能视为应用 CPU 使用率。

|本机 out/p2-arkcpu3 下记录|PID|时间跨度 µs|总样本|profileBatch 样本|源码行|
|---|---:|---:|---:|---:|---:|
|c.log、c.cpuprofile，首次独立导出|20818|666653|993|581|10|
|d.log、d.cpuprofile，重装后自动导出|21273|711124|1071|654|10|
|e.log、e.cpuprofile，重装并先跑普通断点后自动导出|21787|704036|1066|673|10|

default.log 的 PID 21540 只执行普通断点，确认 tap=1。最终两个临时转发均已移除，测试包已卸载，手机息屏，wlan0 up，HDC 正常。三次主线程采样和普通断点复测期间未见新增 DevProbe 崩溃日志。本轮未重启系统。

## 断点暂停时启停协议采样

bus01，同次启动 6ad134d8，未替换系统库。新签名 HAP SHA-256 为 `01de0185a5503f933a81578249136ea46574cb6b735e9563631a1fe844aef61c`。按 [DevProbe 步骤](../../tools/devprobe/README.md#主线程-arkts-cpu-采样) 连续执行两次 ARK_PAUSED_PROFILE，分别回归默认 CPU_PROFILE 和普通断点，再卸载重装同包执行第三次协议测试。每轮均重启应用。日志在本机 out/p2-arkfinal 下，采样文件与日志同名，扩展名为 .cpuprofile。

| 日志 | PID 与采样 TID | 采样时长 μs | 总样本 | profileBatch 样本 | 计算结果 |
|---|---:|---:|---:|---:|---:|
| a.log | 22630 | 1864124 | 2639 | 1630 | 81796 |
| b.log | 22974 | 1927685 | 2706 | 1585 | 81796 |
| api.log，hidebug | 23073 | 774861 | 1219 | 791 | 71743 |
| c.log，重装 | 23271 | 1996602 | 2809 | 1599 | 81796 |

三轮协议测试均两次命中 Index.ets 第 254 行，暂停后等待 150 ms 再发采样请求，验证恢复、两次点击、计算结果和进程存活。四份采样均找到 profileSlices 调用的 profileBatch，定位到 Index.ets 第 10 行。normal.log 记录普通断点恢复后 tap=1。结束后已卸载测试包，19280、19281 转发均清除，设备恢复休眠，当日故障目录只见之前两份 DevProbe 原生崩溃。早期长负载试验 out/p2-arkpause/first.log 未取得计算结果，不计通过。暂停时间包含在采样区间内，等待 150 ms 不能保证其他调度条件下的线程归属。

## 线程定位和系统候选补丁

核对真机与 p0-1223 构建目录中三个库的 SHA-256 一致。

| 库 | SHA-256 |
|---|---|
| libark_jsruntime.so | eb3bd7a801aae19f9ba16d1bbef6c3d4e122636ef771de959e865e52fd06fce7 |
| libark_inspector.z.so | e49e8398a789bbd73ad9298919708f63a290927a23008e340e435fb646e46d57 |
| libark_tooling.so | dfb159fc70e077f2caf4188a1777fec0a41a47fd293924da614fa85936317202 |

在 arkcompiler 下，toolchain/tooling/dynamic/debugger_service.cpp 的 OnMessage 入队后可在接收线程同步执行 ProcessCommand。若队列已空，toolchain/inspector/inspector.cpp 不再投递到 VM 线程。profiler_impl.cpp 启动采样时，ets_runtime/ecmascript/dfx/cpu_profiler/cpu_profiler.cpp 记录调用线程 ID 和 pthread_self()，sampling_processor.cpp 随后向它发 SIGPROF。这条路径与 OS_DebugThread 的崩溃栈吻合。断点暂停时 WaitForDebugger 由 VM 线程消费队列，三次采样的 TID 均支持此解释。

[候选补丁](../../ports/phone/ark/dispatch.patch) 在 OHOS 上将异线程命令留在队列中，依赖 Inspector 向 VM 所属线程投递。[独立构建脚本](../../ports/phone/ark/build_candidate.py) 校验源码和基线库，复制单元后分别加载编译与链接规则，输出到新目录。tests/test_ark_dispatch.py 仅验证本地模拟工程中的任务 ID、线程回退、队列状态和输出隔离。尚未在服务器编译或接入镜像。需验证各 attach 路径均可投递任务，再实测运行中采样、普通断点、DevEco 连接和重启回归。

## hdr01 调试回归

2026-12-25，panther，7.0.0.39、6.1.162，启动 e9782723。复用上节 01de0185 签名包及同次编译的源码映射。手机 /system/lib64/platformsdk/libark_tooling.so 与服务器原库 SHA-256 均为上表 dfb159fc 开头的摘要。

按 [DevProbe 步骤](../../tools/devprobe/README.md#主线程-arkts-cpu-采样) 安装后依次运行暂停协议采样、hidebug、暂停协议采样、普通断点，再卸载重装运行暂停协议采样和普通断点。每次都重新拉起进程。以下为本机 out 下的目录与文件前缀，对应 .log 和 .cpuprofile。

| 记录 | 方式 | PID = 采样 TID | 时长 μs | 总样本 | profileBatch 样本 |
|---|---|---:|---:|---:|---:|
| p2-arkhdr02/a | 暂停 | 17017 | 2091344 | 2965 | 1606 |
| p2-arkhdr02/api | hidebug | 17249 | 720589 | 1124 | 714 |
| p2-arkhdr02/b | 暂停 | 17354 | 2082519 | 2987 | 1617 |
| p2-arkhdr03/c | 暂停 | 17551 | 2035886 | 2840 | 1648 |

四份文件的调用栈均为 profileSlices → profileBatch，映射到 Index.ets 第 10 行。协议计算结果均为 81796，hidebug 为 71743。两组 normal.log 中 PID 17453、17857 在第 254 行命中并恢复，tap=1。end.log 显示测试包已卸载，转发为空，HDC 与 Wi-Fi 正常，已休眠，未见新增 DevProbe 崩溃。10:28 的三份旧记录来自[早期 Vulkan 探针](hdr-linear01.md)。

旧脚本在 p2-arkhdr01/a.log 中已绑定断点，点击前未确认焦点，退出清理。未记录当时窗口，无法归因。现在每次点击前最多读取 6 次，间隔 250 ms，要求显示 0、目标 PID、焦点窗口、原点及 1080×2400 尺寸匹配。前两次暂停采样用内联检查，重装后复测独立 focus.mjs。重试分支用模拟窗口序列验证。

服务器只读核查显示 JsRuntime::DebuggerConnectionHandler 把 JsEnvironment::GetDebuggerPostTask 返回的回调交给 StoreDebuggerInfo，回调依赖弱引用有效并调用 PostTask。Inspector::OnMessage 在两次状态检查均为 UNKNOWN 时尝试投递，socketpair 分支还校验任务或线程 ID。ProtocolHandler::GetDispatchStatus 仅在队列非空、未派发且未等待时返回 UNKNOWN。尚未证明所有运行中 attach 路径均成功投递。未运行曾触发崩溃的直接采样，也未替换系统库。

## hdr01 独立 VM 运行中采样

2026-12-25，Pixel 7 panther，7.0.0.39、6.1.162，启动 e9782723。**系统 Inspector 与候选调试库在独立 VM 的非暂停采样通过 6/6**。这组使用本地 socketpair 和探针自己的任务队列，未运行 HAP 或连接 DevEco。不能据此判断应用的事件循环、线程池或没有提供投递回调的 attach 路径全部正常。暂未加入系统默认构建。

### 构建

只读取得服务器原版 OHOS 树的 debugger_service.o 依赖、libark_ecma_debugger_set.ninja 与 libark_ecma_debugger.ninja、链接输入及平台 libc++ 和 musl。保持原相对路径，使用 SDK 23 在 Mac 隔离编译。未向服务器上传补丁。原对象重链接和原源码重编译的 .text 均匹配系统原库。候选导出不变，严格限定新增依赖为 libffrt.so，新增未定义符号为 ffrt_this_task_get_id 和 getproctid。两次构建的候选 SHA-256 均为 `be3af40c6610773a94ca23946a295fd60e796e1d36c961af551fcc7034e7dfac`。共用链接脚本后重编译音频 0080，输出仍为 938df367。

从仓库根目录执行，tree 是本机可信构建树，构建和日志分别使用新目录。仅在探针进程环境设置候选搜索路径，测试不监听网络端口。脚本校验当前设备三份系统库、候选摘要、USB 及探针上传结果。

```sh
d=out/p2-arklocal
python3 ports/phone/ark/sdk_build.py "$d/tree" "$d/rebuild"
python3 ports/phone/ark/probe_build.py "$d/tree" "$d/rebuild"
"$HOME/Library/OpenHarmony/Sdk/23/ets/build-tools/ets-loader/bin/ark/build-mac/bin/es2abc" --debug-info --output "$d/rebuild/workload.abc" ports/phone/ark/workload.js
bash ports/phone/ark/inspect.sh "$SERIAL" "$d/rebuild" "$d/retest"
python3 ports/phone/ark/check_vm.py "$d/retest"
```

### 线程和采样

每组先让原库仅执行 Profiler.enable，避免再次触发已知崩溃。两个原版进程都由接收线程直接响应，未向主线程投递任务。随后三次新建 VM，使用系统 JSNApi::NotifyDebugMode 和 StartDebuggerForSocketPair 连接 Inspector。候选的四条命令均由接收线程入队，主线程执行 Inspector 提供的回调，协议启停之间执行约 800 ms 的 JavaScript 字节码，无断点。检查 HiLog 启停线程、响应线程、采样 TID、时间轴和 profileSlices → profileBatch 真实样本。各轮正常断开并销毁 VM。

| 组与轮次 | VM 主线程 | 接收线程 | 时长 μs | 总样本 | profileBatch 样本 |
|---|---:|---:|---:|---:|---:|
| series1/1 | 21958 | 21963 | 808581 | 1204 | 1197 |
| series1/2 | 21977 | 21982 | 805966 | 1169 | 1165 |
| series1/3 | 21997 | 22002 | 807672 | 1196 | 1192 |
| series2/1 | 22071 | 22076 | 806632 | 1240 | 1235 |
| series2/2 | 22090 | 22095 | 804844 | 1167 | 1159 |
| series2/3 | 22109 | 22114 | 805527 | 1182 | 1180 |

本机 out/p2-arklocal 下 series1、series2 有 control 和编号日志、.events 与 .json。早期探针 build1/vm2–4 未通过退出检查。vm4 的 cppcrash-probe-0-20261225130948016.log 在 main+1440，地址映射到待处理回调析构。探针已在卸载前清空回调、停止接收新任务，并保留对端至调试器关闭。两组正式测试未见新增探针崩溃。end.log 和各组 start/end 确认原库与启动 ID 未变、临时目录已清理、HDC 与 Wi-Fi 在线、手机休眠。

## hdr01 无源码断点采样

2026-12-25，Pixel 7 panther，OpenHarmony 7.0.0.39、6.1.162，启动 e9782723。原版 libark_tooling.so 摘要 dfb159fc，DevProbe 签名包 01de0185，同次源码映射。**三轮主动暂停采样通过，含卸载重装**。未替换系统库。此流程可以在当前镜像上使用，直接在运行中启动采样的原库问题仍在。

先在 aa start -D 后、建立 HDC 转发前检查进程。out/p2-arkpre/map.log 中 PID 20772 已映射原库 inode 4390。普通断点测试前单独发送 Profiler.enable，out/p2-arkread 的主线程 22311 与 out/p2-arkintr2/normal 的主线程 23122 分别由接收线程 22508、23264 直接响应，未直接启动采样。

按 [DevProbe 步骤](../../tools/devprobe/README.md#无源码断点采样) 执行。脚本等待 Index.ts 加载，跳过设置断点，在点击前发 Debugger.pause。两次点击均收到无命中断点的暂停事件。启停前分别核验 Profiler.enable 由主线程响应，并核验 start 和 stop 的请求、回复线程。独立核对 HiLog 的 DFXJSNApi 启停线程与 profile.tid。两次恢复后验证点击、计算结果 81796、进程存活和 profileSlices 调用 profileBatch 的采样栈，均映射到 Index.ets 第 10 行。

| 本机 out 下日志前缀 | 主线程 | 调试接收线程 | 采样区间 μs | 样本 | profileBatch 样本 |
|---|---|---|---|---|---|
| p2-arkintr2/a | 22751 | 23010 | 2178806 | 3117 | 1654 |
| p2-arkintr2/b | 22992 | 23138 | 2233606 | 3118 | 1611 |
| p2-arkintr3/c，重装后 | 23328 | 23613 | 2199081 | 2987 | 1500 |

每组有同名 .log、.events 和 .cpuprofile。采样区间包括暂停等待及 HDC 检查，不能用于比较执行速度。p2-arkintr1 为增加启停响应检查前的预试。p2-arkintr2/normal 普通断点恢复后 tap=1，paused 原有断点协议采样也通过。p2-arkintr3/end.log 显示测试包已卸载、转发为空、无新增 DevProbe 崩溃，HDC、RenderService、桌面和 Wi-Fi 正常，已恢复休眠。
