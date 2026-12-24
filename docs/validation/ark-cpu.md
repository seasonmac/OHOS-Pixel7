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
