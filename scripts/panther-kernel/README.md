# Pixel 7 启动修复

本次基线为 R140 boot、R154 init_boot 与实机 vendor。以下操作只生成文件，部署前需另行核对设备与备份。

- 在构建机的独立空目录放入 build.sh 和 token-tty.patch，用 bash build.sh 从 codex-r54-kernel 的 src 和 obj-web140 构建。输出 obj/arch/arm64/boot/Image.lz4 和 rfkill.ko。两者必须配套部署与回滚。即使配置和 Module.symvers 相同，独立构建的签名证书也可能变化，旧 rfkill 会被拒绝，连带影响 nitrous、cfg80211 和 bcmdhd4389。私钥留在构建机。
- 取实机 /vendor/etc/init/panther.cfg 和 /vendor/etc/init.panther.usb.cfg 到工作目录，分别命名为 panther.cfg 和 usb.cfg。运行 python3 /path/to/configure.py，核对 panther.new 与 usb.new 的差异。前者在 google_bcl 前加载三个模块，后者让 binderprobe 每次启动执行一次。
- modules.sha 对应 pantah-stock-03/kernel/stock/dist 中的三个 GS201 6.1.124 模块。只用于已验证的这套 6.1.162 基线。更换基线后需重新核对导入符号 CRC、MFD 导出、实机绑定及能量计数。不要强制加载。
- tty.S 是只读探针，用 AArch64 Linux clang 和 lld 静态链接，无 libc。运行后退出码 25 表示 TIOCGWINSZ 得到 ENOTTY，200 表示设备打开失败。权限操作没有变化。
- 重启检查 boot.completed、内核日志和 Wi-Fi 连接。读取两个 IIO energy_value 并复测计数。观察超过 270 秒，确认 BPROBE begin/end 各一次，且没有 PMIC 缺失或 cmd:21523。启动阶段的 GET_SPM_VERSION 查询是独立接口。
