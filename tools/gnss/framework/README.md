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
