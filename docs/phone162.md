# panther 6.1.162 完整镜像

此入口以 2026-12-16 的 Pixel 7 A 槽、OpenHarmony 7.0 和已部署的厂商组件为基线。它可以重复编译内核和重建整套镜像。它依赖私有二进制基线，尚不能从公开源码独立还原每项真机改动。更改 OHOS 源码后需另行构建、验证并更新对应基线和清单。不要把新修改的源码视为已自动打入整包。

## 构建输入

- 私有目录 `.build/inputs/phone162` 或 `--inputs DIR` 中的文件必须匹配 [phone162.sha256](../baselines/phone162.sha256)。只读的 system、vendor 文件系统保留服务、图形、音频、Wi-Fi、充电、USF 和设备权限。init_boot 保留早期 init、定制配置及 81 个模块，其中 pixel_stat_mm 在构建时按 [调度链表冲突修复](reclaim-panic.md) 适配。vendor_boot、vendor_kernel_boot、dtbo 沿用同一手机的镜像。boot 用于保留 v4 头和启动参数，vbmeta 用于保留调试布局。
- lp.bin 是 super 开头的 405504 字节。两个 DLKM 输入只读取对应逻辑区段。它们在当前 OHOS 未挂载，保留设备原有 6.1.124 归档内容。禁止从中补充或替换运行中驱动。userdata.img 是 usf53 构建的空白数据镜像。没有复制手机用户数据、安装的应用或临时调试文件。不要刷写 userdata。
- 内核用 `scripts/build-panther-kernel.sh` 在仓库已准备好的 Linux 隔离工作区编译。完整入口优先使用 `--kernel-artifacts DIR`，其次使用 `.build/inputs/phone162-kernel` 中的缓存，均不存在时启动编译。更新内核源码后应显式指定新 artifacts。不要复制私钥。运行时需要 OpenSSL 3、Python 3.11+、lz4 和 e2fsprogs。使用方法见 [README](../README.md)。
- [已加载模块表](../baselines/phone162.modules) 共 130 项。49 个来自 vendor，其中 rfkill 使用本次内核配套签名版本。其余模块保持设备版本，包括 30 个标记 6.1.124 和一个标记 6.1.75 的模块。未改写 vermagic。兼容性检查覆盖 8737 条内核导出记录、模块符号提供者和导入 CRC 一致性。无法替代实际加载验证。

## 输出及限制

每次使用新的构建号。构建只在校验通过后发布 out/构建号/images。检查 phone162.json、super-geometry.json 和 SHA256SUMS。脚本在副本上整理 ext4，保留已分配内容和标签，按同组证书替换 rfkill，更新 boot 和 vbmeta 摘要，按原始 A 槽布局生成 sparse super，回读各逻辑分区。原机使用未签名调试 AVB，镜像保持该模式。校验结果仅适用于离线构建。新内核、新模块及完整镜像尚需独立真机启动测试。

## 2026-12-16 系统基线更新

补丁 0053～0063 随 OHOS 源码入口应用。完整镜像入口校验 [11 个系统文件](../baselines/phone162-system.sha256)，包括 init 的 64 位 seccomp 路径、网络探测 DNS 重试、Wi-Fi 未指定网络处理、媒体查询和缩略图、ArkUI 标题栏资源、共享图片命名、MemMgr 订阅判断及 XPerf 服务和配置。预装媒体库 HAP 内的 arm64 动态库须与系统库一致。更新私有输入时仅替换 system.img，其余输入沿用原清单。

打包时在 vendor 副本上适配固定哈希的 6.1.162 未签名 mali_kbase.ko。CSF 固件加载器中，普通固件段按 2 MiB 对齐时仍会尝试申请高阶页。将 .text+0x9f614 的条件分支重定向到已有的 4 KiB 页路径 0x9f838，保留受保护段和原有页数。脚本核对指令、模块前后摘要和写回结果。更换驱动需重新审查，禁止沿用偏移。

A 槽分组件验证覆盖两轮各 120 秒混合压力、OHbili 启动和 SA 8600 注册。设备沿用 permissive 模式，hidumper 查询存在 AVC 提示。预装 HAP 已离线验签，整包启动、净安装和 enforcing 模式仍待单独验证。

## 2026-12-16 服务与视频回归

补丁 0064～0067 与本轮私有 system.img 配套。当前构建检查 13 个系统文件。panther 沿用标准 memcg 和可回收内存订阅，禁止将缺少 app_score、zswapd 接口的内核与 HyperHold 初始化路径组合。后台任务插件需要在调度器插件清单中启用。渲染器保留已有的 SKP 视频记录路径，在无 GPU 上下文或线性 NV12/NV21 快照中使用位图路径，等待生产者 fence 并排除受保护内容。媒体备份只读取原有热等级和电量，移除仅用于日志的 SHELL 温度查询。热等级可能尚未初始化，不能当作实测温度。

重启后运行 `tests/check-panther-services.sh <HDC序列号>`，核对组件哈希、SA 1909 的七个观察器、后台任务插件和 XPerf。另需冷启动 OHbili，确认首页、首帧、播放进度持续增长及返回桌面任务截图，检查 hilog 与 dmesg。息屏充电触发备份时确认 DoBackupMetadata 日志。两次服务检查不能替代播放验证。

真机通过分组件测试。完整包依赖私有基线，媒体 HAP 已离线验签。现场 Wi-Fi 有间歇性收包停滞，应分别记录首次内容到达时间和无法加载的轮次。

## 周期性 Wi-Fi 断流修复

补丁 0068 更新 libdhcp_utils，私有基线校验扩展到 14 个文件。原先自愈服务会将缓存的站点 MAC 写入 ARP 请求，可能与实际关联接口不同。周期检测当时返回成功，发往手机 IP 的网关回复却带有不匹配的目标 MAC，之后接收停滞、DNS 请求超时。内核通过当前接口重新探测后恢复。

现在发包前从已绑定的 packet socket 获取当前链路地址，核对接口索引、地址长度和单播标记，并同步本地地址。保留原有 Wi-Fi 自愈、随机 MAC 和 DNS 配置。复测时保持亮屏跨越多个自愈周期，检查 DhcpArpChecker、周期检测结果和连续网关响应，再核对在线视频进度。只看 Wi-Fi 已连接或周期检测返回成功不足以确认数据通路正常。
