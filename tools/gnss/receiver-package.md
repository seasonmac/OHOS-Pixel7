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

## 系统 HDI 按需接入候选

上述四文件包用于独立诊断。加 `--broker` 时另行生成系统适配库和单次监听器。系统镜像需已有 location_host 与 gnss_interface_service 注册配置。下列命令只离线构建，不修改源镜像。

```sh
python3 -B tools/gnss/package_receiver.py --broker out/cp2a ../out/rcp01/candidate/vendor.img out/trio2/receiver-broker03
bash tools/gnss/build-broker-check.sh out/trio2/gnss-ipc01
```

接入版目录包含 /vendor/bin/panther_gnss/broker（root、0700）和 /vendor/lib64/vendorGnssAdapter.so（root、0644）。打包清单将外部厂商库的摘要也纳入校验。临时目录直接 check 若仍看到老的系统适配库，将按预期拒绝。gps.tar 内仍保留直连适配库供显式 run 独立诊断，系统适配库只在 HDI start 时连接监听器，没有 fork、exec、waitpid 或 kill 引用。

接入版没有开机监听器。需要测试时由 root 显式运行 `/vendor/bin/panther_gnss/receiver serve`，等待一次合法请求后自动退出。serve 本身不会启动接收机。HDF 宿主的身份和权限维持不变，未运行监听器时 start 失败，不会回退到直接启动子进程。每次新会话都需重新启用监听器。

1. 仅在 enable 后的正常类别 start 调用中，适配库连接本地 SOCK_SEQPACKET，双方通过 SO_PEERCRED 核对 UID 0 和 location_host UID 1022。请求仅含协议标记和 1 至 60000 毫秒的间隔。监听器不接受命令、程序名、路径或来自对端的文件描述符。
2. 监听器将已连接的端点传给固定的会话入口。设备和包前置校验通过后，原有 runner 创建隔离环境，lhd 和 gpsd 不继承此端点。gps-client 经 FD 3 直接向系统适配库交付真实状态、星表及定位回调，监听器不解析位置。普通配置和 enable 均不触发会话。
3. HDI stop 经同一端点传到客户端。客户端取消订阅、停止并清理，控制脚本结束私有守护进程并检查待机状态。只有客户端成功退出且外层恢复检查通过，监听器才回复 STOPPED。未按时收到 STOP、断开、异常回调或恢复失败均不能算作正常停止。客户端等待 STOP 的上限为 60 秒，另有外层 watchdog。冷启动和停机的适配库等待时间分别为 14 和 28 秒，实际系统调用方的超时仍待核对。

## 仅 IPC 复测

将单个 broker-check 放到设备临时目录，以 root 执行 `timeout -k 1 12 ./broker-check`。程序只依赖 libc，使用独立的进程专用抽象 Unix 地址。一个子进程将 UID/GID 切到 1022，另一个在私有 mount 和 net 命名空间下经 shell 与 timeout 交接 FD 9 到 3。不会访问 GNSS 设备或注册 HDF 服务。

真机记录 out/trio2/gnss-ipc01/ipc.log 中 ipc_worker 和 ipc_client 均为 0，broker_ipc 为 verified，receiver 为 off。该项覆盖真实内核凭据及跨命名空间的控制包往返。主机测试额外检查非法请求、未授权连接、失败恢复、空星表、状态顺序及停止确认。两者均无法代替系统 HDI 完整启停、真实搜星和位置回调验证。

## gnss01 的 vendor.img 增量候选

在仓库根目录执行，输出目录须不存在。此构建只写新的 vendor.img，不重打包 super 或操作设备。基线为已包含 GNSS HDI 注册的 gnss01。只接受固定的 receiver-broker02 和 receiver-broker03 清单摘要。输入目录使用包根目录。下面保留旧版候选的复现命令。

```sh
export PATH="/usr/local/opt/e2fsprogs/sbin:$PATH"
python3 -B tools/gnss/hdi/test_broker_image.py
python3 -B tools/gnss/hdi/broker_image.py out/trio2/gnss01/vendor.img out/trio2/receiver-broker02 out/trio2/gnss-broker-img
```

脚本在临时副本中通过 debugfs 写入，使用基线最后写入时间固定 ext4 时间戳。写入前后均运行 e2fsck -fn 并对全树做内容、符号链接、权限、属主和安全标签比对。唯一允许的变化是新增 /vendor/bin/panther_gnss 目录及其 5 个文件，替换 /vendor/lib64/vendorGnssAdapter.so。HDF 注册配置与 18 项外部依赖逐个校验。没有新增 init 配置，接收机仍需手动 serve 和有效 HDI start。

旧版 receiver-broker02 来自 7b61bec。本机构建使用 e2fsprogs 1.47.4，两次构建经 cmp 比对一致。vendor.img 的 SHA-256 为 `54ddf4b7c51dd40767b4adaffc397d9201123fab5555e8843b665800d64e3558`。镜像容量保持 268431360 字节，扣除保留块后剩余 89501696 字节，可用 inode 65047 个。详细差异见输出目录中的 broker.json。以上结果仅覆盖离线镜像，不包含刷写、启动和系统回调验收。

## receiver-broker03 的权限和清理

正式部署时应由 location_host 加载镜像内的代理版适配库。仅在检查工具的挂载命名空间覆盖库不会影响已运行的系统宿主。serve 和 HDI 宿主必须处于同一网络命名空间，抽象 Unix 套接字按该命名空间隔离。serve 需 root 和创建私有挂载、网络命名空间的能力，宿主仍使用 UID 1022，不授予挂载权限。

新版本在实际挂载之前核对私有工作目录权限、FD 9 的调用方 UID 和连接状态。代理会话从私有工作目录调用 gps-client，不再覆盖 /vendor/bin。若任一守护进程未正常启动，会在调用 HAL 前失败。提前退出和正常停止共用清理逻辑，按本次工作目录的完整映射路径检查 PID，发送 TERM 后再次检查，仍存活才发送 KILL。等待两个带超时的启动进程结束后，外层控制脚本才核验待机状态。

```sh
export PATH="/usr/local/opt/e2fsprogs/sbin:$PATH"
python3 -B tools/gnss/hdi/broker_image.py out/trio2/gnss01/vendor.img out/trio2/receiver-broker03 out/trio2/gnss-broker-img03
```

新版离线镜像 SHA-256 为 `c45fa8f172a3082802fadee28f570033b209feab355343da81a0469428b06a50`。其内容与旧版只在 gps.tar 和 SHA256SUMS 发生变化。启动入口、系统适配库及 HDF 配置均保持一致。

## receiver-broker04 真机短时测试

使用 [隔离 HDI 复测步骤](../../docs/validation/gnss.md#37de4ab3-隔离-hdi-真机接收机启停)。check-package.sh 默认不启动接收机，显式 --session 才会启动真实硬件、访问位置并测试停止。该模式将服务实现和接收机代理置于同一私有网络命名空间内，调用方在注册回调前降权，运行期间不会更改系统宿主。新版在退出后按名称释放本次会话的定时锁，缩短等待时间。旧接入包仍可从已归档目录构建对应镜像。

## receiver-broker06 系统服务候选

在新目录构建。不带 --patched-service 的默认构建仍使用原服务。完整候选组合使用以下命令。

```sh
export PATH="/usr/local/opt/e2fsprogs/sbin:$PATH"
d=out/trio2/receiver-broker06
GNSS_BROKER_MODE=multi python3 -B tools/gnss/package_receiver.py --broker --patched-service out/cp2a ../out/rcp01/candidate/vendor.img "$d"
python3 -B tools/gnss/hdi/broker_super.py out/trio2/gnss01 ../out/jsvm01/rollback/lp.bin "$d" out/trio2/gnss-broker-super06
(cd out/trio2/gnss-broker-super06 && LC_ALL=C shasum -a256 -c SHA256SUMS)
```

broker06 将通过客户端退出验证的 GNSS HDI 服务库和适配库放到 vendor/lib64，服务库按原路径、权限和安全标签替换。基线仍需原版服务摘要，接收机包清单校验新版摘要。没有新增 init 启动项。即使刷入此镜像，仍需手动启动代理。单次 receiver serve 行为保留。要在已安装的候选上显式开启连续监听，在同一个 shell 执行 sh /vendor/bin/panther_gnss/receiver check 成功后运行 /vendor/bin/panther_gnss/broker --multi。代理在有效 Start 前不启动硬件，单次运行期间关闭监听，清理后重新接收请求。SIGTERM 请求停机并等待清理。

以下操作只用于尚未刷入候选的 gnss01。第一项为私有配置检查。后两项会中断定位，临时重启系统 location_host，并在芯片服务挂载空间覆盖两个库。check 不请求位置，twice 会短时访问真实位置两次。输出仅包含状态、时间、数量及进程信息。

```sh
bash tools/gnss/check-package.sh "$serial" "$d" --binder-check
bash tools/gnss/hdi/trial.sh "$serial" "$d" check
bash tools/gnss/hdi/trial.sh "$serial" "$d" twice
```

脚本要求唯一指定的 USB panther、匹配的原厂库和配置、空闲接收机。通过目标挂载空间和进程映射核对库，结束后恢复原宿主配置并复查待机。若未出现 system_restored=1，先检查宿主与挂载状态并保留打印的 trial_dir。详见[真机记录](../../docs/validation/gnss.md)。

## broker12 可选开机监听

```sh
d=out/trio2/receiver-broker12
GNSS_BROKER_MODE=multi python3 -B tools/gnss/package_receiver.py --broker --patched-service out/cp2a ../out/rcp01/candidate/vendor.img "$d"
python3 -B tools/gnss/hdi/broker_super.py --managed out/trio2/gnss01 ../out/jsvm01/rollback/lp.bin "$d" out/trio2/gnss-broker-super12
(cd out/trio2/gnss-broker-super12 && LC_ALL=C shasum -a256 -c SHA256SUMS)
```

默认仍为手动启动。--managed 接受 broker07、10、11 和 12 清单，增加 vendor/etc/init/panther_gnss.cfg，开机完成后启动一次 broker --multi。监听进程以 root 运行，隔离挂载和网络需要 SYS_ADMIN，访问 power_host 持有的唤醒锁节点及申请唤醒锁使用 DAC_OVERRIDE 和 BLOCK_SUSPEND。等待请求时阻塞，收到经校验的 location_host 请求后才启动接收机。客户端上限 60 秒，外层进程组看门狗 105 秒，清理检查失败时退出。此配置尚未刷写，init 权限、自动启动、空闲待机和重启后的双轮启停需另行验证。手动临时挂载复测沿用 broker06 的 trial.sh。

在 gnss01 上执行 `bash tools/gnss/hdi/trial.sh "$serial" "$d" caps`，在私有子进程中限制能力集，对照旧版与修正后的权限。此模式不重启系统服务，不请求定位。twice 模式也将代理限制到上述三项能力，从根目录启动，仍会重启 location_host 和短时启用接收机。

当前 --patched-service 会依次应用 gnss-death.patch 和 interval.patch。broker06、07 对应历史产物，新的构建请用 broker12 目录。在 gnss01 上执行 `bash tools/gnss/hdi/trial.sh "$serial" "$d" interval`，将临时重启 location_host 并短时启用接收机两轮。第一轮请求 2000 ms，Stop 和 Disable 后第二轮只 Enable 和 Start，检查代理实际收到的两个值。代理日志不记录坐标，间隔参数不代表实际位置回调频率。

## 限时结束和重开验证

正式版本保持 60 秒上限。到期后 HAL 清理与外层恢复均成功才确认正常结束。重复收到到期标记、未收到恢复确认或进程异常仍视为错误。下一轮需要显式发起 Start。下面的缩短时间版本仅用于真机测试，expiry 模式只接受指定的 8 秒版本清单，镜像构建拒绝该清单。会临时重启定位宿主，两轮短时访问接收机。

```sh
d=out/trio2/receiver-broker11-8s
GNSS_BROKER_TEST_SECONDS=8 GNSS_BROKER_MODE=multi python3 -B tools/gnss/package_receiver.py --broker --patched-service out/cp2a ../out/rcp01/candidate/vendor.img "$d"
bash tools/gnss/hdi/trial.sh "$serial" "$d" expiry
```

第一轮等 15 秒再发出 Stop，此时应已收到关闭状态。第二轮显式重开，4 秒后主动停止。核对同一宿主和代理、两次 client_exit=0、STOPPED、RESTORED 和最终 system_restored=1。仅 gps-client 采用 8 秒测试时限，正式与测试包的适配库相同。
