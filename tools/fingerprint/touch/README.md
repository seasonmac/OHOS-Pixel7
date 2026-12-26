# Panther 屏下指纹触摸处理器

从仓库根目录执行，使用已提取并校验的 CP3A 厂商组件、镜像中实际装载的 CP2A 触摸模块和全新输出路径。

```bash
bash tools/fingerprint/touch/build.sh out/trio2 out/trio2/fp-fth03
python3 -B -m unittest discover -s tests -p 'test_fingerprint_touch.py'
```

生成 profile.json、fth_profile.h 和独立的 fth-version。profile.json 是离线推导的原厂默认值，未读取设备当前触摸区域。可选真机检查要求屏幕已熄灭、局部高亮关闭、输入处理器已绑定且相关设备均空闲。

```bash
bash tools/fingerprint/touch/run.sh "$serial" out/trio2/fp-fth03
```

脚本核对模块 SHA-256、设备树、EV_ABS 触屏匹配及 fth_touch 绑定。程序以 O_RDONLY 非阻塞短时打开 /dev/fth_fd，仅请求 4 字节接口版本并关闭。脚本核对引用计数恢复。不申请唤醒锁、不配置触摸区域、不启用低功耗唤醒、不读取触摸事件、不访问 Goodix 传感器或 Trusty，也不写入显示节点。fp-fth01 真机日志记录匹配及绑定各 1 项，版本查询返回 7、rc=0，释放后引用为 0。fp-fth02 补充离线配置报告，查询可执行文件与 fp-fth01 逐字节相同。

## 接口证据

- 早期源码记录的 V6 不能代表当前装机模块。以 /vendor/modules/fps_touch_handler.ko 的固定哈希和真机查询为准。该 ELF 的 fth_ioctl 在 .text+0xe8c 对命令 101 至 117 分发，跳表从 .rodata 起算，相对基点 0xea8。109 号查询跳到 0xfac，返回 7。115 进入不支持分支，117 进入 0x1274 并在 0x1344 校验版本 7。
- CP3A libgf_hal.so 的 CustomizedSensorConfigProvider::getConfig 在 0x74a28 选择 Panther 配置。getDisplayType 已在真机返回 7。中心为 (540,1713)，半径 100 像素。0x74b30 至 0x74b70 将圆形光斑的外接矩形传给 FpsTouchHandler::Configure。fp_utils.so 的构造函数读取 persist.vendor.udfps.fth.touch_resolution_scaling_factor，默认 1。Configure 在 0x2f814 至 0x2f84c 分别缩放四个边界。按左、上、右、下排列得到 **440、1613、640、1813**。实际面板光斑形状和边界没有光学校验。
- fp_utils.so 的 OpenTouchDevice 在 0x2fb70 请求版本，Configure 为 V6 选择 115、V7 选择 117。当前模块在 0x140c 至 0x1488 分别向两侧扩大一半宽度和高度，形成 **340、1513、740、1913** 的抬起判断区域。扩大的范围由驱动生成，不应直接用作按下区域。
- 原厂服务在 0xb6d8 和 0x11d9c 分别为 persist.vendor.udfps.fps_touch_handler_supported 和 persist.vendor.udfps.fps_touch_handler.handle_down_up_events 传入默认真值。所核对 build.prop 没有覆盖这些默认值。这些是原厂默认分支，不能证明运行中的服务已读取这些值。

## 事件到达条件

触屏驱动匹配并绑定只是第一步。还需要唯一的会话持有者、正确的触摸区域与版本、成功的 Configure 及 Start。CP3A 原厂服务的 Start 和 Stop 调用位于 0xb4a0、0xb90c。后续集成应在会话撤销、灭屏和服务断连时停止监听并关闭局部高亮。当前只验收版本与绑定，未调用 Configure、Start、ReadTouchEvent 或用户操作。硬件局部高亮的显示时序和保护条件另见[光斑控制说明](../illumination/README.md)。屏幕选择器 7 和触摸 ABI 版本 7 来源不同，两者都不能作为 UserIAM 执行器标识。
