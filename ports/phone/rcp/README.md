# panther RCP 子集

普通应用通过 `import { rcp } from '@kit.RemoteCommunicationKit'` 使用。仅实现本目录 rcp.js 所列的 HTTP 会话子集，网络请求仍由调用方的 net.http 模块和权限控制。无独立守护进程，无自带 TLS 证书或远程代理。未实现远端认证、增强网络、C 接口、Sendable、文件与流传输、持久 Cookie 和完整缓存策略。非默认的证书、代理等配置会显式拒绝。不要将部分接口支持理解为完整 HMS 兼容。

## 构建与打包

1. 在服务器 007 的 ~/github/pixel7-ohos-port/ohos7/scripts/rcp 运行 bash build.sh。需要已有的 OHOS_ROOT 构建树及上一版 JSVM_BASE，默认分别为 ~/github/OHOS-Pixel7-repro/.build/openharmony 和相对于 out/rcp01 的 ../jsvm01/caps。目标 API 23。caps.py 用产品 syscap_tool 增加私有能力，并对编码和解码结果做对比。
2. 在 Mac 仓库的 out/rcp01 空工作目录复制本目录脚本和源码。下载 rcp.abc、pcid.sc、syscap.json 和 SHA256SUMS，执行 shasum -a 256 -c SHA256SUMS。将已核验的 jsvm03 四个分区和 super.img 放在 ../jsvm01/jsvm03，元数据放在 ../jsvm01/rollback/lp.bin。
3. 用 Python 3.12 和 PATH 中的 e2fsprogs 运行 python3 image.py。只接受记录的 jsvm03 原始镜像。检查文件差异、回读哈希、权限和 SELinux 标签，输出 candidate/super.img。镜像时间戳可能影响整包哈希。这个脚本不刷写。必须另行核验设备的产品、原分区、槽位及回退镜像。
4. 在有 DevEco Studio 及 OpenHarmony SDK 23 的 Mac 执行 bash hap.sh。脚本使用独立的工作目录 SDK 副本，补入本机 HMS SDK 的 RCP 类型和 Kit 映射。sdk.py 只对这一项生成与官方 ArkTS 编译器一致的 @hms:collaboration.rcp 模块名。使用 SDK 本地测试签名，声明 INTERNET。不要在他人提供的 sdk 目录或符号链接上运行。
5. 执行 node test.mjs 做接口边界测试。Mac 执行 python3 fixture.py，并为目标 Pixel 单独设置 hdc rport tcp:18761 tcp:18761。安装 test.hap，启动 org.panther.rcpprobe 的 EntryAbility，按 PID 查看 PantherRCP 日志。每轮预期 14 次 PASS、cap=true、TLS status=200 和 DONE。HTTPS 单独访问 https://example.com/，其余测试仅走本地 USB 转发。结束后卸载测试应用、停止 fixture 并撤销端口转发。

## 约束

同名 API 具有不同的可见范围。ABC 回退入口适用于 ArkTS 的 @hms:collaboration.rcp，不能满足直接 dlopen librcp.z.so 或链接 librcp_c.so 的应用。底层 network HTTP 错误码仅做有限映射。cancel 表示应用获得取消错误并销毁任务，不能撤销服务器已经收到的请求。未声明完整厂商功能集。任何新增能力都需要按实际调用验证。
