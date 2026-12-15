# 刷机门禁（flash-gate）：调试通道构建变体依赖 + 首阶段失败兜底

登记：T4-boot-fallback（hdcd 专项复审 m2 固化 + I1 兜底记录），基线 commit `66bc50f`。
精度折叠（T4-pack-rebind13，m-1/m-2）：init→su 转换引用更正为
`ohos_policy/developtools/hdc/system/su.te:354`；hdcd.cfg `secon` 澄清为镜像安装值
（root 变体 hdcd.root.cfg），源码路径已在 fresh13 隔离树只读核实。
本文档是刷 boot/system/vendor 等镜像前的**必查项**；取证来源为源码 sepolicy
（`base/security/selinux_adapter/sepolicy/`）与 FINAL 发布件
`ohos7-pack-wt/out/panther-images-11-r1/bundle`（只读），未读活构建目录。

## 1. hdcd 调试通道依赖 debug/root 构建变体（m2）

- OHOS 无 Android adbd；调试守护是 **hdcd**（`/system/bin/hdcd`，hdc shell 服务端）。
- hdcd 以 **`u:r:su:s0` 域**运行——这是**镜像安装值**，不是源码值：源码
  `developtools/hdc/src/daemon/etc/hdcd.cfg` 实为 `secon u:r:hdcd:s0` / `uid shell`；
  安装的是 root 变体 `hdcd.root.cfg`（`developtools/hdc/src/daemon/etc/BUILD.gn:37-50`
  按 `build_variant` 选择：默认 `root`（`build/common.gni:15`）→ 以 `hdcd.cfg` 名安装
  `hdcd.root.cfg`；仅 `user` 变体安装源码 hdcd.cfg）。`hdcd.root.cfg` 共 167 行：
  `secon u:r:su:s0`（:163）、`uid root`（:91）、`setuid true`（:93）。
  init→su 域转换由 `ohos_policy/developtools/hdc/system/su.te:354` 允许
  （`allow init su:process { rlimitinh siginh transition getattr };`），`su.te:15`
  neverallow `{ domain -init }` 豁免 init。（旧引用
  `ohos_policy/startup/init/system/init.te:354` 有误：该行实为
  `allow init hilog_input_socket:sock_file { getattr relabelto };`，与 init→su 转换无关。）
- **`su` 域与 `permissive su` 均由 `debug_only` 宏块展开**，依赖 `build_with_debug`：
  - `sepolicy/base/public/type.te:123-126`：`type su` 等定义在 debug_only 块内；
  - `glb_te_def.spt`：`debug_only = ifelse(build_with_debug, enable, $1, )`；
  - `su.te:14`：`permissive su`（同 debug_only 块，developtools/hdc/system/su.te）。
- FINAL `system.img:/system/etc/selinux/targeted/policy/policy.31` **含 su 类型**
  （strings + 子串正则复核；注意相邻可打印字节会使 `grep -x` 精确匹配漏配）
  ⇒ debug_only 已展开 ⇒ **当前镜像是 debug 变体**。hdcd 跑在 permissive su 域，
  对 usb-ffs/functionfs/configfs/network/hdc 数据目录即使缺 allow 也仅审计不阻断。
  （permissive 标志本身未用 seinfo 直接解析——服务器无 setools；由 debug_only
  展开逻辑推断，依据充分但标注为推断。）
- **风险**：若刷 **user 变体**镜像（未开 build_with_debug），policy 无 su 域
  → init 无法转换到 `u:r:su:s0` → **hdcd 起不来 → 无调试通道 → 须手动按键进 fastboot**。
- **门禁要求（刷机前必核，任一不满足即禁刷）**：
  1. 从待刷 system.img 离线抽取 policy.31，确认含 `su` 类型（用子串正则，勿用 `grep -x`）；
  2. 或核验该镜像构建记录 `build_with_debug` 生效（debug 变体）。
  3. 待刷 system.img 安装的 `/system/etc/init/hdcd.cfg` `secon == u:r:su:s0`
     （root 变体，`build_variant != "user"`）：源码 hdcd.cfg 为 `hdcd:s0`/`uid shell`，
     只有 `hdcd.root.cfg` 会以 `su:s0`/`uid root`/`setuid true` 安装；若误装 user 变体，
     hdcd 配置语义改变且 policy 无 su 域，调试通道不可用。

## 2. 首阶段挂载失败兜底（I1，本轮修复）

- 原行为：`init_firststage.c DoMountRequired` 中 required 挂载失败（上游 :143）或
  super dm-linear 建立失败（0004 补丁分支）→ `abort()`；init 信号处理仅注册
  SIGCHLD/SIGTERM、无 SIGABRT → PID1 终止 → 内核 panic → boot-loop，**无软件兜底**，
  只能手动按键进 fastboot。
- 现行为（0004 补丁 `FirstStageFailToBootloader` helper）：两处失败分支改为
  **best-effort 直接 syscall**（首阶段不走 reboot 模块引擎，ExecReboot 路径不可靠）：
  `syscall(__NR_reboot, LINUX_REBOOT_MAGIC1, LINUX_REBOOT_MAGIC2,
  LINUX_REBOOT_CMD_RESTART2, "bootloader")`；
  - syscall 返回 <0（失败/不支持）→ 保留旧行为 `abort()` 兜底，**不劣于现状**；
  - syscall 成功 → `while (1) { }` 等待内核异步重启，不返回挂载流程。
- **真机 RESTART2→fastboot 行为未验证**（属 t4boot-device）；本轮仅离线机制验证
  （逐字抽取 harness 13 用例 + gcc 语法门禁 + 补丁 roundtrip）。
  dm-linear super 建立的真机验证同样待 t4boot-device。

## 3. USB hdc 显式启用（m1）

`device/board/google/panther/cfg/init.panther.cfg` boot job：
- `persist.hdc.mode` 由 `tcp` 改 **`all`**（USB+TCP 双通道；hdcd main.cpp
  `workMode == "all"` 分支强制 `g_enableUsb = true`、`g_enableTcp = true`，
  不改写独立开关键语义）；
- 显式新增 **`setparam persist.hdc.mode.usb enable`**（不依赖 hdc.para 默认值，
  防参数漂移）；`persist.hdc.mode.tcp enable` 保留。
- 首启无网络时 TCP(5555) 不可达属预期，USB hdc 为保底通道（真机握手待 t4boot-device）。

## 4. Backlog（不在本轮）

- **m3（defer）**：hdcd.cfg replace job（OTA 替换路径，仅 `persist.hdc.replace=true`
  触发）拷贝路径与基础镜像 platformsdk 库布局（`/system/lib64/platformsdk/libuv.so`）
  不一致；首启无影响，另案处理。