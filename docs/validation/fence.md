# 相机 NDK 进程退出崩溃

Pixel 7，OpenHarmony 7.0.0.39，6.1.162。记录位于本机 out/p1-camera/fence。此处验收进程退出与图形库生命周期，不能据此判定相机功能通过。

## 原因

[原生探针](../../tools/camera/list.cpp) 正常调用 OH_Camera_DeleteCameraManager 后返回，原版在退出处理函数里收到 SIGSEGV。snap02 的三个故障记录 8740、8758、8775 都位于 RefBase::DecStrongRef+16。结合各自进程映射，第二个参数 x1 均在 libsurface.z.so 的 BSS 偏移 0x2520，换算为 ELF 地址 0xa3520。构建机未剥离库的 nm 对应 OHOS::SyncFence::INVALID_FENCE。真机库与构建机剥离版 SHA-256 一致。

libsurface.z.so 和 libsync_fence.z.so 都包含 sync_fence_static，分别定义了同名全局 sptr。两者原先均对该符号有 R_AARCH64_GLOB_DAT 重定位。启动时加载的依赖组合能导致两套初始化和析构操作使用同一份存储。单独在 main 中先后 dlopen 两个库未复现。让程序启动时依赖 libohcamera.so，再用 RTLD_NOLOAD 检查两份存储即可复现，不需要调用任何相机 API。

lwis01 启动 99efdddb，control.log 的原始 list 退出码 139。ab.log 中启动时链接相机库的独立探针看到两个地址不同，实际只有第一个指针初始化，退出码也为 139。候选库按进程临时指定加载路径后，两份存储均初始化且对象不同，退出码 0。both.log 中另将 libnative_fence.so 放在相机库之前加载，同样正常。枚举程序仍报告 7400101，按源码约定返回 2，不再以信号终止。

## 构建

[链接脚本](../../ports/phone/fence/build.sh) 在构建机原有 OHOS out/panther 目录中运行。将它与同目录 local.S 放在一起，执行 bash 路径/build.sh。使用原 Ninja 输入分别重链对照版与修订版，检查对照版与原产物逐字节一致、动态导出名称和类别一致。仅将 INVALID_FENCE 标为 ELF PROTECTED，使每个库内部引用绑定到自己的对象，保留对外可见性。没有改动相机管理器、关闭析构或忽略退出信号。

服务器验证目录 fence.B81vOnbd，local 下两个产物与隔离测试版本摘要一致。取回到 out/p1-camera/fence 后执行以下命令。镜像输入为已核验的 lwis01，保留其七个驱动，不修改 vendor。

```bash
export PATH="/usr/local/opt/e2fsprogs/sbin:$PATH"
python3 scripts/fence_incremental.py out/p1-camera/lwis01 out/p1-rs/stock/lp.bin out/p1-kernel/link02 out/p1-camera/fence out/p1-camera/fence01
bash tools/camera/build.sh
# 在目标启动后
bash tools/camera/fence-test.sh "$serial"
```

## 真机回归

fence01 的 super.img SHA-256 为 b1072d5c9c565c02e8c3e75bad6ab11d150523e2b8fb63737379841524be8493。只刷 super，保留 A 槽与用户数据。首次启动 a293cbcd，installed.log 核验系统库摘要和实际加载路径。五轮各运行两种加载顺序以及一次 list，共 15 个独立进程。10 次检查两份对象均独立初始化并正常退出。5 次相机管理器释放成功，枚举空列表仍返回 7400101，进程按预期退出 2。camera_service PID 967、render_service PID 966 未变。脚本目前对空列表做精确断言，接通相机后应改用真实设备数校验。

用 [OHBili 离线测试包](ohbili-fit.md) 验证图形链路。video/run.log 在首次确认窗口焦点时提前退出，未计通过，后续观察到该进程在前台播放。video2/run.log 再测完整通过，MFC 中断 926、1091、1256，播放位置 17864 ms，1920×1080 二次渲染。两次横屏屏幕输出和 JPEG 边界均为 800/800，截图为 2400×1080。停止后 MFC 实例数归零。

同镜像重启 bde5e630，reboot.log 再次通过 5 组 15 个独立进程退出检查。回读 system_a 为 9afdcc42b8d52eccc4161c1d44edac6b35d334bc54685a1a02f11944e6eeb4bb，vendor_a、init_boot_a、LP、两个 DLKM 与 lwis01 一致。rotation.log 记录四向截图尺寸均正确，切换前后进程 2697，5 次点击、10 次 WebGL/WebGL2 恢复回读通过。测试后已卸载 DevProbe、恢复休眠，camera_service 和 render_service 仍为 1018、1017，24 个 LWIS 节点仍在。

## 尚未接入的相机服务

当前 vendor 含 libcamera_host_service_1.0.z.so，但 HdfDeviceServiceManager -query 无相机 host 服务。该库内的配置路径 /vendor/etc/hdfconfig/camera_host_config.hcb 在手机上不存在。对应源码 drivers/peripheral/camera/hdi_service/v1_0/src/camera_host_service.cpp 的 GetVdiLibList 需要从该文件读取非空 vdiLibList。现有 vendor 中没有发现匹配 GS201 LWIS 的相机 VDI。仍需接入主机服务和真实成像后端，并分别验证前后摄像头。
