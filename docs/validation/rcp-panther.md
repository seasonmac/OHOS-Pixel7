# Pixel 7 的 ArkTS RCP 适配实测

目标设备为 OpenHarmony 7.0.0.39、API 26、panther。参考设备是 Mate X6，腾讯视频 com.tencent.videohm 9.05.00.13051，主进程 35021。

## 观察和选择

Mate 上同时映射 hms_collaboration_rcp.abc、librcp.z.so、libcollaboration_rcp_native.z.so、librcp_network_listener.z.so、librcp_dfx.z.so 和 net/libhttp.z.so。实测 ELF 的 DT_NEEDED 见 deps.json。原生实现与网络监听层均引用 Pixel 缺少的 libnetmanager_enhanced_service_if.z.so。库文件映射无法证明业务调用频率、具体请求路径或每个依赖都是启动必需项。没有读取用户请求内容、账号或腾讯视频代码。

| 能力 | 处理 |
| --- | --- |
| Ark 模块解析、加载及缓存 | 复用，未修改 ArkCompiler、N-API 或系统加载器 |
| HTTP、HTTPS、连接及权限检查 | 复用 net.http，普通应用需要 INTERNET |
| RCP 的 Request、Session、Response、请求拦截和错误 | 实现常用子集，响应按内存缓冲处理 |
| 增强网络、华为私有诊断与网络监听、证书和代理扩展 | 未移植，框架不模拟成功 |
| 原生 C 接口、流式及文件上传下载、持久化缓存、完整 Cookie 处理 | 未覆盖，需按实际应用路径继续适配 |

SDK 的 @kit.RemoteCommunicationKit 将 rcp 导向 @hms.collaboration.rcp。官方 HarmonyOS 6.1.1 SDK 生成的模块记录是 @hms:collaboration.rcp。该测试包在 Pixel 安装阶段出现 fs-verity EINVAL，故采用 SDK 23 的独立 OpenHarmony 工作副本、官方 RCP 类型声明和 Kit 映射，单独为这项导入生成相同的模块记录。使用标准测试签名，只申请 INTERNET。系统 SDK、签名校验与设备策略均未更改。只复制声明而不转换前缀时产生点分记录，实测找不到模块，见 pre.log。

基线日志 base2.log 记录了真实查询顺序。NativeModuleManager 优先查找 /system/lib64/module/hms/collaboration/librcp.z.so、librcp_napi.z.so，然后回退到 /system/etc/abc/collaboration/rcp.abc。ArkNativeEngine::LoadArkModule 执行字节码并读取 default 导出。采用最后一个入口，无需重新实现加载器。服务端使用 panther 的 es2abc 编译独立模块，系统按私有扩展声明 SystemCapability.Collaboration.RemoteCommunication。此声明只表明兼容模块可用，不代表华为全量行为或认证。未支持的高级参数应由应用显式处理。

## 构建与验证

构建脚本见 OHOS-Pixel7-repro/ports/phone/rcp。基线为 jsvm03，离线比较仅新增模块目录及 rcp.abc，更新 syscap.json、pcid.sc 和 syscap.para。刷写只涉及 super，回退文件为 ../jsvm01/jsvm03/super.img。服务器归档 ~/github/pixel7-ohos-port/ohos7/out/rcp01/rcp01-super.img，与本地 candidate/super.img 的 SHA-256 均为 ed5ec3b62b1f9613be0f7bd95dc64e1a5576eba245afa4358c6bb0421ab71e0f。重启 6b29f4c4，system_a 哈希与候选一致，vendor_a 未变。详见 image.log、flash.log、readback.log。

本次采用自研测试包，未安装或运行腾讯视频，未验证其业务 API、登录、实际播放或 DRM。不能由 RCP 通过推导腾讯视频可用。

## 重启后结果

移除临时绑定并刷入后，启动 6b29f4c4，HDC、桌面、RenderService 正常。三个独立进程 2595、2601、2712 均报告 cap=true，每个进程通过 14 项检查。覆盖会话、GET 加请求头和 JSON、中文 POST、206 分段与字节校验、非 JSON 内容、拦截器、PUT、HEAD、DELETE、超时、404、取消、复用及关闭。每轮另有 https://example.com/ 返回 200，其余网络请求由本机 HTTP 服务经 USB 转发响应。可执行 python3 check.py 核对工作区 out/rcp01 中的 test.hap、readback.log、boot1.log 至 boot3.log。测试结束后已撤销转发、卸载应用、清理临时目录并停止测试服务。final.log 记录系统 RCP 与 JSVM 查询仍为 true，桌面及渲染服务 PID 未变。
