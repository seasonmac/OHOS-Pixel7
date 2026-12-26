# Pixel 7 JSVM 与 V8 真机记录

设备为 panther，OpenHarmony 7.0.0.39，API 26，A 槽。仅更新 super，保留用户数据。服务器使用现有 OHOS 7.0 树的 arkcompiler/jsvm CMake 源码和配套 ARM64 V8 预编译库。Mac 校验后从设备回读的分区增量组装。原始 system_a 为 b390f7c0…，vendor_a 为 3464ace5…，回退镜像为 rollback/super.img，完整哈希见 image2.log。重建脚本见 ../../OHOS-Pixel7-repro/ports/phone/jsvm。重建时文件系统时间、inode 分配等可能影响整镜像哈希。

## 版本与证据

- 初次使用 LD_LIBRARY_PATH 的临时目录直接链接探针在进入 main 前退出 139，具体原因未定。动态加载成功，刷入标准路径后直接链接也通过。不要以临时目录的结果替代应用验证。
- candidate 仅加两个库。普通应用三个独立进程均完成测试。后续增加能力查询的测试包实测 cap=false、probe=0。记录见 repeated.log、cap-before.log。
- jsvm02 补齐系统能力清单 syscap.json 与 pcid.sc。内置 syscap_tool 加入 JSVM，PCID 仅变化一位。cap-after.log 仍见 cap=false，日志 init_syscap.c:51 Failed get paramName。源码 HasSystemCapability 使用 SystemGetParameter 读取 const.SystemCapability.ArkCompiler.JSVM。
- jsvm03 基于 jsvm02 只补一行 /system/etc/param/syscap.para，见 jsvm03/orig.para、jsvm03/new.para、image3.log。最终镜像 jsvm03/super.img。测试包 test.hap 仅携带 libpantherjs.so，使用 OpenHarmony SDK 测试签名，未申请权限。每次 probe=0 表示连续三轮创建 VM、编译执行脚本、调用原生回调、校验 42、释放 VM 全部成功。

## 19 个符号

在 Mate X6 腾讯视频 9.05.00.13051 的 libkn.so 中逐个核对 ELF 动态符号、重定位类型和运行时绑定状态。只对比目标链接项及四个对照项，未提取代码或进行应用解密。见 runtime2.log、similar.tsv。

| 分组 | 数量 | 观察到的接口差异 |
| --- | ---: | --- |
| Skia / Skiko | 11 | libskikobridge.so 多数为 __1n、__2n 或 __n 命名变化，Canvas__2nMakeFromCanvas 未找到对应近似项 |
| Curl | 5 | libpbcurlwrapper.so 中的 CreateCurlClient 等不带末尾 2 |
| ICU | 2 | libskia.so 对应 uloc 函数不带 _skiko |
| Compose | 1 | libkn.so 自身同名 onKeyEvent 多一个 void* 参数 |

19 项均为强导入。3 个 GLOB_DAT 项保持零值，16 个 JUMP_SLOT 项仍是 ELF 原始 PLT 相对初值。对照 malloc、memcpy 已指向 musl，OH_JSVM_Init、OH_JSVM_CreateVM 已指向 libjsvm.so。说明 Mate 此次采样时也没有把这 19 项绑定到同名实现。与随包组件接口变体、延迟解析相符，不证明具体版本冲突或这些路径永远不会用到。不能按近似名称直接转发，也不应将其认定为 Pixel 缺少的 19 个系统 API。实际调用相关路径或强制立即解析时的行为仍需可调试应用验证。

## 最终结果

最终启动 1b621a10，bootevent.boot.completed 与 const.SystemCapability.ArkCompiler.JSVM 均为 true。system_a 回读 9602a4e3870ebc0359078c4fd27f1264616ff4217bc1264fee466b1e8b156860，vendor_a 未变。普通测试应用 PID 2529、2535、2632 均映射系统 JSVM 和 V8，三次 cap=true、probe=0，共九轮 VM 生命周期。独立命令行 3/3 轮返回 42，100/100 个腾讯视频 JSVM 导入均从系统库解析。详见 readback3.log、app3.log、runtime3.log、final3.log。测试后卸载测试应用。尚未验证腾讯视频实际启动、播放或其他商业应用。

服务器归档 ~/github/pixel7-ohos-port/ohos7/out/jsvm01/verified/jsvm03-super.img 的 SHA-256 为 46a8c5ed97142e8e115efd7883ba986f5c6a75346c58d4de9bbcc29e76e66990。相对基线一次完成五个文件增量打包的脚本在 OHOS-Pixel7-repro/out/jsvm-check01 通过回放，五个文件的内容、权限和标签一致，整镜像哈希有差异。实机验证的是 jsvm03。
