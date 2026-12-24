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
