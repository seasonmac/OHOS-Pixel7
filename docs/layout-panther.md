# panther 布局与镜像组装（T4-pack，Lane C）

本文件定义 `scripts/pack-images.sh --layout` 消费的布局 schema、panther 分区映射事实、
OHOS 镜像→Pixel 分区映射建议（供 fstab lane 使用）、待定项与发布/校验流程。
实测容量与设备事实来自 `docs/device-baseline.md`（只读引用）；OHOS 真实尺寸来自
`panther-images-08` 构建产物（只读，服务器
`~/github/OHOS-Pixel7/.build/openharmony/out/panther/packages/phone/images/`，
哈希清单 `ohos7/out/panther-images-08-verify/sha256sums.txt`）。boot-fix 后的
`panther-images-10` 经 `--ohos-build-id` 换号消费（活目录同一位置，哈希以
`ohos7-pack-wt/out/panther-images-10-verify/sha256sums.txt` 实测锁定），
内容差异与发布件见 §6。depsguard 闭合后的 `panther-images-11` 同法换号消费
（哈希以 `ohos7-pack-wt/out/panther-images-11-verify/sha256sums.txt` 实测锁定，
与 architecture 锚定表交叉核对一致），**最终发布**见 §6.2。

## 1. 布局 schema（`tests/fixtures/layout-panther.json` 为参考实例）

```jsonc
{
  "schema_version": 1,
  "device": "panther",
  "slot_strategy": { "type": "A/B", "active_slot": "a", "policy": "active" },
  "kernel_build_id": "pantah-stock-03",
  "kernel_source": {
    "manifest_branch": "android-gs-pantah-6.1-android16",
    "common_revision": "8769cc47188c3bdca2a34d39ba0f39a945b85465",  // kernel/common 锁定 SHA
    "version": "6.1.124"
  },
  "ohos_build_id": "panther-images-08",   // 可被 --ohos-build-id 覆盖（增量构建换号）
  "super_capacity_bytes": 8531214336,     // super 实测容量；校验器强制逻辑分区建议尺寸之和 ≤ 它
  "images": [
    {
      "file": "boot.img",            // bundle 内文件名
      "source_file": "boot.img",     // 来源目录内文件（直接拷贝）
      // 或 "derived_from": "ramdisk.img" + "source_origin": "ohos"
      //    + "assembly": {tool, header_version}（mkbootimg 组装）
      "partition": "boot",           // 目标分区
      "slot": "a",                   // 槽位；非槽位分区用 "none"
      "origin": "kernel",            // kernel | ohos（ohos-synthetic 已按评审 I1 删除）
      "max_bytes": 67108864,         // 容量上限（实测或标注待定）
      "mapping_status": "final",     // final | provisional
      "pending_reason": "…",         // provisional 必填，写明待定原因
      // boot 类（boot/init_boot/vendor_kernel_boot）derived 镜像必须携带：
      // "avb": { "partition_name": …, "partition_size": <原厂实测>, "salt": <原厂 footer 盐> }
      //   mkbootimg 会剥离 AVB hash footer，pack 组装后自动 avbtool add_hash_footer 补回
    }
  ],
  "metadata_files": ["modules.load", "…"],   // 随 bundle 携带的模块组清单
  "pending_artifacts": [ { "item": "vendor_boot", "reason": "…" } ]
}
```

`bundle.json` 由 pack 生成，逐项记录：设备代号（product）、文件、SHA-256、目标分区、
槽位策略（slot_strategy + 每镜像 slot）、镜像实际大小（size_bytes）、容量（max_bytes）、
来源（origin / source_file / derived_from / kernel_build_id / ohos_build_id），外加
`port_commit`（移植仓库提交）、`kernel_source.artifact_sha256`（锁定内核产物哈希表）、
`ohos_source.artifact_sha256`（**pack 时从 --ohos-dir 实际产物计算**的 OHOS 源哈希表，
不写死任何构建号）、`metadata_files`（模块 load/blocklist/insmod 清单哈希）与
`pending`（待定项汇总）。

derived 镜像另记录**组装三元组** `assembly = {tool, header_version, [avb],
source_sha256（锁定源哈希）, product_sha256（组装产物哈希）}`，`content_binding =
assembly-triplet`；校验器核对三元组自洽（评审 I2）。**离线限制（明确标注）**：
标准库校验器无法重跑 mkbootimg/avbtool 重建产物，三元组只能证明「清单、锁定源、
产物哈希互相一致」，不能证明产物内容确实等于一次新鲜组装——后者需真机/锁定工具
复核（e2e 测试用 mkbootimg+avbtool 重组装比对；最终可启动性待真机验证）。
`super_capacity_bytes` 为 panther bundle **强制字段**（评审 I3，缺失即 exit 1）。
kernel anchor 不在 dist 锁定记录时 pack 默认拒绝，须显式 `--allow-unlocked`
才降级为显著告警并在 `kernel_source.unlocked_anchors` 留痕（评审 I4）。
发布哈希清单必须覆盖布局消费的**全部** OHOS anchor（评审 N1，与 kernel 侧
锁定记录对称；缺行即拒绝，且检查先于任何 staging 写入，拒绝不留输出目录）。
boot 类 derived 产物校验器另用 struct 解析 AVB footer 内嵌字段
（original_image_size / vbmeta_offset / vbmeta_size）核对几何自洽
（原始数据 + vbmeta + 零填充 + 尾部 64 B footer），并强制
`size_bytes == avb.partition_size`（评审 N2：add_hash_footer 必须恰好填充到
原厂分区尺寸）；footer **major 版本必须为 1**，异版本拒绝而非按 v1 布局
静默解析（收尾评审观察项①）。

`--provisional NOTE`（重打包轮新增）把**整个发布件**标注为待外部评审放行：
`bundle.json` 记录 `release_status="provisional"` + `release_note`（随归档
传播，解包后仍可见），归档旁落 `PROVISIONAL` 说明文件并打印显著告警；
与逐镜像 `mapping_status` 相互独立。校验器对存在的 `release_status` 强制
取值合法且 provisional 必带非空 note。**不带 `--provisional` 的 pack 记录
`release_status="final"`**（repack 评审 M2 配套）；校验器验证输出回显
`release_status`（provisional 连同 `release_note`），缺字段按既有防御向后
兼容（接受、不回显）。`--provisional ""` 或缺 NOTE 显式 die 并附 usage
提示（repack 评审 M3，替代裸 bash 参数报错）。

## 2. 分区映射事实（boot header v4，锁定工具实测）

| 镜像 | 分区/槽 | 实测容量 | 真实尺寸（panther-images-08 / pantah-stock-03） | 状态 |
|---|---|---:|---|---|
| boot.img | boot_a | 0x4000000 (64 MiB) | 内核 dist；header v4，**无 ramdisk**（ramdisk size 0），GKI 内核；avbtool 确认 AVB footer | final |
| init_boot.img | init_boot_a | 0x800000 (8 MiB) | OHOS `ramdisk.img` 2,863,400 B（panther-images-11；images-08 为 2,863,269 B；gzip cpio，early-init 结构，无 hdcd/usb cfg，USB 链在 system/vendor）经 mkbootimg header v4 组装 + **AVB hash footer 补回**（成品恰为原厂分区尺寸 8,388,608 B，见 §2.1） | final（映射）；内容随 boot-fix 更新 |
| vendor_kernel_boot.img | vendor_kernel_boot_a | 0x4000000 | vendor header v4，模块 ramdisk + DTB（dtb size 886016） | final |
| dtbo.img | dtbo_a | 0x1000000 | DTBO；avbtool info_image 报非 vbmeta 镜像（无 AVB footer，属预期） | final |
| system.img | system_a（super 内动态分区） | 建议 2,147,483,648 B | 真实 ext4 2,147,483,648 B | provisional：lpmake/super 重写待真机验证 |
| vendor.img | vendor_a（super 内动态分区） | 建议 268,431,360 B | 真实 ext4 268,431,360 B | provisional：同上 |
| userdata.img | userdata（物理分区，无槽位） | 物理容量未实测 | 真实 F2FS 1,468,006,400 B | provisional：容量下限=镜像尺寸；首刷擦除用户数据（已授权） |
| system_dlkm.img / vendor_dlkm.img | system_dlkm_a / vendor_dlkm_a（super 内） | 建议 12,124,160 / 47,476,736 B | 内核 dist ext4（Android GKI 模块） | provisional：OHOS 模块策略与动态分区表待定 |
| vendor_boot（平台 ramdisk） | vendor_boot_a | 0x4000000 | 未产出 | pending：OHOS 首阶段 init 在 init_boot，是否需要 Android 平台 ramdisk 待真机验证 |
| vbmeta | vbmeta_a | 0x10000 | 未产出 | pending：bootloader 已解锁（orange），AVB 链前提待核验 |
| updater.img / eng_system.img | — | — | 22,423,198 B / 12,582,912 B（panther-images-11 实测） | 不入 bundle：Pixel 7 A/B 无 recovery 分区；eng 为调试变体 |

槽位策略：A/B，当前活动槽 a（实机实测），policy=active——校验器拒绝任何非活动槽映射。
super 内逻辑分区建议尺寸之和 2,475,515,904 B ≤ super 容量 8,531,214,336 B（校验器强制）。

### 2.1 真机实证约定（Lane B，task-2probe-report §2 根因 A / E13）

以下三条为**真机实证**结论，pack/校验/文档均按此执行：

1. **bootloader 对 boot 类镜像强制 AVB**：`fastboot boot`/flash 的 boot、init_boot、
   vendor_kernel_boot 若无 AVB hash footer 直接被拒（停留 fastboot）。
   mkbootimg/unpack_bootimg 会**剥离** footer，因此任何组装产物必须在组装后执行
   `avbtool add_hash_footer` 补回：`partition_size` 用原厂对应分区实测尺寸
   （init_boot 8,388,608 B、boot 67,108,864 B，取自 factory
   `panther-cp2a.260705.006` 内 image-panther 包），盐与原厂 footer 对齐
   （init_boot salt `4e571a12…f7ecb`，见布局 fixture `avb` 块）。原厂为
   SHA256_RSA4096 签名，本地无原厂私钥，采用无签名 SHA256 hash footer——
   bootloader 已解锁（orange），E13 实证 64 MiB 补 footer 镜像成功引导。
   离线防线：`check-bundle.py` 对 boot 类 derived 镜像强制检查尾部 `AVBf` magic、
   解析 footer 内嵌几何字段并强制 `size_bytes == avb.partition_size`（评审 N2），
   且 footer major 版本必须为 1（收尾评审观察项①）；
   e2e 测试断言产物含 AVBf 且 `avbtool verify_image` 通过。
2. **boot v4 的 generic ramdisk 在 init_boot**：boot.img 内 ramdisk 被 bootloader
   忽略（锁定内核 dist 的 boot.img ramdisk size 0 属预期）；OHOS ramdisk 必须装入
   init_boot.img（本布局即如此映射）。
3. **cmdline 分流**：plain cmdline 参数会传给 init；`androidboot.*` 参数被移入
   bootconfig→`ro.boot.*`，**不进内核 cmdline**。为 OHOS init 传参时须按此约定
   选择载体（fstab/init lane 注意）。

## 3. OHOS 镜像→Pixel 分区映射建议（fstab lane 契约）

**推荐路线：保留原厂 super 几何，重写 super 分区表（lpmake），动态分区挂载；
userdata 直写物理分区。** 依据与约定如下。

### 3.1 为什么走 super 动态分区而不是直写

- Pixel 7 的 GPT **没有独立的 system/vendor 物理分区**，它们只存在于 super 内的
  动态分区表（实测 super 0x1fc800000）。"直写 system" 必须先重划 GPT，破坏原厂
  几何且影响 bootloader/AVB 预期，风险远高于重写 super 分区表。
- super 分区表可用锁定工具链（lpmake/lpdump，kernel-build-tools）离线生成并
  `fastboot flash super` 重写；建议尺寸=真实镜像尺寸（全部 4096 对齐），
  组（group）归属与组上限沿用原厂 `google` 动态分区组——**组上限未实测，待真机
  `lpdump` 核验**；若原厂组上限不足，需增大组上限或调整组策略（待定）。
- system_dlkm_a/vendor_dlkm_a 来自内核构建（Android GKI 模块 ext4），首版保留
  原厂内容以维持内核模块链；OHOS 自身模块策略另行验证（待定）。

### 3.2 挂载来源与 by-name 路径约定（fstab.panther 直接引用）

**boot-fix 关键纠偏（panther-images-10 实测，本节契约已调和）**：OHOS 的
system 分区挂载点是 **`/usr`，不是 `/system`**——OHOS `fstab_mount.c:755-756`
的 SwitchRoot 仅认 `/usr`；`/system` 只是**分区角色名**（Pixel GPT/super 内的
`system_a`），不是 OHOS 侧挂载点。fstab.panther 中 system_a 的挂载点必须写
`/usr`。分区来源、by-name 路径与 super 几何**均不受影响，无需改动**。

| 挂载点 | 来源分区 | by-name 路径 | 文件系统 | 备注 |
|---|---|---|---|---|
| /usr | system_a（super 动态；分区角色名 system） | `/dev/block/by-name/system_a` | ext4 | OHOS SwitchRoot 仅认 /usr（fstab_mount.c:755-756）；需先建立 dm-linear 映射（见 3.3） |
| /vendor | vendor_a（super 动态） | `/dev/block/by-name/vendor_a` | ext4 | 同上；**/vendor 来源即 vendor_a，不是 vendor_boot** |
| /data | userdata（物理，无槽位） | `/dev/block/by-name/userdata` | f2fs | 直写/格式化均可；首刷擦除已授权 |
| （ramdisk） | init_boot_a | — | gzip cpio | OHOS early-init；USB/hdc 链在 system/vendor 内 |

- by-name 一律带 `_a` 后缀（活动槽 a，policy=active）；userdata 无槽位不带后缀。
- 动态分区的 by-name 符号链接由 bootloader/内核 cmdline 传入的 super 分区表建立；
  若 OHOS 首阶段 init 不解析 Android 动态分区元数据，则 fstab 挂载前需要等价的
  dm-linear 建立步骤（**待真机验证的关键假设**，fstab lane 请预留该钩子）。
- /data 用 F2FS：需确认移植内核开启 F2FS（内核 lane 事项）；镜像本身已是 F2FS。

### 3.3 待真机验证假设（明确标注）

1. super 重写：lpmake 分区表（建议尺寸见 §2）+ 原厂组上限是否容纳；AVB 对 super
   的校验前提（bootloader 已解锁 orange，首版可跳过校验链）。
2. OHOS init 能否挂载 super 动态分区（dm-linear 建立时机）；若不能，备选方案是
   把 system/vendor 改为直写**重划后的物理分区**（不推荐，仅在动态路线失败时评估）。
3. userdata 物理容量（`fastboot getvar partition-size:userdata`）≥ 1,468,006,400 B。
4. vendor_boot 是否必需（OHOS 首阶段 init 在 init_boot；Android 平台 ramdisk
   可能整体不需要）。
5. vbmeta 链：解锁状态下是否可空 vbmeta/禁用校验启动。
6. init_boot 内 OHOS ramdisk 与 GKI boot/vendor_kernel_boot 的跨构建兼容性
   （bundle 同时记录 kernel_build_id 与 ohos_build_id，boot-fix 后需重新验证）。

## 4. 锁定复核工具（路径/版本）

| 工具 | 路径 | 版本/提交 |
|---|---|---|
| unpack_bootimg.py | `~/github/OHOS-Pixel7/.build/pantah-stock/tools/mkbootimg/unpack_bootimg.py` | mkbootimg 仓库提交 `615a1fc`（Switch to the hermetic toybox gzip） |
| mkbootimg.py | 同目录 `mkbootimg.py` | 同上 |
| avbtool | `~/github/OHOS-Pixel7/.build/pantah-stock/prebuilts/kernel-build-tools/linux-x86/bin/avbtool` | avbtool 1.2.0（kernel-build-tools `e905be2`，ab/10598974） |

`tests/test_pack_bundle.sh` 用上述工具对真实 bundle 复核 header 版本、ramdisk/DTB 事实、
boot.img AVB footer，以及**组装 init_boot 的 AVBf footer + `avbtool verify_image`
通过**（E13 回归）；§2b 并把评审 R2B 探针固化为持续回归（评审 N4）：从锁定
ramdisk 用锁定工具链**新鲜重组装** init_boot，必须与 pack 产物逐字节 `cmp` 相等。
`check-bundle.py` 本身保持纯离线、仅标准库。

## 5. 组装与校验（真实产物全链路）

```sh
# 真实内核 dist + 真实 OHOS 产物（只读），哈希清单交叉核验
bash scripts/pack-images.sh --build-id <pack-id> --layout tests/fixtures/layout-panther.json \
  --ohos-dir ~/github/OHOS-Pixel7/.build/openharmony/out/panther/packages/phone/images \
  --ohos-sha256 ~/github/OHOS-Pixel7/out/panther-images-08-verify/sha256sums.txt
python3 scripts/check-bundle.py --bundle out/<pack-id>/bundle/bundle.json   # 合规返回 0
# 组装 + 校验 + 发布
bash scripts/pack-images.sh --build-id <pack-id> --layout … --ohos-dir … --release
```

**增量构建（boot-fix）换号重打包**：OHOS 哈希不写死——pack 时从 `--ohos-dir`
实际产物计算并记入 `ohos_source.artifact_sha256`。新构建产出后：

```sh
bash scripts/pack-images.sh --build-id <新-pack-id> --layout … \
  --ohos-dir <新构建 images 目录> --ohos-build-id <新-OHOS-build-id> \
  [--ohos-sha256 <新哈希清单>] [--release]
```

布局中变化的尺寸/状态由布局文件（数据）更新，脚本无需改动；已发布 pack-id 冻结，
重打包必须换新号。

失败语义：pack 先在 `.staging.*` 暂存并通过离线校验，才原子替换 `out/<id>/bundle`；
任何失败保留上一份通过校验的 bundle，不发布部分产物。五类坏输入（错误设备代号、
错误槽位映射、镜像超限、篡改文件、混用模块/内核组）一律非 0 退出，见
`tests/test_check_bundle.py` 与 `tests/test_pack_bundle.sh`（一条命令跑全部）。

混用的离线防线：bundle 携带锁定 `kernel_source.artifact_sha256` 与
`ohos_source.artifact_sha256` 哈希表及模块组清单；内核/OHOS **直接拷贝类**镜像必须
同时匹配清单哈希与锁定源哈希，元数据必须同 `kernel_build_id`，OHOS 镜像必须同
`ohos_build_id`；super 内逻辑分区建议尺寸之和不得超过 super 容量（该字段强制）。
即使伪造自洽清单，换入另一构建的**直接拷贝类**镜像仍被锁定源哈希拒绝；
**derived 组装镜像**（init_boot）按组装三元组核对自洽（见 §1 离线限制），
内容等价性由 e2e 锁定工具重组装比对兜底，最终可启动性待真机验证。
含 OHOS 镜像的布局强制 `--ohos-sha256` 交叉核验构建身份；kernel anchor 不在
dist 锁定记录时默认拒绝，须显式 `--allow-unlocked`（告警 + 清单留痕）。

槽位策略以 device-baseline 实测为准：`active_slot` 是 bundle 自声明字段，离线
校验无法锚定设备事实（评审 M5），**消费端刷机前须人工核对实机当前槽位**。
构建号冻结仅限本 `--out-root`（换 out-root 可复用同号，文档注明，评审 M2）。

**套件默认 fixture 钉扎（收尾评审观察项②）**：活构建目录
`.build/…/images/` 会被其他 lane 原地重建（02:18 boot-fix 重建曾使默认重跑
失败），因此 `tests/test_pack_bundle.sh` 的默认 OHOS fixture **不再指向活目录**，
而是钉到锁定快照 `out/t4pack-fixture-snapshot/`（gitignore 证据目录）：快照从
**已发布 r2 归档**恢复——先 `sha256sum -c` 归档校验（先校验后解包，同 §6 消费
规则），system/vendor/userdata 逐项对照发布清单哈希后落位；ramdisk 不在归档
内，用锁定 unpack_bootimg 从组装 init_boot 逐字节还原并对照清单锁定的
`assembly.source_sha256` 核验；快照 sha256 清单取自**发布清单的锁定哈希**而非
重测。每次运行先对快照 `sha256sum -c`，通过即复用，否则重建。**复用前必须
对 r2 锁定哈希重锚（repack 评审 M1，fail-closed）**：先 `sha256sum -c` 校验
r2 归档（.sha256 侧车为锁定值来源），再从已验证归档提取发布 bundle.json，
逐项比对快照 sha256 清单与快照清单副本的锁定哈希；不一致（含清单+镜像一致性
篡改，评审探针 B7c）、归档缺失或损坏一律显式失败，绝不静默复用。环境变量
`OHOS_IMAGES_DIR` / `OHOS_SHA256_LIST` / `T4PACK_SNAPSHOT_DIR` 覆盖仍然优先
（env 覆盖路径不经快照，B8 语义保留）。

## 6. 发布与截断归档拒绝路径（sha256 先行）

`--release` 在校验通过后生成 `out/<id>/panther-<id>.tar.gz` 与 `.sha256`：
归档含 `bundle/`、`bundle/bundle.json`、同一移植提交的 `scripts/check-bundle.py` 与
`scripts/collect-boot.sh`（`git show HEAD:` 提取）；清单记录 `port_commit`。
`sha256sum` 在构建目录内执行，`.sha256` 只含相对文件名。发布顺序为**先落
`.sha256`、后把归档改名到位**（评审 N2）：中途崩溃最多留下没有归档的校验
清单，`sha256sum -c` 显式失败；不会出现有归档而无校验清单的窗口。已发布
构建号固定，重打包被拒绝，重建换新号。

**r1 已废弃不可刷机**：`out/panther-images-08-r1/` 的 init_boot 无 AVB footer
（mkbootimg 剥离），按 Lane B 实证会被 bootloader 拒绝（停留 fastboot）；
该目录已放置 `DEPRECATED` 说明文件（out/ 为 gitignore 证据目录，不入 git），
消费端一律使用 `panther-images-08-r2`。

### 6.1 panther-images-10-r1（boot-fix 重打包轮，**PROVISIONAL**）

消费 boot-fix 新构建 `panther-images-10`（活目录同一位置，只读），独立
pack-id，r2（images-08）保留不动。发布件：

- 归档 `out/panther-images-10-r1/panther-panther-images-10-r1.tar.gz`：
  **520,040,746 B**，sha256
  `5a8a8ebc82a2ff6ecf6c030b0ba74ea9e13e57efb710c95b3704e21413c7bc22`；
  `port_commit d02b56c`；归档旁有 `PROVISIONAL` 说明文件，清单内
  `release_status="provisional"` + `release_note`（随归档传播）。
- **provisional 门槛：待 boot-fix 评审闭合后方可刷机**（评审并行进行中）；
  T3-depsguard 若改变镜像内容将换构建号重打包——本发布绑定 images-10
  实测哈希（`out/panther-images-10-verify/sha256sums.txt`，Lane C 实测并与
  architecture 实测值交叉核对一致），哈希漂移防线会拒绝不一致输入。
- OHOS 源实测（panther-images-10）：system.img 2,147,483,648 B
  `b4580eff…77d687`；vendor.img 268,431,360 B `677aa6ee…08dfeb`；
  userdata.img 1,468,006,400 B `f857387a…0b3b22`；ramdisk.img 2,862,909 B
  `9d488c5a160fb36764f75e4b955639b23c0f851d37575036662422af35ffc978`。
  三大镜像尺寸与 images-08 相同 → **super 几何不变**。组装 init_boot
  恰 8,388,608 B（原始数据 2,867,200 B + AVB hash footer），
  `avbtool verify_image` 通过。updater.img 22,423,198 B / eng_system.img
  12,582,912 B 仍不入 bundle（同 §2）。
- boot-fix 内容差异（debugfs 只读核验）：vendor.img 新增
  `/etc/fstab.panther`（1,398 B）与 `/etc/init.panther.cfg`（974 B）；
  system.img 安装 `/system/etc/selinux/targeted/policy/policy.31`
  （562,865 B，sha256 `fdd613ba4e2093cf7cde86835d451c24960ab8170e40e3ada07d27186e94949f`，
  含 su/hdcd/gadget 写规则）。fstab.panther 已按 §3.2 纠偏把 system_a
  挂到 **/usr**（SwitchRoot 仅认 /usr），vendor_a→/vendor、userdata→/data
  与契约一致。

### 6.2 panther-images-11-r1（depsguard 闭合换绑轮，**FINAL 最终发布**）

消费 depsguard 闭合后的新构建 `panther-images-11`（活目录同一位置，只读，
**重取全部 6 镜像**），独立 pack-id；r2（images-08）与 10-r1 保留不动。
**门禁依据：boot-fix 复审轮 2 APPROVE + T3-depsguard 闭合（images-11 完整
入口 exit 0、全 guard True），换绑门禁全满足，故本发布不带 `--provisional`，
`release_status="final"`**（无 release_note、归档旁无 PROVISIONAL 文件；
checker 验证输出回显 `release_status: final`，repack 评审 M2）。

- 归档 `out/panther-images-11-r1/panther-panther-images-11-r1.tar.gz`：
  **520,029,941 B**，sha256
  `971d69ea3882c45a92951219656e1b09c448ac22e546896bd33cea6e9f211b40`；
  `port_commit dd00b46`（pack lane HEAD，机制同 §6.1）；OHOS 源移植提交
  **2b90f6d**（主 worktree codex/panther-ohos7 HEAD）；
  `ohos_build_id panther-images-11`；9 images / 5 provisional（逐镜像映射
  状态不变，与发布级 final 相互独立）。
- images-11 锚定表（architecture 实测，打包后 bundle/清单/发布记录逐一相符；
  锁定清单 `out/panther-images-11-verify/sha256sums.txt`）：

  | 镜像 | sha256 | size (B) |
  |---|---|---:|
  | system.img | `e397a129565279efd461a18035651a05e8df2d43d7479fb9e91e78f1a8ef969b` | 2,147,483,648 |
  | vendor.img | `5c81a1c8af7fe4858edc412f8c9386199530c9118b6191d5dba5b8427acad1c0` | 268,431,360 |
  | userdata.img | `3a5a0a75304af67c40ef739f479ca40fd1e4d3057c7f2b94f373c31aaceab3a8` | 1,468,006,400 |
  | ramdisk.img | `7d9ca567e6a1a923842218ab81b534643ef1d07485fe0fcaa22bcd84ad363935` | 2,863,400 |
  | eng_system.img | `89fc7bad6fd7f7b967a22893cec1eafb669eeafa32b02b20ceebdc38fa5e3402` | 12,582,912 |
  | updater.img | `748f044dd3caef924e3c4abe9df571f0c709a3a02ed4b2220ff256ec48f0d188` | 22,423,198 |

- **哈希漂移内容等价**：镜像哈希非确定性（ext4/F2FS 随机 UUID+mkfs 时间戳、
  cpio/gzip mtime）致 vendor/userdata/ramdisk 相对 images-10 哈希漂移但内容
  等价（已经发布件对照实证，见 task-4pack-report §9 与 task-4rebind11-report），
  旧锚定全部作废、按上表重锚。6 镜像尺寸与 images-10 全同 → **super 几何/
  容量不变**。组装 init_boot 恰 **8,388,608 B**（原始数据 2,871,296 B +
  AVB hash footer；partition_size/salt 沿用 stock 匹配值未改），
  `avbtool verify_image` 通过；组装三元组（source/product/清单）自洽。
  updater.img / eng_system.img 仍不入 bundle（同 §2）。
- 发布件自验全链（scratch 解包）：`sha256sum -c` OK → 解包 →
  `check-bundle.py` exit 0（回显 final）→ `avbtool verify_image` 通过 →
  锚定 6/6 比对一致（含解包字节逐镜像哈希复核）。
- 旧发布件不动核验：r2 tar sha256 `8fcfa767…c0ecb6d1`（520,046,497 B）、
  10-r1 `5a8a8ebc…13c7bc22`（520,040,746 B）均与各自侧车一致；
  08-r1 DEPRECATED 不动。
- 套件：47 单测 + 62 e2e **双跑全绿**（活目录已是 images-11，fixture 仍钉扎
  r2 锁定快照，默认套件漂移免疫通过；含 repack 评审 M1–M3 新探针）。

消费端（Mac）必须 **先校验后解包**，截断归档在 sha256 步骤即被拒绝、不会进入 tar：

```sh
scp "user@build-host:…/out/<id>/panther-<id>.tar.gz"{,.sha256} "$download_dir/" &&
  cd "$download_dir" &&
  shasum -a 256 -c "panther-<id>.tar.gz.sha256" &&   # 失败即止，绝不执行下一行
  tar -xzf "panther-<id>.tar.gz" &&
  python3 scripts/check-bundle.py --bundle bundle/bundle.json
```

`tests/test_pack_bundle.sh` 第 3c 节用半长截断归档实测该路径：sha256 失败、
解包目录未产生任何内容。任一步失败时保留上一版已通过校验的 bundle，换新下载目录重试。
