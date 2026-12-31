# Panther 指纹 HDI 宿主候选

仅用于离线检查，生成目录中的文件不能直接装入系统。当前 vendor 的服务工厂会构造示例执行器。私有绑定测试的工厂只允许同进程预先采集一次真实显示属性，不能作为全局服务使用。

从仓库根目录执行以下命令。每次使用新的输出目录。

```sh
python3 -B tools/fingerprint/hdi/configure.py \
  out/trio2/gnss01/system.img out/trio2/gnss01/vendor.img \
  out/trio2/gnss-hdi/hc-gen out/trio2/fp-config-check
python3 -B -m unittest discover -s tests -p 'test_fingerprint_configure.py'
```

若要在已校验的相机宿主之后追加指纹宿主，在生成命令末尾加入 `--after-camera out/trio2/camera-config01`。独立候选分配索引 11，组合候选保留相机索引 11 并使用 12。组合模式只处理公共的 HCB 和 devhost 配置，不复制相机私有配置或库。

脚本读取本地 ext4 镜像，用 hc-gen 反编译、编译并逐字节核对 HCB，验证旧宿主顺序和配置未变。输出目录包含 HCB、反编译 HCS、init 配置和 `candidate.json`。其中 `baseline` 反映输入镜像，`output_sha256` 标记候选文件。脚本不写镜像、不启动服务。

## 全局接入顺序

1. 参考 `vendor/hihope/tablet_core_system/hdf_config/uhdf/device_info.hcs:541–553`，HDF 的 `fingerprint_auth_host` 宿主使用专用账户。system 镜像的 UID、主 GID 和组 ID 均为 1115。候选的设备节点使用 policy 2、priority 200，加载 `libfingerprint_auth_driver.z.so` 并声明 `fingerprint_auth_interface_service`。
2. 系统驱动 Bind 经服务端 stub 的 `IFingerprintAuthInterface::Get(true)` 解析服务工厂及对象。全局流程还需 HDF 正常 Init 设置设备类别、注册和发布。私有 Bind 测试只验证了本地分发路径。
3. `/system/etc/init/useriam.cfg` 启动 `sa_main /system/profile/useriam.json`。SA 943 的 `libfingerprintauthservice.z.so` 使用 HDI v2.0 代理。服务可用时应由 `fp-hdi discover` 同时验证名称、接口描述符、远端实例和版本。
4. UserAuth 还要求真实执行器信息、可信注册完成和指令回调。当前属性实现拒绝这些入口，不能据此声明支持录入或认证。

现有隔离读取程序需要私有挂载和降权，无法在 UID 1115 下直接使用。应先具备受支持的硬件访问路径和真实可信执行器，再评估全局接入。不要将宿主改为 root 或把 Goodix 直接返回值当作 UserAuth 签名结果。

## 私有 UID 1115 验证

仅在已授权的开发机上，由主机指定 USB 设备。使用新的本地输出目录。

```sh
bash tools/fingerprint/hdi/build-bind.sh out/trio2 out/trio2/fp-host-check
bash tools/fingerprint/run-display.sh "$serial" out/trio2/fp-host-check host
```

`fp-host` 在私有挂载命名空间内临时覆盖服务库，仅用于当前进程树。父进程保留挂载和读取板级信息所需的权限。子进程在自己的挂载命名空间中用只读空目录遮住 Android 运行库，清空附加组，切换到 1115:1115，清零并回读进程能力。它用 openat 实际检查目录和已知文件均无法打开，再加载服务。宿主没有 Android 库或设备描述符。双方只通过预先创建的单向 SOCK_SEQPACKET 连接交接一次显示类型。宿主检查 SO_PEERCRED、父进程 PID、消息长度及 EOF，收到非 Panther 类型时拒绝输出。坐标和半径来自同版 CP3A 的静态配置。

运行脚本将独立查询结果与受限宿主的结果比对，检查释放、挂载恢复、库摘要及 Goodix 引用数。只有本地 HDI Bind、执行器列表和 SENSOR_INFO 属性被调用。此测试不启动全局 HDF 宿主、不代表系统 SELinux 域已验证，也不执行用户认证或指纹录入。

## 私有 Binder 跨进程属性验收

```bash
bash tools/fingerprint/hdi/build-pair.sh out/trio2 out/trio2/fp-pair03
bash tools/fingerprint/run-display.sh "$serial" out/trio2/fp-pair03 pair
python3 tools/fingerprint/hdi/check_pair.py out/trio2/fp-pair03/display.log
```

使用新输出目录。启动器先创建私有挂载命名空间和独立 binderfs，核实新节点与系统 Binder 的设备号不同，才启动两个进程。UID 1115 宿主沿用只读属性交接流程，通过新 Binder 的上下文对象把一次版本查询和两次执行器枚举请求转交给已安装的指纹驱动。UID 1000 测试客户端通过系统生成的代理读取版本和执行器列表，随后检查私有执行器对 GetExecutorInfo 的拒绝响应，并通过两次枚举返回的代理分别请求无模板 ID 的 SENSOR_INFO。控制套接字仅传递就绪和完成通知，属性与死亡通知均走 Binder。

验收脚本核对驱动三次分发、服务返回列表及执行器处理请求时由 IPCSkeleton 报告的调用 UID、PID 与客户端进程一致。还要求两次枚举指向同一远程对象、两次读取结果均与独立的原厂属性查询一致，驱动释放后客户端收到一次执行器死亡通知，两个进程正常退出，私有挂载已解除。UID 1000 是测试客户端的实际身份，测试没有启动 UserAuth 服务或向全局 HDF 注册。死亡通知只验证远端对象的生命周期，不表示已经接通认证结果回调。

同一宿主在生命周期内保留一个只读执行器。首次枚举绑定调用进程，后续枚举和属性查询只接受同一 UID 和 PID。阶段 3 表示已枚举，阶段 4 表示已读取属性，再次枚举不会回退阶段。宿主只保留一次原厂查询的快照，不在 Binder 线程内重新启动 HAL。显示硬件发生变化时需要重新建立宿主。

按 fingerprint_auth_all_in_one_executor_hdi.cpp 中的 GetExecutorInfo 调用约定，未取得可信身份时不得返回成功。私有端点必须记录拒绝，客户端必须观察到非零返回且所有输出为空。测试不调用 OnRegisterFinish、RegisterSaCommandCallback 或任何凭据接口。早期 fp-pair02 只验证过一次枚举和一次属性读取，旧日志仅供测试用例按 legacy=True 回看。

## UserAuth 与 PIN 远端接口检查

```bash
bash tools/fingerprint/hdi/build-iam.sh out/trio2 out/trio2/fp-iam03
bash tools/fingerprint/hdi/run-iam.sh "$serial" out/trio2/fp-iam03
```

使用空闲的新输出路径。构建仅链接从目标系统镜像校验提取的 OHOS 库。设备端只上传一个探针，核对代理和依赖的 SHA-256 后，查询 HDF 服务列表及接口描述符。只有服务名唯一且描述符查询匹配或为空才按名获取远端对象。发现重复、冲突或查询失败时拒绝继续，缺席时不请求启动。UserAuth 4.1 的生成代理复用 4.0 的 GetVersion_，以远端返回的主、次版本为准。

实机 fp-iam01 和 fp-iam02 显示 UserAuth、PIN 均已列出，两个描述符查询成功但列表全空。fp-iam02 按准确服务名取得代理，远端分别返回 4.1 和 3.0，rc 均为 0。指纹服务未列出，记录 FP_HDI_ABSENT。IAM_QUERY_COMPLETE 只表示查询完成。fp-hdi discover 共用相同的服务发现判据，并核对本地代理接口描述符和远端 2.0 版本。

### 仍需可信端支持的接口

- 已校验 CP3A 原厂组件的导出方法。Android V3 的 BpSession::enroll 接收 HardwareAuthToken，BpSessionCallback::onAuthenticationSucceeded 返回标识与 HardwareAuthToken。Google 扩展 BpFingerprintExt::onPreEnroll 的参数是 ICalibrationCallback。该方法用于校准，无法提供用户身份凭据。厂商 HIDL 的通用 sendCommand 没有已核对的凭据适配契约，不调用。
- OHOS 的 FingerprintAllInOneExecutorHdi::MoveHdiExecutorInfo 要求真实传感器和匹配器标识、角色、认证类型、安全等级、模板访问等级及公钥。GetVersion_ 成功无法证明这些条件已经满足。现有 UserAuth 和 PIN 服务的直接 ELF 依赖未见 Android Gatekeeper、KeyMint 或 Goodix。这一观察仅覆盖当前镜像和已提取组件，无法排除其他厂商接口。
- 仍需厂商支持的可信用户验证及挑战绑定接口，以及能核验原厂认证结果、绑定 OHOS 用户及调度并产生 UserIAM 可验证结果的执行器。此探针不调用 AddExecutor、GetSignedExecutorInfo、录入、认证、模板或用户信息接口。专项测试使用已固定原厂包的真实导出符号核对参数类型，检查探针的 HDI 代理导入限于 GetVersion_。

## 屏下指纹的面板读数

```bash
bash tools/fingerprint/build-display.sh out/trio2 out/trio2/fp-panel02 panel
bash tools/fingerprint/run-display.sh "$serial" out/trio2/fp-panel02 panel
```

使用新目录，运行时保持亮屏、显示模式稳定、局部高亮关闭。该模式不会主动唤醒或点亮屏幕。原来的 display、host、pair 等模式仍使用单独的面板型号查询。

panel 模式在 CP3A 原厂 getDisplayType 之外仅调用三个 HalUtils 导出方法。隔离进程只读挂载下表中的三个额外属性文件，以 UID 1000 获取原厂读数并独立解析原始字符串。HAL 读失败时也可能返回 0，因此原始节点不可读、解析失败、刷新率或工作频率为 0 时均拒绝输出。脚本在运行前后核对相同节点的值、局部高亮状态和 Goodix 驱动引用数。未暴露背光设备目录、序列号、传感器设备、输入或 Trusty。

| CP3A 导出方法 | 只读内核属性 | fp-panel01 亮屏实测 |
|---|---|---|
| getDisplayRefreshRate | /sys/class/backlight/panel0-backlight/state | 90 Hz |
| getDisplayOpRate | /sys/devices/platform/exynos-drm/primary-panel/op_hz | 90 Hz |
| getDisplayHbmMode | /sys/class/backlight/panel0-backlight/hbm_mode | 0 |

实机记录为 PANEL_STABLE。前后局部高亮均为 0，最大超时为 3000 ms，未发现 local_hbm_delay_frames 节点。原厂 CP3A vendor build.prop 启用 HAL 控制局部高亮，标注达到峰值亮度需要 2 帧。峰值亮度等待帧数与动态延迟控制是两个配置，不能用前者补全缺失节点。这次结果确认 HAL 可以读取当前显示档位，无法证明物理面板实刷 90 Hz、局部高亮已经触发或指纹采集可用。
