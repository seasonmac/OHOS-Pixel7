# Pixel 7 整包重编与真机核对

目标设备为 panther，OpenHarmony 7.0.0.39，内核 6.1.162。当前是开发镜像。完整源码复现、冷启动和恢复分别验收。

## 版本和证据

真机清单来自同一次启动的 HDC 文件摘要和 `ls -ldnZ`。启动 ID 为 `c6d81b2f-63cf-40fe-855f-0bfd01c6a6d4`。采集时为 A 槽、Permissive。未读取用户数据分区的原始镜像、应用账号、SA30 令牌和私钥。

[文件系统清单](../baselines/phone-p0-files.jsonl)固定 5,700 项。system 和 vendor 下 5,675 项按设备核对，包含 4,993 个普通文件、306 个链接、376 个目录。其余 25 项来自已锁定分区布局，包括挂载点、根目录链接和被用户数据挂载覆盖的 ICU 占位文件。使用 `/system/usr/ohos_icu/icudt72l.dat` 的镜像占位文件，运行时的 ICU 数据需要另验。SELinux 标签、文件模式、UID、GID、链接目标和 hdcd、hiperf 的 capabilities 均有记录。两项 sdc 和五项 vendor 诊断脚本在真机显示 unlabeled，需要在 Enforcing 前处理。

[33 项增量](../baselines/phone-p0.sha256)覆盖桌面、窗口、输入、媒体、Wi-Fi、SA30 和原生图形。Mali 模块由内核配套流程检查。核对同一设备时可复用下面的采集方式。先确认目标为 panther，避免选错 USB 设备。

```bash
hdc -t "$SERIAL" shell 'param get ohos.boot.hardware; cat /proc/sys/kernel/random/boot_id'
hdc -t "$SERIAL" shell 'find /system /vendor -type f -print0 | xargs -0 sha256sum && echo END_INVENTORY' >hashes
hdc -t "$SERIAL" shell 'find /system /vendor -exec ls -ldnZ {} + && echo DONE' >attrs
python3 scripts/phone_inventory.py hashes attrs >phone.json
```

## Linux 编译

需要 [README](../README.md) 中的固定 OpenHarmony 清单、预编译工具、Taihe 依赖、开发板模块、libtinfo.so.5 及 6.1.162 对应工具链。原始源码只读。构建目录不能有空格。隔离目录与底层 repo 项目的 Git 目录都应在构建工作区内。旧树的补丁指纹与本轮不同，不要直接改写标记。007 上曾出现 vendor/ohemu 版本漂移，锁定 revision 为 9e6f5f8e9a395b4ba4d7b749dd486e0e9085ae1d。首次编译还应检查原树未提交改动。0076 的补丁正文保留目标源码的 CRLF。

独立的 SDK 步骤需要 OHOS native SDK 和匹配的 OpenSSL 头、生成头、库以及 nlohmann/json。参数为匹配的依赖目录和新输出目录。生成的库必须与已部署版本相同。

```bash
bash ports/phone/qwen/build.sh "$DEPS" "$OUTPUT"
```

将生成的 libsa30_qwen.so 放在 Linux 构建机的私有输入目录。按已有 USF 模块布局指定 PANTHER_USF_INPUT、PANTHER_USF_KERNEL。这里的 USF 编译输入以旧产品阶段要求为准，整包模块最终按 phone162 检查。指定全新 ID，构建过程不会刷机。

```bash
bash scripts/compile-p0.sh "$ID" "$QWEN_SO"
```

脚本串联 images、GKI、定制组件、Skia 和 EGL、SA30 和策略编译。只在已验证同一批 images 时可用第三个参数 `--resume-components`。输出在 `out/$ID/components.*/`。每个目录内保留独立日志和 stage。内核目录见 kernel.log 最后一行。定制组件基于 [源文件列表](../ports/phone/sources.json)验证补丁前后内容，编译时只使用当前 GN 产物，显示驱动使用已归档的编译规则。原生窗口接口采用已部署的第 24 轮版本，构建时在副本上应用差异，保留后续实验源码。

## 生成和验收镜像

在 SDK 主机上准备 Linux 输出的 packages/phone、stage 和内核产物。私有平台输入按 [phone162](phone162.md) 的哈希准备，文件模式无需 system.img 或 vendor.img。另准备以 system、vendor 开头的逐文件目录，包含匹配的预装签名应用、驱动、固件和仍未完成源码替换的历史组件。不要把整机 userdata、调试凭据或签名密钥放进仓库。

```bash
bash scripts/finish-p0.sh "$ID" "$PACKAGES" "$STAGE" "$INPUTS" "$KERNEL" "$PINNED"
```

已完成 SDK 组件构建时，可以直接执行下列步骤。COMPONENTS 的结构为 system/ 和 vendor/，其中每个文件已位于预期安装路径。

```bash
python3 scripts/p0_filesystem.py "$AUDIT" "$PACKAGES" "$COMPONENTS" "$PINNED" "$KERNEL/rfkill.ko" --audit
./build.sh --all --build-id "$ID" --inputs "$INPUTS" --kernel-artifacts "$KERNEL" \
  --p0-files "$PACKAGES" "$COMPONENTS" "$PINNED"
```

查看 provenance.json 中每个普通文件的来源和校验结论。package 代表传入的包目录，adaptation 代表独立产物，二者的编译来源要结合本轮构建日志核对。pinned_input 代表使用了外部文件，另记录同名编译产物的对比结果。exact 表示 SHA-256 一致。build_id_only 仅允许 GNU Build ID 变化。debug_metadata_only 额外允许不在任何程序段中的末尾 .gnu_debugdata 和对应节表位置及长度变化。两种差异均单独列出。paired 是新签名的 rfkill.ko，必须与当次内核证书、符号版本和签名匹配。missing 或 different 阻止该组输入生成镜像。每个新镜像先经 e2fsck 和内容回读，再封装并从 super 逐分区核对。最终报告和 SHA256SUMS 在 out/$ID/images。

`--p0-reference DIR` 单独用于旧系统镜像加 33 项增量的离线对照。DIR 内包含 phone.json、overlay/。不带 P0 参数的 `--all` 仍沿用历史基线。不要用对照包通过来宣称全量源码编译验收通过。

## 已知差异

- 真机签名 Media_Library_Ext.hap 内嵌 libmedialibrary_data_extension.z.so 的 SHA-256 为 2b4d6fe9…404e1f，独立系统库为 493488db…ad55a0。两份按实机分别锁定。发布前需选择版本、重新签名并验证实际加载路径。
- 新内核、rfkill 及其启动描述会有签名或构建信息差异。不得拿旧模块与新内核混用。系统预装签名应用、厂商闭源驱动、固件和 boot 模板仍需要私有输入。
- 本轮已完成保留数据的刷写和一次启动。净安装、连续三次冷启动及原厂恢复仍待验证。必须另行按[刷机检查](flash-gate.md)、[启动采集](collect-boot.md)和[恢复说明](restore-stock.md)验证。

## 2026-12-23 全量构建结果

基线为 codex/reproducible-build 的 99e7f9b 加本轮修改。服务器隔离构建 p0c 从空 out 开始，images 耗时 1 小时 15 分 26 秒，六个基础镜像生成成功。GKI 和定制组件分步编译。音频的历史本地改动改变了 RendererInServer 布局，本轮从 Git 锁定版本取头文件和服务源码，应用 0042，重新编译 30 个对象。最终编排脚本还需要在干净服务器副本上完整回归。vendor/etc/init.panther.cfg 采用设备版，避免额外加载 USF 模块。USB 配置模板不保存设备序列号，需在 PINNED/vendor/etc/init.panther.usb.cfg 提供填好序列号的文件，模板和哈希均须通过。

**P0 仍未通过。** [未完成清单](p0-outstanding.csv)中 device_delta 为 1 的行对应 33 项增量中仍有差异的 10 项。另 12 项完全相同，11 项只有构建标识或调试信息变化。

| 来源 | 普通文件数 | 说明 |
|---|---:|---|
| package | 4474 | 新编包目录，复用缓存时已按服务器实际文件哈希校验 |
| adaptation | 18 | 独立构建和 SDK 封装 |
| product_config 和 board_config | 44 | 含私有 USB 序列号模板 |
| paired_kernel_module | 1 | 与新内核配套 |
| pinned_input | 136 | 115 项原包缺少，21 项原包不同 |
| reference_only | 321 | 严格核对未通过，仅在对照包中替换 |

321 项中有 265 项 ELF 的 .text 不同，15 项 .text 相同但其他内容有差异，41 项没有可比的 ELF64 .text。先核对渲染、音频、滑块、编解码、窗口、包管理和媒体库的源文件、GN 参数及链接输入，再处理 Vulkan、桌面和媒体 HAP。基础包还要核对平台库、签名应用、ABC 和生成资源。固定输入中也有待重编的系统服务，不能全部归为闭源固件。

在 SDK 主机上复查历史对照时，可以在 finish-p0.sh 六个参数后显式追加 `--p0-comparison "$REFERENCE"`。REFERENCE 下按清单放置对应的 system/ 和 vendor/ 文件，逐文件检查原始哈希。该模式只用于对照。phone162.json 中 comparison_only 为 true，provenance.json 中 reference_only 项保留 rejected 原始结论。正常验收必须去掉该参数，并检查 pinned_input 清单。服务器新产物和 SDK 产物的严格核对记录保存在工作目录的 audit/provenance.json。

## 真机刷写验证

2026-12-23 在 panther A 槽刷入混合对照包 `p0-comparison-01`。更新 super、boot_a 和 vbmeta_a，保留 userdata。刷前已备份原 OHOS 并核验原厂恢复包。此次为刷写后重启，未计入冷启动次数。

HDC 回读的 boot_a、vbmeta_a、system_a 和 vendor_a 与镜像 SHA256SUMS 一致。挂载后的 4,994 个普通文件中，4,993 个匹配构建记录，运行时挂载的 ICU 数据与刷前一致。33 项适配均匹配本次镜像，130 个模块与预期集合一致。

OpenHarmony 7.0.0.39 启动完成，内核为 6.1.162-android14-11-panther-ohos61。窗口管理器显示锁屏获得焦点。桌面、RenderService 和 sa30d 进程在运行，RenderService 已加载 Mali、EGL、Vulkan 和 ICD 库。内存管理的七个观察器、后台任务插件和 XPerf 检查通过。仍需另测解锁后的交互、音视频播放和长期稳定性。

可用保存的 HDC 记录离线复查。刷前目录需包含 boot-id 和 live.sha256，刷后另需 partitions 和 modules。live.sha256 使用绝对路径，partitions 为上述四个分区的 sha256sum 输出，modules 为 /proc/modules。脚本检查启动 ID 变化、分区及文件摘要和模块集合，不操作设备。

```bash
python3 scripts/check_p0_flash.py out/p0-comparison-01/images "$BEFORE" "$AFTER"
```
