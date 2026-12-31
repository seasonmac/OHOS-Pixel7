# Panther 屏下指纹触摸处理器

从仓库根目录执行，使用已提取并校验的 CP3A 厂商组件、镜像中实际装载的 CP2A 触摸模块和全新输出路径。

```bash
bash tools/fingerprint/touch/build.sh out/trio2 out/trio2/fp-fth03
python3 -B -m unittest discover -s tests -p 'test_fingerprint_touch.py'
```

生成 profile.json、fth_profile.h 和独立的 fth-version、fth-status。profile.json 是离线推导的原厂默认值，未读取设备当前触摸区域。可选真机检查要求屏幕已熄灭、局部高亮关闭、输入处理器已绑定且相关设备均空闲。

```bash
bash tools/fingerprint/touch/run.sh "$serial" out/trio2/fp-fth03
```

脚本核对模块 SHA-256、设备树、EV_ABS 触屏匹配及 fth_touch 绑定。程序以 O_RDONLY 非阻塞短时打开 /dev/fth_fd，默认仅请求 4 字节接口版本并关闭。脚本核对引用计数恢复。不申请唤醒锁、不配置触摸区域、不启用低功耗唤醒、不读取触摸事件、不访问 Goodix 传感器或 Trusty，也不写入显示节点。fp-fth01 真机日志记录匹配及绑定各 1 项，版本查询返回 7、rc=0，释放后引用为 0。fp-fth02 补充离线配置报告，查询可执行文件与 fp-fth01 逐字节相同。

## 接口证据

- 早期源码记录的 V6 不能代表当前装机模块。以 /vendor/modules/fps_touch_handler.ko 的固定哈希和真机查询为准。该 ELF 的 fth_ioctl 在 .text+0xe8c 对命令 101 至 117 分发，跳表从 .rodata 起算，相对基点 0xea8。109 号查询跳到 0xfac，返回 7。115 进入不支持分支，117 进入 0x1274 并在 0x1344 校验版本 7。
- CP3A libgf_hal.so 的 CustomizedSensorConfigProvider::getConfig 在 0x74a28 选择 Panther 配置。getDisplayType 已在真机返回 7。中心为 (540,1713)，半径 100 像素。0x74b30 至 0x74b70 将圆形光斑的外接矩形传给 FpsTouchHandler::Configure。fp_utils.so 的构造函数读取 persist.vendor.udfps.fth.touch_resolution_scaling_factor，默认 1。Configure 在 0x2f814 至 0x2f84c 分别缩放四个边界。按左、上、右、下排列得到 **440、1613、640、1813**。实际面板光斑形状和边界没有光学校验。
- fp_utils.so 的 OpenTouchDevice 在 0x2fb70 请求版本，Configure 为 V6 选择 115、V7 选择 117。当前模块在 0x140c 至 0x1488 分别向两侧扩大一半宽度和高度，形成 **340、1513、740、1913** 的抬起判断区域。扩大的范围由驱动生成，不应直接用作按下区域。
- 原厂服务在 0xb6d8 和 0x11d9c 分别为 persist.vendor.udfps.fps_touch_handler_supported 和 persist.vendor.udfps.fps_touch_handler.handle_down_up_events 传入默认真值。所核对 build.prop 没有覆盖这些默认值。这些是原厂默认分支，不能证明运行中的服务已读取这些值。

## 事件到达条件

触屏驱动匹配并绑定只是第一步。还需要唯一的会话持有者、正确的触摸区域与版本、成功的 Configure 及 Start。CP3A 原厂服务的 Start 和 Stop 调用位于 0xb4a0、0xb90c。后续集成应在会话撤销、灭屏和服务断连时停止监听并关闭局部高亮。当前只验收版本与绑定，未调用 Configure、Start、ReadTouchEvent 或用户操作。硬件局部高亮的显示时序和保护条件另见[光斑控制说明](../illumination/README.md)。屏幕选择器 7 和触摸 ABI 版本 7 来源不同，两者都不能作为 UserIAM 执行器标识。

## 连接状态和配置恢复限制

```bash
bash tools/fingerprint/touch/run.sh "$serial" out/trio2/fp-fth03 status
```

status 模式通过 109 校验版本后额外请求 116。fp_utils.so 在 0x300cc 传入该命令。驱动在 0x10d0 检查偏移 152 的输入设备指针，在 0x1154 返回 1 字节。连接与断开分别在 0x1f3c 和 0x202c 设置及清空该指针。fp-fth03 真机记录版本 7、input_connected=1、refs_released=1。此位只能证明查询时输入设备已连接，无法证明事件已开启或已到达。

本版驱动的 fth_ioctl 只支持读回版本和连接位。117 将 32 字节直接复制到偏移 280，fth_touch_report_event 在 0x1a24 检查偏移 284 的开关。fth_release 从 0x18cc 开始，释放独占计数和唤醒锁，保留配置。引用数为零不代表旧配置为空。不能依赖 close 或停止用户态监听来恢复区域。

## 仅离线构建禁用状态的区域流程

```bash
bash tools/fingerprint/touch/build-region.sh out/trio2 out/trio2/fp-fth04
```

额外生成 libpanther_fth_region.a，两个查询程序均未链接此库。run.sh 只接受 version 和 status。库按 V7 小端布局打包，偏移 0 为版本，4 为开关，8 至 23 为四条边。所有发送包的开关、可选字段及尾部均置零，不开启事件上报。主机通过故障注入核对字段、拒绝未知基线、设备未连接、写失败后的恢复重试和关闭错误，不能证明真实驱动写入或恢复成功。

PantherCheckInactiveRegion 仅供未来全程独占的驱动生命周期管理者调用。调用前必须确认模块哈希、面板选择器与缩放，持有唯一的读写且 CLOEXEC 描述符，并掌握同一实例上一次实际写入的完整禁用包。只接受版本 7 且其余字节全零的包或完全匹配的禁用区域。禁止把这两种包猜作初始值。未知基线传 NULL，函数拒绝写入并关闭描述符。当前系统实例没有取得该基线的途径。

库校验设备、版本及连接位后，发送禁用区域，随即恢复原禁用包并关闭。首次写失败也执行恢复，恢复最多尝试三次。返回值按位记录失败，零仅表示内核接受两次写入且关闭成功。进程异常终止、内核写入失败或外部设备重置均无法保证恢复。开放真实配置测试前，需要驱动提供可验证的配置生命周期，例如内核在独占打开时保存配置并在释放时自动回滚，另提供只读回查。
