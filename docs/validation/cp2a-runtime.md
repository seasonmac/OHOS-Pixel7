# Pixel 7 原厂 CP2A 用户态与真机验证

## 输入和复测

使用服务器 ~/github/pixel7-ohos-port/recovery 的 panther-cp2a.260705.006-factory-ed94a24e.zip。旧厂商目录里的 Goodix、g7.app 和相机 APEX 与原厂包摘要不同，禁止混用。运行库在私有目录解包，不随仓库发布。

在 Linux 上用 Python 3.11+ 和 debugfs 提取，保持 cp2a.py 与 cp2a.sha256 在同一目录。第二次提取的 131 个文件与首次逐个相符，SHA256SUMS 文件的 SHA-256 为 76f49ae90e2af28a2468ddf7577261b61a1590b21d72bc74ee6e02c33e14743d。镜像来源包括 vendor、system、相机 APEX 和网络共享 APEX。移回 Mac 时把 stage 放到 out/cp2a 下，将 config 的内容放在 out/cp2a 根目录。保留仓库中的 tools/camera/hwl_config.py 和 tools/gnss/cp2a-radio.sha256 相对路径。

```sh
python3 tools/peripherals/cp2a.py "$factory" stage config
```

Mac 使用 Android NDK 30.0.16248370 和 USB HDC。目标为 panther，内核 6.1.162。

```sh
bash tools/peripherals/pack-runtime.sh out/cp2a
bash tools/peripherals/runtime.sh "$serial" out/cp2a
HWL_LOCAL_SENSOR=1 bash tools/camera/hwl.sh "$serial" out/cp2a --binderfs
```

## hdr01 基线

真机启动 23855815-64f8-41f9-b707-f2723b8a2554。out/cp2a/isolated.log 中 Android linker64 --list 对 lhd、gpsd、scd、Goodix 服务、相机 provider 均返回 0。系统没有 /linkerconfig/ld.config.txt，使用显式私有库路径。--list 未启动服务。GPS HAL 通过三轮接口表校验，112 字节、13 项地址匹配。Goodix 的 libgf_hal.so 和相机 liblyric_hwl.so 在无设备节点的独立根目录、UID 65534 下以 RTLD_NOW 加载成功，符号来自对应库，未调用认证和相机入口。

相机 HWL 单独调用工厂入口时，首轮缺属性触发探针进程 SIGABRT。按 /proc/bootconfig 提供 gs201 和 2 后，第二轮提示缺少构建类型。两次前后 camera_service、render_service 和系统启动 ID 保持不变。相机调参映射与实测见 [相机记录](camera-hdi.md)。

GNSS 首轮在 Android 唤醒锁等待 vndservicemanager，见 out/cp2a/binder.log。仅给 lhd 使用的临时兼容库通过 /sys/power/wake_lock 和 wake_unlock 取得和释放有时限的真实内核唤醒锁。LHD 锁获取与释放均返回 0，随后看到 bbd_control、ttyBCM 打开与 PassThru=1，接收机 nstandby 由 0 变为 1，结束恢复为 0。进程由 12 秒超时停止，未启动 gpsd、未请求定位。

## fth-pps01 刷写后

[增量构建和启动](fingerprint.md#临时绑定和-fthpps-增量镜像)已完成。刷写前后 system_a、init_boot_a、boot_a、vbmeta_a 均一致。A 槽已解锁、状态成功，super 分区大小 0x1fc800000，保留 hdr01 回退镜像，未清除 userdata。

当前镜像包含触摸与 PPS 驱动。上层服务继续使用临时目录实验。GNSS 通过了 [接收机握手](gnss.md)，相机和 Goodix 的应用接口仍缺失。
