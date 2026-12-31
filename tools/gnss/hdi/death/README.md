# Pixel 7 GNSS HDI 客户端退出补丁候选

仅用于 panther 的隔离构建。未加入正式补丁序列，未更改 SDK、系统镜像或设备服务。上游目录为 `drivers/peripheral/location/gnss/hdi_service`，`stage.py` 固定两个源文件的 SHA-256，源版本不同会拒绝应用。

原实现的死亡通知未核对当前注册，正常 Disable 又未注销监听。A 退出时，延迟通知可能误停已经接管的 B。候选补丁为每次成功的 Enable 绑定一个独立监听器，用所属服务实例和监听器对象共同判断当前注册。同一远端对象重新注册也会获得新监听器。死亡时远端弱引用可能已失效，因此校验使用监听器身份，不依赖已死亡对象的 promote。

- 注册失败或已收到死亡通知时拒绝启用。非代理的本地回调不要求死亡监听。
- 正常 Disable 仍先让厂商结束会话和发送结束状态，再清除回调、注销监听。死亡时先撤销当前回调，再停止普通导航、关闭厂商接口并停用测量，Stop 失败仍执行 Disable。
- 生命周期与回调表使用不同锁。回调在锁内获取快照，锁外发起 IPC。厂商调用、等待接收线程及注销死亡监听均不持有回调表的 g_mutex。与正在进行的启停操作并发的配置、启停或跨实例接管会返回 HDF_FAILURE，调用方需在原操作结束后重试。
- 仍是单接收机服务，不能支持多个同时独立定位的客户端。模型测试不覆盖内核死亡通知调度、CFI 或真实 IPC 超时。

## 本机复测

从仓库根目录运行。GNSS_HDI_SOURCE 默认指向 out/trio2/reference，可改为匹配的 OHOS 根目录。GNSS_OHOS_HEADERS 指向含 panther 生成头文件的完整系统头目录。OHOS_NATIVE_HOME 默认为本机 SDK 23 native 目录。

```sh
python3 -B tools/gnss/hdi/death/test_death.py
python3 -B tools/gnss/hdi/death/stage.py --product panther out/trio2/reference out/trio2/gnss-death
bash tools/gnss/hdi/death/compile.sh out/trio2/gnss-death/drivers/peripheral/location/gnss/hdi_service out/trio2/gnss-death/impl.o
```

输出目录必须是新目录。主机测试直接提取补丁后的注册、死亡、启停及回调表逻辑，替换平台 IPC 和厂商接口，覆盖过期通知、相同回调重注册、注册期间死亡、失败回滚、重复通知、跨实例、停机期间回调重入及本地回调。完整编译测试使用 SDK 23 和系统 __h 命名空间生成 AArch64 对象，保留上游未使用参数的诊断豁免。缺少私有源码或 SDK 时会显示跳过，不能计为编译通过。

后续在独立的 panther OHOS 树中，用上述 stage.py 针对该树的源码生成副本，仅将生成的 gnss_interface_impl.cpp 和 gnss_interface_impl.h 复制回该隔离树对应目录。按原 GN 构建目标 `//drivers/peripheral/location/gnss/hdi_service:libgnss_interface_service_2.0` 链接并验证 CFI 和系统依赖，再做真实远程客户端 A/B 异常退出测试。新 DSO 的摘要将不同于当前接收机清单，验收前不要替换旧摘要。

## 私有 Binder 真机复测

在仓库根目录，d 指向已校验的 receiver-broker04 包，serial 指向目标 USB 设备。各次运行都会覆盖包目录的 check.log，按需分开留档。

```sh
bash tools/gnss/hdi/death/link.sh "$d"
bash tools/gnss/check-package.sh "$serial" "$d" --binder-check --candidate
bash tools/gnss/check-package.sh "$serial" "$d" --binder-stale
bash tools/gnss/check-package.sh "$serial" "$d" --binder-stale --candidate
bash tools/gnss/check-package.sh "$serial" "$d" --binder-death --candidate
```

仅 --binder-check 不启动接收机。--binder-session 正常定位 8 秒，--binder-stale 会启动真实接收机并在首份星表后终止已关闭会话的旧客户端，--binder-death 则让当前客户端在 5 秒后直接退出。只记录状态、数量与时间，未提供网络辅助。旧服务的 stale 对照预期失败，需要检查它是否在旧客户端退出后提前停止。

--candidate 将重新构建带跨库 CFI 的 SDK 试验库，并在隔离服务进程显式加载，按工厂函数来源核对文件身份。未指定时加载系统库。私有挂载内创建单独的 binderfs 设备，只有测试进程树能看到。宿主 UID 1022，客户端 UID 1000。系统常驻服务、原厂库和镜像不变。该测试未通过系统服务管理器发布设备。正式镜像仍需 GN 构建、更新接收机清单和集成验证。
