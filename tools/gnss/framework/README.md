# gnss01 定位事件钩子离线核查

在仓库根目录运行 `python3 -B tools/gnss/framework/audit_hooks.py out/trio2/gnss01`。
检查器只读原始 ext4 镜像，依赖 e2fsprogs 的 debugfs，可用 DEBUGFS 指定。
`python3 -B tools/gnss/framework/test_hooks.py` 同时检查跨块扫描、版本变更和新增注册符号。没有本地镜像时跳过镜像测试。

在脚本固定的 gnss01 system 和 vendor 镜像中，未发现为位置内部事件注册的记录者。框架仍会把坐标转换成字符串并传给进程内钩子。检查范围仅覆盖这两份镜像及这条调用路径，未检查运行时加载的外部模块、压缩包内的代码、其他日志或应用存储。任何镜像变化均需重新审查，不能只更新摘要。检查器验证已审阅的字节和符号数量，下面的控制流分析需要人工复核。

## AArch64 调用链

提取到独立临时目录，其他文件路径见脚本 LIBS。

```sh
work=$(mktemp -d)
debugfs -R "dump /system/lib64/liblbsservice_gnss.z.so $work/gnss.so" out/trio2/gnss01/system.img
```

SDK 23 的 llvm-objdump -d、llvm-nm -D 和 llvm-readelf -r 可复核以下虚拟地址、导入和重定位。

1. liblbsservice_gnss.z.so 的 ReportLocation 在 0x68270 至 0x682ac 组装经纬度等字段，再调用 WriteLocationInnerEvent。
2. liblbsservice_common.z.so 的 initializer_list 重载入口 0x26fc0 跳转到 0x2b000，将键和值拆成向量，在 0x2b0b0 经 0x271ec 转入 0x395e0。0x3965c 传 stage 15，0x39664 调用 HookUtils::ExecuteHook。
3. ExecuteHook 从 0x26e28 进入 0x38af4，按需创建 locationHookMgr，0x38b48 调用 HookMgrExecute。失败日志 0x38b8c 的格式串地址为 0x13ad4，动态业务参数只有阶段和返回码。
4. libbegetutil.z.so 中 HookMgrCreate 在 0x12884 初始化空链表。HookMgrExecute 在 0x1274c 查找阶段，未命中从 0x12750 跳至 0x12760 返回 -1000，不会执行 0x12780 的回调遍历。

## 注册检查

- system 中 RegisterHook 的定位专用符号、GetLocationExtHookMgr 和 locationHookMgr 各一处，全部位于 liblbsservice_common.z.so。vendor 中均无命中。
- common 的 RegisterHook 入口 0x270d4 跳到 0x38bb0。唯一调用 HookMgrAdd 的位置是该函数内的 0x38c04。未发现内部调用 RegisterHook 的分支或函数指针重定位。GNSS 和 locator 导入的 LocationProcessStage 方法均为 ExecuteHook。
- 裸 system 中 HookMgrAdd 前缀共 18 处，包含 AddEx。按命中偏移除以 4096 后用 debugfs 的 icheck、ncheck 映射，归属 common、libbegetutil、init、五个 spawn 程序、三个 init 模块、libsys_installer 和 libupdater_shared。其余组件均未引用定位钩子管理器的名字或获取接口。

## 限时接收机的框架状态候选补丁

`session.patch` 是独立候选，已隔离链接并装入实验镜像，未加入常规构建。只处理 Pixel 7 普通定位的关机状态。网络、搜星、批处理、诊断和 60 秒限制均保持原行为。无卫星或无有效定位时不会补造定位结果。现有上游 ReportLocation 在收到定位后仍可能调用 SendDummySvInfo，应用层显示的卫星数不能替代 HDI 原始计数。

上游 GnssEventCallback::ReportGnssWorkingStatus 调用空的 GnssAbility::ReportGnssSessionStatus。gnss01 的 liblbsservice_gnss.z.so 文件偏移 0x79710 处回调指针为 0x68974，0x689b8 调到 0x2f12c 的空实现。StartGnss 成功后 0x39e8c 将会话状态设为 1，后续启动在 0x39be0 检查该值并跳过。正常 StopGnss 成功才在 0x3a4f4 写入 2。接收机自行到期时，仍注册的应用会留下过期的运行标记。

候选补丁只对 `ohos.boot.hardware=panther` 生效。收到 ENGINE_OFF 后记录需要清理，不从回调线程调用 HDI，不处理临时 SESSION_END。SubAbility::HandleAddRecord 使用 UID、名称和 UUID 去重。新增工作记录经过开关及权限检查后，先通过 StopGnss 等待接收机清理确认，再允许显式 StartGnss。已有记录仍需取消后重新订阅，未实现自动重试或延长时限。若工作状态回调完全缺失，补丁不能单独发现通道断开。

从仓库根目录运行下列命令。输入目录应包含原始 `base/location/location/services/location_gnss/gnss/source/gnss_ability.cpp`，可通过 GNSS_FRAMEWORK_SOURCE 指定。输出目录必须尚不存在且位于输入树之外。

```sh
export GNSS_FRAMEWORK_SOURCE=out/trio2/gnss-framework/reference
python3 -B tools/gnss/framework/test_session.py
python3 -B tools/gnss/framework/stage_session.py --product panther "$GNSS_FRAMEWORK_SOURCE" out/trio2/gnss-standalone17/session-candidate
```

测试直接编译隔离副本中的状态回调、请求处理、启停和使能查询方法，使用本地状态接口替代平台依赖。覆盖权限拒绝、清理失败、新增和撤销请求、同步回调抢先返回、禁用状态及其他设备。缺少匹配源码时跳过编译测试。已完成平台目标隔离编译。完整 OHOS 构建、定位服务参数读取权限和应用多订阅仍需单独验证。

### 单目标编译与镜像

在保留 panther 编译中间文件的 Linux 服务器上，从临时目录运行。需要同目录下的 build_session.py、stage_session.py 和 session.patch。第一个参数是含 out/panther 的源码根目录。第二个参数须为源码树外的新目录。脚本固定 gnss01 库和上游源码哈希，读取 Ninja 编译和链接规则，只重编 gnss_ability.cpp。用 Clang 虚拟文件系统覆盖该编译单元以保持原文件名，重定向目标、依赖文件和 ThinLTO 缓存。独立链接的对照库与候选库均未添加平台 mini-debug 段，不能拿整文件哈希与已打包的原库比较。

```sh
python3 -B build_session.py "$OHOS_SOURCE" "$PWD/work"
sha256sum work/{baseline,candidate}/liblbsservice_gnss.z.so
```

取回两份库到 out/trio2/gnss-standalone17 下同名子目录。候选整文件哈希 888c26fb603ab94e43ae2be2f43474185d2595be8a9333c898fd4880731deae4，两次独立编译字节一致。打包脚本严格匹配 broker12 的原始镜像、分区元数据和该候选。比较全部 /system 文件内容、文件类型、属主、权限和安全标签，仅接受目标库内容变化。

```sh
d=out/trio2/gnss-standalone-super17
PATH="/usr/local/opt/e2fsprogs/sbin:$PATH" python3 -B tools/gnss/framework/session_super.py out/trio2/gnss-broker-super12 ../out/jsvm01/rollback/lp.bin out/trio2/gnss-standalone17/candidate/liblbsservice_gnss.z.so "$d"
(cd "$d" && LC_ALL=C shasum -a256 -c SHA256SUMS)
```

## 首次订阅前的只读发现检查

候选 liblbsservice_gnss.z.so 的动态导出只有 __cfi_check。装载时 GnssAbility::GetInstance 会构造单例、投递 INIT_HDI 和注册系统能力，未导出独立创建回调对象的工厂。现有私有 Binder 只有 IGnssInterface，缺少定位框架所需的服务与设备管理器。因此下面的探针仅验证必要的发现条件，不装载候选框架，不声称完成真实框架回调验收。

```sh
GNSS_DISCOVERY_ONLY=1 SYSTEM_IMG=out/trio2/gnss01/system.img bash tools/gnss/hdi/build.sh out/trio2/gnss-framework/discovery
python3 -B tools/gnss/framework/test_discovery.py
# 由设备操作者执行。脚本会重新构建并校验设备上的系统运行库。
bash tools/gnss/framework/discovery.sh "$serial"
```

探针按 locationsa.cfg 降为 gps 用户和组 1021，附加组 shell、netsys_socket，未模拟 SA 的权限令牌和 SELinux 域。它读取板名与 GPS 支持参数，按 GnssAbility::IsDeviceLoaded 的逻辑查找 location_host 下的 gnss_interface_service。只对已发布的服务调用默认 Get() 和 GetVersion()，不调用 LoadDevice、注册回调、切换定位或启停接收机。

结果位于 out/trio2/gnss-framework/discovery/discovery.log。退出码 10 表示降权失败，11 表示服务未列出，12 表示默认代理或版本不符，13 表示定位宿主的设备清单未列出 GNSS，14 表示参数检查失败。AGNSS 和围栏的存在性单独报告，不计作独立卫星定位通过条件。

panther 的 location_host 预加载 GNSS，未配置 AGNSS 与围栏。原逻辑在两项扩展缺失时仍可执行 EnableGnss，但新增订阅会重复连接、注册死亡通知并请求加载缺失设备。session.patch 对 panther 只检查普通 GNSS 和本地回调是否就绪，保留预加载设备，跳过两项扩展。该改动不提供网络辅助，也未证明空星表由重复连接造成。

### 可选的异常停止恢复补丁

`stop_recovery.patch` 是在候选 17 的 `session.patch` 之后应用的独立补丁。默认构建未启用，现有镜像不含此修复。用 `python3 -B tools/gnss/framework/test_session.py` 编译并对照两版框架方法，用 `python3 -B -m unittest discover -s tests -p test_gnss_adapter.py` 检查真实适配器在本地套接字上的退出路径。两组测试均需本地参考源码或头文件。

若接收机报告启动后异常断开，未上报 ENGINE_OFF，适配器首次 Stop 会回收读线程并返回 -EIO。候选 17 此时仍保留 SESSION_BEGIN，导致再次订阅跳过 Start。补丁在 Panther 的 Stop 入口将运行中或启动中的会话标为待清理。只有 Stop 成功才转到 SESSION_END。下一次通过开关及权限检查的新增请求会先重试清理，仍失败就拒绝启动。没有主动取消或终止回调时仍无法感知静默断链。保持单次 60 秒上限，无自动续期。

在同目录保留两份补丁，给 stage_session.py 或 build_session.py 附加 --recover-stop 即可构建修复版。命令示例为 `python3 -B build_session.py --recover-stop "$OHOS_SOURCE" "$PWD/work-recovery"`。使用新输出目录，勿混用候选 17 的摘要。本轮通过本地框架方法和适配器的 9 项对照测试，未在服务器编译该变体，也未刷写。

隔离脚本按顺序校验原始源码、应用 `session.patch` 后的源码、可选的 `stop_recovery.patch` 应用结果。补丁即使成功应用，输出内容偏离已测版本也会拒绝构建。成功后保留输出目录的 `build.json`，其中 `recover_stop` 表明构建选项，`patches` 按应用顺序记录文件名、补丁及源码摘要，并单独记录原库、重链接对照库、候选库的 SHA-256。该清单不替代镜像工具的独立校验。

在此目录运行 `python3 -B -m unittest test_session test_build_session`。前者用本机 C++ 编译器测试两版真实框架方法，后者用 Ninja 展开编译规则，记录编译、链接及剥离命令，核对候选源文件映射、输出隔离和清单。后者使用测试替身模拟 LLVM 工具，不产出真机可加载的系统库。

### wake-pair23 的接收机候选

本轮已用 p0-1223 的源码树在隔离目录完成真实交叉编译，使用上述 --recover-stop，结果取回 out/trio2/gnss-recovery27。仓库根目录执行以下命令。第一步仅更新框架库，仍沿用 gnss01 的厂商分区，不包含开机代理。第二步使用已核对的 broker12 厂商分区。两个构建都拒绝覆盖已有目录。

```sh
export PATH="/usr/local/opt/e2fsprogs/sbin:$PATH" LC_ALL=C
python3 -B tools/gnss/framework/session_super.py --recover-stop out/trio2/wake-pair23/candidate ../out/jsvm01/rollback/lp.bin out/trio2/gnss-recovery27/candidate/liblbsservice_gnss.z.so out/trio2/gnss-recovery-super27
python3 -B tools/gnss/framework/receiver_super.py out/trio2/gnss-recovery-super27 out/trio2/gnss-broker-super12/vendor.img ../out/jsvm01/rollback/lp.bin out/trio2/gnss-receiver28
(cd out/trio2/gnss-receiver28 && shasum -a 256 -c SHA256SUMS)
```

第二步锁定本次生成的中间镜像摘要。重新生成的文件系统元数据若不同，应重新核对内容和差异，再单独更新摘要。回退使用未经改动的 wake-pair23/candidate，不能直接回退到缺少唤醒修复的 broker12。
