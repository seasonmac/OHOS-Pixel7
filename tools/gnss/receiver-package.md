# Pixel 7 CP2A 离线接收机包

这是可选的短时接收机诊断入口。目录中没有 init 配置或开机任务。安装文件和执行 check 均不会启动 lhd、gpsd、定位或网络。包复用 session.sh 的私有环境和正式路径适配库。当前版本只向测试进程内的厂商接口交付回调，尚未将系统 gnss_interface_service 的常驻进程接入该私有环境。

## 本地构建

需要已提取的 CP2A 私有目录、Android NDK 30、Android SDK 35、OHOS SDK 23、debugfs 和本地 OHOS vendor.img。输出目录必须尚不存在。以下命令在仓库根目录运行。

```sh
python3 -B tools/gnss/package_receiver.py out/cp2a ../out/rcp01/candidate/vendor.img out/trio2/receiver-check04
python3 -B -m unittest discover -s tests -p 'test_gnss_*.py'
```

构建时重新编译唤醒锁、离线传感器和 RIL 接口、日志过滤、隔离入口、厂商适配库、测试程序及 gps-client。build-session.sh 校验固件、配置、CP2A 库和兼容层。package_receiver.py 区分 Bionic 和 OHOS 的依赖，递归检查 ELF64 AArch64 的 DT_NEEDED，并显式纳入 dlopen 和 LD_PRELOAD 入口。receiver-vendor.sha256 固定 17 项 /vendor/panther 运行库和链接器，以及 1 项 GNSS HDI 实现。静态依赖检查无法覆盖所有运行时符号、设备权限或固件状态。

输出的 manifest.json 记录文件摘要和依赖关系。vendor/bin/panther_gnss 仅包含 receiver、session-control.sh、gps.tar 和 SHA256SUMS。gps.tar 包含私有厂商二进制，只留在本地忽略目录，勿提交或发布。

## 只读检查

将四个文件放在同一私有临时目录，在设备的该目录以 root 运行 `sh ./receiver check`。无参数等同 check。入口只检查平台、内核、清单摘要和关键节点权限，不解包、不写节点。成功标记为 `receiver_package=verified`。检查前应使用构建时的 manifest.json 核对 SHA256SUMS 自身及入口摘要。

也可执行 `bash tools/gnss/check-package.sh "$serial" out/trio2/receiver-check04`。该脚本比对本地清单、上传和核验四项文件，执行 check，随后在临时目录只解出 adapter-probe 和 vendorGnssAdapter.so，使用 --check-loader 校验系统加载器返回的表。不会调用接收机启动接口。退出时移除临时文件。

## 已安装环境下的显式会话

仅在另行获准测试后执行。安装目录为 /vendor/bin/panther_gnss，root 属主，目录和 receiver 权限 0700，其余文件 0600。临时副本不允许 run。正式入口 `/vendor/bin/panther_gnss/receiver run 15` 限时 1 至 60 秒。入口在 /data/local/tmp 下排他创建会话目录，先检查接收机空闲状态，随后使用独立挂载与网络命名空间。固件配置和厂商存储位于私有 tmpfs。会话结束后执行原有待机恢复检查并删除会话目录。若目录已存在则拒绝启动，避免干扰其他会话。

设备端退出成功表示会话基本检查通过。保留过滤后的标准输出，再用 `python3 -B tools/gnss/session_result.py session.log --adapter 1` 验证完整状态流、星报、清理与恢复。client_exit=19 表示空星表，18 表示有星未定位，0 表示收到了有效定位。不可将空星表解读为定位通过。程序不导出经纬度、卫星标识或 NMEA。
