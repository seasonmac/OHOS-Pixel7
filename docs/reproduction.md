# Pixel 7 镜像复现范围

## 两条构建路径

| 项目 | 开发包 | 当前真机的内核 |
|---|---|---|
| 内核 | GS201 Kleaf 6.1.124 | 6.1.162-android14-11-panther-ohos61 |
| 来源 | baselines/pantah-kernel.xml | Google kernel/common 的 9dd05ae3a1de70a3b231f48aee1f20aad654bd7b |
| 初始模块 | 21 个原厂模块和 3 个配套构建模块 | 实机 init_boot 另有额外驱动 |
| 用途 | 构建和验证整套开发镜像 | 独立编译、验证内核和 rfkill 配对 |
| 真机验收 | 未刷写 | 新构建未刷写 |

原厂 vendor_kernel_boot.img 的 SHA-256 为 `d41fc28af5751df1939be8d9432f3295b3b5bb9b5ba735561f9fbe95982d39d5`。只有逐文件哈希匹配的模块才会被采用。其余三个模块为 vh_sched、sched_tp 和 pixel_metrics。Kleaf 的版本标记会改变模块字节，因此指定独立的空 SCM 标记清单，源码版本仍由完整的 repo manifest 校验。

## 编译 6.1.162

在完整开发构建已准备好 .build/openharmony 和 .build/pantah-stock 后执行。

```bash
JOBS=8 scripts/build-panther-kernel.sh
# 将下方路径替换为本次命令输出的独立 artifacts 目录
scripts/package-phone-boot.sh .build/gki.XXXXXXXX/artifacts \
    out/dev001/images/super-geometry.json out/dev001/phone-kernel
```

源码树 Git 对象 ID 锁定为 `fc556807582f4e8cdf77719548746712b932c84a`。通过 git archive 导出，应用 OHOS Linux 6.6 的访问令牌、Binder 和 tmpfs xattr 适配，再应用 tty 修复。使用仓库内的配置和 ABI 符号清单。构建结束比对 Module.symvers，使用本轮证书签署 rfkill。签名私钥只留在 .build 下，不可发布。每次独立构建的证书会变化，不能沿用旧 rfkill。

此路径只输出 boot.img、rfkill.ko 和几何记录，不会替换开发包中的文件。它使用调试启动参数和未签名的 AVB 哈希页脚。AVB 离线校验仅验证内容一致性。当前手机还使用额外的早期 init、驱动、厂商模块、服务配置和后续定向部署的库，部分修改尚未集成到全量编译流程。即使内核导出表相同，也不能据此确认显示、存储、Wi-Fi、音频或 HDC 已在新镜像上可用。

## 验证边界

- 开发包的 bundle.json 记录封装代码提交、版本、源镜像哈希和各分区映射。SHA256SUMS 同时覆盖 super.img。系统分区镜像的时间戳和 UUID 会变化，验收以内容检查为准。
- 原始 Android 设备树、图形 HAL 和厂商资源中未直接参与开发构建的部分没有复制进仓库。额外性能补丁与实验仍在 performance 下单独维护。
- 验证时只读取现有源码和设备信息。不在此流程中擦除、刷写、重启或自动执行恢复。
