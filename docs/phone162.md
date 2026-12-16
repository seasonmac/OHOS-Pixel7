# panther 6.1.162 完整镜像

此入口以 2026-12-16 的 Pixel 7 A 槽、OpenHarmony 7.0 和已部署的厂商组件为基线。它可以重复编译内核和重建整套镜像。它依赖私有二进制基线，尚不能从公开源码独立还原每项真机改动。更改 OHOS 源码后需另行构建、验证并更新对应基线和清单。不要把新修改的源码视为已自动打入整包。

## 构建输入

- 私有目录 `.build/inputs/phone162` 或 `--inputs DIR` 中的文件必须匹配 [phone162.sha256](../baselines/phone162.sha256)。只读的 system、vendor 文件系统保留服务、图形、音频、Wi-Fi、充电、USF 和设备权限。init_boot 保留早期 init、定制配置及 81 个模块，其中 pixel_stat_mm 在构建时按 [调度链表冲突修复](reclaim-panic.md) 适配。vendor_boot、vendor_kernel_boot、dtbo 沿用同一手机的镜像。boot 用于保留 v4 头和启动参数，vbmeta 用于保留调试布局。
- lp.bin 是 super 开头的 405504 字节。两个 DLKM 输入只读取对应逻辑区段。它们在当前 OHOS 未挂载，保留设备原有 6.1.124 归档内容。禁止从中补充或替换运行中驱动。userdata.img 是 usf53 构建的空白数据镜像。没有复制手机用户数据、安装的应用或临时调试文件。不要刷写 userdata。
- 内核用 `scripts/build-panther-kernel.sh` 在仓库已准备好的 Linux 隔离工作区编译。完整入口优先使用 `--kernel-artifacts DIR`，其次使用 `.build/inputs/phone162-kernel` 中的缓存，均不存在时启动编译。更新内核源码后应显式指定新 artifacts。不要复制私钥。运行时需要 OpenSSL 3、Python 3.11+、lz4 和 e2fsprogs。使用方法见 [README](../README.md)。
- [已加载模块表](../baselines/phone162.modules) 共 130 项。49 个来自 vendor，其中 rfkill 使用本次内核配套签名版本。其余模块保持设备版本，包括 30 个标记 6.1.124 和一个标记 6.1.75 的模块。未改写 vermagic。兼容性检查覆盖 8737 条内核导出记录、模块符号提供者和导入 CRC 一致性。无法替代实际加载验证。

## 输出及限制

每次使用新的构建号。构建只在校验通过后发布 out/构建号/images。检查 phone162.json、super-geometry.json 和 SHA256SUMS。脚本在副本上整理 ext4，保留已分配内容和标签，按同组证书替换 rfkill，更新 boot 和 vbmeta 摘要，按原始 A 槽布局生成 sparse super，回读各逻辑分区。原机使用未签名调试 AVB，镜像保持该模式。校验结果仅适用于离线构建。新内核、新模块及完整镜像尚需独立真机启动测试。
