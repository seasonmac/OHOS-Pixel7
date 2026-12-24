# Pixel 7 相机底层驱动

2026-12-25，panther，OpenHarmony 7.0.0.39，内核 6.1.162，lwis01。**已通过字符设备绑定及只读查询，应用仍看不到前后摄像头。** 未启用图像传感器、预览、拍照或录像。下述日志均位于本机 out/p1-camera。

## 定位和修复

snap02 启动 4ea5132e。设备树有 sensor@0、1、2，兼容类型 google,lwis-i2c-device。原来没有 /dev/lwis-*。video6 至 11 是 MFC 编解码节点，v4l-touch0 是触摸热图。系统相机服务 PID 995 存在。

1. 从已验证的 vendor_dlkm.img 提取原厂 stmvl53l1 与 lwis，按顺序临时加载。出现 17 个节点。dmesg 显示传感器缺 pp3200_bb，CSI 缺 csis0_dcphy。
2. 设备树的 pp3200_bb-supply 指向 cam_supply@0，PP1300_CAM 在 cam_supply@1。两个固定供电节点都依赖 phandle 0x3af，对应 s2mpg13_gpio。相机电源芯片位于 I²C 8-0075，设备名 slg51002。补入 s2mpg1x-gpio、phy-exynos-mipi、pinctrl-slg51002、slg51002-regulator 和 slg51002-core 后，延迟探测队列中相机相关项目消失。出现 24 个节点。临时加载时可见总线线程优先级不一致告警，尚未评估实际传输时的影响。
3. lwis_check.py 校验基础镜像、Module.symvers 和七个模块的固定摘要。校验 439 项导入 CRC，供应模块的 CRC 从实际 ELF 的 __kcrctab 与符号表读取。原厂模块为 6.1.124，内核为 6.1.162，未经强制加载或修改 CRC。增量构建从 snap02 复制镜像，将七个模块按依赖顺序加入 vendor 和 boot.completed 后的命令。原 81 个早期模块与 49 个 vendor 模块仍逐项检查。未改原始基线清单。
4. 刷写 A 槽所用 super，保留 userdata 和原启动镜像，回退镜像为 out/p2-snap/snap02。flash-lwis01.log 记录刷写。super SHA-256 为 39defbf781320c031893915b9c09394771e904c0b280e5f578072cb682a7cf3c。两次启动分别为 2581b6ec、99efdddb。均在约 14 秒完成 CSI 与三个传感器的自动绑定。第二次启动后 system_a、vendor_a、init_boot_a、LP 元数据及两个 DLKM 回读与构建输入或产物相符，见 partitions.log。

## 验证边界

info-live.log、installed.log、reboot.log 分别记录临时加载、刷后、再次重启。每次连续三轮，只读打开 top、csi、sensor-nagual、sensor-dokkaebi、sensor-sandworm。每个节点通过 GET_DEVICE_INFO 和 GET_DEVICE_ENABLE_STATE，类型和名称符合预期，状态均为禁用。这只证明内核控制接口可查询，未验证传感器芯片 ID 或出图。未开放额外设备权限。

arkts.log 记录 lwis01 上普通调试 HAP 三次独立冷启动，均获焦并返回 count=0 front=0 back=0。CameraService 报 camera_host_proxy 获取远端对象失败、Failed to get ICameraHost。HdfDeviceServiceManager -query 列出 10 个用户态 host、12 个服务，未列出相机 host 服务。下一步需接入相机 HDI 及可驱动 GS201 LWIS 的采集和 ISP 管线。仅注册虚拟设备或复用 MFC 节点不能证明成像。

另有独立故障。snap02 的原生 shell 探针三次创建和释放 CameraManager 成功，枚举返回 7400101、count=0，正常退出时三次 SIGSEGV，见 list.log 和对应 cppcrash 8740、8758、8775。日志包含 Invalid camera size，源码 camera_manager_impl.cpp 在列表为空时返回 CAMERA_INVALID_ARGUMENT。退出栈为 RefBase::DecStrongRef、__funcs_on_exit、exit。后续在 lwis01 复现并定位到图形库的重复全局对象，见 [fence01 修复和复测](fence.md)。

## 复现

使用已核验的 snap02、link02 和原始 LP 元数据。在构建机基线 private/google-modules/lwis 的 d44129763e045e0e6a5b12ca77f2255d8c372989 版本取 lwis_commands.h，放入本地 out/p1-camera。编译时会校验头文件摘要。以下镜像构建命令要求使用全新输出目录。

```bash
export PATH="/usr/local/opt/e2fsprogs/sbin:$PATH"
python3 scripts/lwis_incremental.py out/p2-snap/snap02 out/p1-rs/stock/lp.bin out/p1-kernel/link02 out/p1-camera/lwis01
LWIS_INCLUDE=out/p1-camera bash tools/camera/build.sh
# 在已启动目标镜像并确认 USB HDC 后
bash tools/camera/run.sh "$serial" info
CAMERA_LIST=1 bash tools/devprobe/build.sh
# 依照 DevProbe 说明签名、确认无同名包、安装刚生成的枚举包
hdc -t "$serial" shell "$(cat tools/camera/enumerate.sh)"
hdc -t "$serial" shell bm uninstall -n org.panther.devprobe
```

枚举包沿用基础 DevProbe 清单，未申请相机权限，仅调用 getSupportedCameras。运行 enumerate.sh 是收集结果，需核对各轮日志中的前后设备数及焦点。原生 list 探针保留用于诊断已知退出故障，默认 run.sh 只运行 info。

## 回归

第二次启动初期约 28 秒电池状态仍为 Unknown，之后变为 Charging，电量 100%，温度 25.7 ℃。wake.log 中五次短休眠后首次 TCP 连接分别为 400、430、490、530、510 ms，原网关响应和第二次握手全部成功。与 snap02 的测试间隔较长，不作为性能优化对比。

rotation.log 中四向截图尺寸符合逻辑显示，应用切换后同一进程 3217，5 次点击和 10 次 WebGL 恢复检查通过。第二次启动的内核日志中三个 EEPROM 仍有总线管理器和设备优先级 99/0 不一致告警。收尾时 24 个节点仍在，相机服务 PID 984、渲染服务 PID 978 未变。电池为 Full、100%、25.8 ℃，wlan0 为 up，已卸载测试包并恢复休眠。

## fence01 传感器总线回归

panther，OpenHarmony 7.0.0.39，6.1.162，启动 bde5e630，camera_service PID 1018。按原厂相机 APEX 的 panther 配置文件名对应位置，按设备树选择数据宽度。读地址参考同类传感器的识别区，广角参考 [GS201 Cheetah 只读验证](https://github.com/omamobile/omamobile/blob/main/device/cheetah/CAMERA-PLAN.md)。仅将下表作为本机测量基线，不据此推断具体商品型号。

| 位置 | LWIS 节点 | I²C 地址 | 读取偏移与宽度 | 实测字 |
|---|---|---|---|---|
| 后置常规 | sensor-nagual | 0x3d | 0x0000 × 16 位 | 0x08e1 |
| 前置 | sensor-dokkaebi | 0x10 | 0x0000 × 16 位 | 0x30a1 |
| 后置广角 | sensor-sandworm | 0x1a | 0x0016、0x0017 各 8 位，高位在前 | 0x0386 |

使用与内核匹配的 lwis_commands.h，在相机空闲时执行以下命令。identity 会短时上电，逐个核对设备名称、类型与关闭状态，启用后等待 20 ms，仅读上述地址，关闭后复查。默认 info 不上电。

```bash
LWIS_INCLUDE=out/p1-camera bash tools/camera/build.sh
bash tools/camera/run.sh "$serial" info
bash tools/camera/run.sh "$serial" identity
bash tools/camera/run.sh "$serial" info
```

初测三轮及加入固定值断言后三轮全部一致。前后 top、CSI、三个传感器均关闭，启动与服务 PID 未变。初测前后内核 tainted 均为 4096。启动时 OIS 注册地址 0x24 报 -16，后续 probe 返回成功，防抖仍未验证。原始记录在 out/p1-camera/identity01 的 before.log、probe.log、after.log、bus.log、regression.log、final.log 与 tests.log。未写传感器寄存器、未读 EEPROM、未开流。CSI 接收、ISP、相机 HDI、应用拍照和录像仍待完成。
