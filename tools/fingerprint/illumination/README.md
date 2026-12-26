# Panther 屏下指纹局部高亮

```bash
bash tools/fingerprint/illumination/build.sh out/trio2 out/trio2/fp-spot03
python3 -B -m unittest discover -s tests -p 'test_fingerprint_illumination.py'
```

输出目录须为新路径。唯一可执行文件 fp-preflight 不接受参数，独立只读检查面板型号、背光、刷新模式、内核超时、活动 CRTC 和至少两帧递增的 DRM 计数。它不链接控制库。静态库 libpanther_lhbm.a 不会自行运行，没有部署、点亮或采集入口。以下控制逻辑仅经交叉编译和主机策略测试，未验证实际光斑、发光时长或光学效果。

## 核对依据

- CP3A 的 libgf_hal.so 在 UI 就绪、录入或认证按下处理里有开启分支，抬手等路径有关闭分支。fp_utils.so 的 DisplayController::SetLhbm 串行调用 Pixel Display V4 的 setLhbmState，并检查 Binder 状态。build.prop 启用 HAL 控制，指定达到峰值亮度需两帧。设备缺少 local_hbm_delay_frames，代码不写该节点。
- 本地 out/p2-p10/panel 的 panel-samsung-s6e3fc3-p10.c 第 146–172、547 行固定硬件发光区域。CP3A 的坐标和半径由校验后的原厂库提取。HDI 参数必须匹配，不使用传入的亮度、颜色改变背光。UI 图层及其移除由上层负责，控制器不绘制。
- 同目录 panel-samsung-drv.c 第 3508–3562 行表明，面板未激活时驱动可拒绝请求。在可获取 vblank 时驱动等待一帧再延迟半帧。第 4840–4912 行要求峰值刷新率。即使写满一个字节，也应检查有效状态。头文件定义 0 为关闭、1 为已启用、2 为启用中。重复开启会续期。第 5079–5093 行的内核超时工作会重置请求并关闭。用户态不改动该机制。
- 这是 OHOS 单控制方适配，不能与 Android 显示服务或其他 LHBM 写入方并用。文件锁只能排斥遵守相同约定的进程。DRM 帧计数与有效状态只用于判定时序，无法证明面板实际刷新频率或光斑亮度。

## 接口和边界

控制端须由专用单线程子进程执行 serve。父进程以 root 建立匿名 AF_UNIX、SOCK_SEQPACKET 通道，子进程核验对端 PID 和 UID。协议为同版 OHOS HDI v2.0 SaCommand 本机定长包，先 ENABLE 并校验区域，收到 Prepared 后才可 TURN_ON。上层必须自行确认 UI、授权和单一控制权。当前没有把该接口连接到全局服务、原厂执行器或用户会话。

只允许 P10 亮屏 1080×2400@90、工作档 90、全局高亮关闭、局部高亮初态 0、内核超时 3000 ms。开启前再核对至少两帧推进。开启后须从有效状态 1 起再观察两帧才回传 FramesObserved。TURN_OFF 或 DISABLE 均终止本次会话，成功写入关闭并回读 0 后才回传 Closed。未尝试开启时不改动局部高亮。

本地保守限制为准备命令等待 1 秒、开启后 100 ms 内确认有效帧、200 ms 内请求关闭，连续 60 ms 无帧推进即退出。它们是用户态保护阈值，不能当作面板响应保证。屏幕变化、超时、信号、父进程退出、断连、协议错误或重复开启时都终止会话。尝试开启后即使写失败也会请求关闭并检查回读，失败时重试，仍无法确认返回 9，必须停止后续测试并核验面板状态。其他异常返回非零。用户态无法处理 SIGKILL、内核阻塞或掉电，这些情况依赖保留的驱动超时和面板关断机制。控制进程未独立验证上述故障下的真机恢复。

## SA 光斑坐标

FingerprintAuth v2.0 的 SaCommandParamEnableSensorIllumination 用整数千分比表示中心，用像素表示半径。按目标树 sensor_illumination_task.cpp 第 136 行的整数除法，1080×2400 下中心 (500,714) 恰好还原为 (540,1713) px，半径 100 px。713 会还原为 1711 px，直接传入像素坐标也会被拒绝。SENSOR_INFO 中的 713.75 是供界面使用的浮点千分比，保留原值。坐标检查在打开面板前完成。此库仍无运行入口，详见[合成器诊断](VDI.md)。
