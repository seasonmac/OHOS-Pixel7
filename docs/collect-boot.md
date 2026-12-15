# collect-boot.sh 使用说明（T5-collect-fix 加固版 · 第三轮 T5-collect-fix3）

从 OpenHarmony 真机经 hdc 采集"每次冷启动"证据：唯一 boot ID + 期望构建标记 +
必需命令到齐才判成功。任何采证命令失败、内容不符、重复 boot 均返回非 0。

**兼容性声称（第三轮收窄，M-a，分开写明）**：
- **采集脚本 `collect-boot.sh`**：纯 bash **≥3.2** + 标准 coreutils，无 python 依赖。
  无 mapfile 等 bash4 专有构造；空数组展开用 `${candidates[@]+"${candidates[@]}"}`
  守卫（bash <4.4 在 `set -u` 下把空数组 `"${arr[@]}"` 视为未绑定会崩，守卫后安全）；
  所有 `mktemp` 均带显式模板（BSD mktemp 拒绝裸 `mktemp`）。
- **测试 harness `tests/collect-boot/run-mock-tests.sh`**：需 bash **≥4**（关联数组
  `declare -A`）+ **python3**（仅用于派生 4 个变体 mock shim）。这是 harness 专属依赖，
  **不是**采集脚本的依赖。

## 用法

```bash
bash scripts/collect-boot.sh --target <serial> --build-id <id> --run <1|2|3> [--force-unlock]
```

- 证据根锚定**脚本所在仓库根**（`readlink -f $0` 后 `dirname/..`，符号链接安全、
  与当前 cwd 无关）：成功证据 `out/<build-id>/evidence/boot-<run>/`，失败现场
  `out/<build-id>/failures/failed-<run>-<ts>-<pid>/`，跨 build 索引 `out/.boot-id-index`。
- `HDC_BIN` 可覆盖 hdc 路径（mock 测试用）；`OHOS7_REQUIRED_ABILITY` 可覆盖
  必需系统能力名（默认 `AbilityManagerService`）。**该值须为纯标识符**
  （`^[A-Za-z][A-Za-z0-9_]*$`），否则 exit 2——防止正则元字符弱化整行断言（N7/R1）。

## 关键语义（相对 88 行原版的变化）

### 远端退出码（C1/N1）——源码结论：hdc shell 不传回远端 rc

只读取证于隔离树 `.build/openharmony/developtools/hdc/`（C++ 与 rust 两套实现一致）：

- C++ daemon `src/daemon/shell.cpp`：命令在 PTY 中执行，输出经
  `CMD_KERNEL_ECHO_RAW` 流式回传；`FinishShellProc` → `TaskFinish()` 不携带退出码，
  `waitpid` 的 status 仅用于 cleanup 日志。
- C++ host `src/host/main.cpp`：`RunClientMode`（:213）的返回值在 :648 被忽略，
  :650 硬编码 `_exit(0)`。（措辞修正：该函数并非"各路径均 return 0"——存在
  `return -1` 分支，如 serverListenString 为空，但其返回值同样被上层忽略，
  故"host 进程退出码不反映远端命令成败"的结论不变。）
- rust `hdc_rust/src/daemon_lib/shell.rs`（:256–281）仅 debug 日志记录
  `exit_status`；`hdc_rust/src/host/client.rs:407` 同样 `exit(0)`。rust 另有一次性
  `sh -c`+管道路径（`task_for_shell_execute`，shell.rs:710–714），子进程 status 亦仅
  debug 日志，结论同样成立。

因此 `hdc shell` 的进程退出码只反映本地传输/客户端状态，**恒不反映远端命令成败**。

**N1 加固（nonce 哨兵）**：脚本对每条命令包装 `'<cmd>; echo "__RC_<nonce>_$?"'`，
其中 `<nonce>` 为**每次调用随机生成**的 12 位十六进制串（`$RANDOM`×3）。解析要求：

1. 输出的**最后一条非空行**精确匹配 `^__RC_<nonce>_[0-9]+$`；
2. 该 nonce 哨兵 token 在**全文唯一**（`grep -c` 计数恰为 1）。

两者任一不满足 → 按"哨兵缺失/被伪造/输出截断"**fail-closed**。这封死了第一轮
`grep -oE '__RC__[0-9]+' | tail -1`（全文末 token、无 nonce、无唯一性）的两类欺骗：
N1a（截断丢真哨兵 + 输出内伪造 `__RC__0`）、N1b（真哨兵后迟到追加伪造 token）。
远端 rc≠0、哨兵缺失/非法、hdc 传输 rc≠0，三者任一成立即判失败并留存现场。
rc 比较用**字符串**比较（`!= "0"`），避免前导零 token 被按八进制解释。

**P13（第三轮，无尾换行容忍）**：若远端命令输出**无尾换行**（如 `printf '/init'`），
哨兵会被粘在最后一条内容行尾（`/init__RC_<nonce>_0`），使末行精确匹配假失败。
第三轮在末行检查前用 POSIX awk（`match/substr/RSTART`，GNU/BSD 通用）把**粘在行尾的
`__RC_<nonce>_[0-9]+$` 后缀拆到独立行**，再做末行匹配与整行去哨兵规范化。如此
`printf '/init'`（无 `\n`）规范化为 `/init` 且 rc=0，不再假失败；唯一性计数仍按
nonce 精确匹配，伪造/中途哨兵照样 fail-closed（不弱化 N1）。

### 内容断言（C1/M3/R2）——独立行匹配，容忍 PTY 回显前导行

每条命令都有与命令对应的格式断言，而非仅"非空"。**R2 加固**：C++ daemon 的 PTY
路径全源码无 `tcsetattr/cfmakeraw`，设备侧 PTY 从默认 termios（ECHO|ICANON|ONLCR 开）
起步，命令回显/提示符可能成为输出首行。故断言一律改为"**存在独立行匹配**"，
而非 `head -1`/全文全等：

- PID1 须有一行匹配 `^([^[:space:]]*/)?init$`（`/init`、`/system/bin/init` 通过，
  `/fooinit` 拒绝）；
- 版本须有一行匹配 `^OpenHarmony-7\.0([.]|$)`（7.0/7.0.x 通过，7.00/6.x 拒绝）；
- 构建标记须有一行与 `--build-id` **全等**（`grep -Fxq`）；
- boot ID 规范化输出须**恰含一行**小写 UUID（`grep -Ec` 计数 **count==1**，P10）：
  多 UUID 行（如前置诱饵 UUID）→ fail-closed rc=1，防止归档错误 boot_id 致去重失效；
  再用 `grep -Eo` 提取该独立行；
- uptime 须有一行为两个数值字段；
- 挂载须含 system(/usr)+vendor+data（awk 逐行扫描）。

去重/复核同样用独立行提取 UUID（`boot_id_of`），不再对归档 `boot_id.txt` 全文全等，
以免回显前导行造成假失败。**M-e（第三轮）**：`boot_id_of` 先 `tr -d '\r'` 再匹配，
使外来/遗留 **CRLF** 格式的 `boot_id.txt` 也能被去重命中（探针 P22 曾 archives=2）。

**abilities（R1/N3 双向收口）**：先用**词边界**噪声过滤
`(^|[^[:alnum:]])(error|fail)(ed|ure|s)?([^[:alnum:]]|$)` 剔除错误行——词边界避免
子串误杀合法行（如 `AbilityManagerService (failover ready)`，N3）；再要求目标能力
以**独立列表行**出现（容忍缩进 `^[[:space:]]*<ability>[[:space:]]*$`）。如此
`AbilityManagerService is not responding`（rc=0 的错误措辞、不含 error/fail 关键词）
**不是**合法列表行 → 判失败（R1），封死第一轮"词边界命中 + 黑名单无关键词"的假成功。

### 证据留存（I1/I2）

- `commands.tsv`：四列 `name / command / hdc_rc / remote_rc`，7 条命令各一行
  （成功失败都记录；哨兵缺失记 `NA`）。
- `<name>.raw.txt`：字节级原始输出（含 CR 与哨兵，未经改写）；
  `<name>.txt`：规范化副本（去 CR、整行去哨兵），校验用副本；
  `<name>.stderr.txt`：**hdc 客户端本地 stderr**（语义澄清：PTY 路径下远端 stderr
  并入 stdout 进 raw，此文件并非远端 stderr；rust `sh -c` 管道路径远端 stderr 亦
  多并入 stdout）。
- 失败时工作目录整体改名留存到 `out/<id>/failures/failed-<run>-<ts>-<pid>/`
  （pid 后缀避免同秒重名嵌套），不再被 trap 删除；成功时原子 `mv` 为 `boot-<run>/`。
- **N5/P19b（第三轮 errtrace 修正）**：索引在 `mv` 归档**之后**写入；并设 `ERR` trap，
  `fail()` 之外的意外 `set -e` 死亡（mktemp/mv/磁盘满等）也保留现场，而非被 cleanup
  直接删除。第三轮加 **`set -E`（errtrace）**，使 ERR trap **继承进函数体与命令替换**——
  此前 `capture()` 内部工具意外死亡（如 awk 故障）不会触发 trap、现场被 cleanup 删除
  （探针 P19b 实证）；加 `-E` 后 `capture()` 内死亡同样留存 `failed-<run>-<ts>-err-<pid>/`。
  `on_err`/`fail` 的 `date` 加 fallback（`date … || printf 'ts-unknown-<pid>'`），
  使缺 date 二进制时现场留存仍成立。

### boot ID 唯一性（I3/N2）

- 采集前查 `out/.boot-id-index`（跨 build-id 共享，**字段精确**匹配 boot_id 列，
  记录 boot_id/build/run/target/时间），并全量扫描 `out/*/evidence/boot-*/boot_id.txt`；
  任一命中同一 boot UUID → 失败。换 cwd、换 --build-id 均无法把同一次 boot
  重复记录为"新证据"。
- **N2 加固（全局锁）**：锁按 build-id 隔离，而查重/索引跨 build 全局。第一轮
  "扫描→索引 append→mv"段无全局锁，跨 build-id **并发**采集可双重归档（探针 P4
  3/3 复现）。第二轮在该段外加**全局 mkdir 锁** `out/.collect-global-lock`，把
  "查重→归档→索引→复核"串行化；并采用 **mv-then-index + 复核回滚**双保险。
- **M-b（第三轮，全局锁原子化/防误夺）**：第二轮 `mkdir`→写 `info` 之间存在非原子
  窗口，并发实例会把"尚无 info 的锁"误判陈旧而 `rm`+`mkdir` 夺锁，导致持锁者写 info
  时 ENOENT 死亡（P4 6/10）、陈旧锁双夺 EEXIST（P11 2/5）、跨主机自动夺锁（P18）。
  第三轮收口：
  1. **info 原子发布**：`mkdir` 抢占后立即把 info 写入临时文件再 `mv` 进锁目录；
  2. **无 info 锁按 mtime 宽限判活**：年龄 < `GLOBAL_GRACE`(10s) 视为"正在发布"→
     报错重试，**绝不**夺新锁（封死 mkdir→publish 窗口）；超宽限才判崩溃陈旧；
  3. **陈旧锁原子夺取**：用 `mv 锁 锁.stale.<pid>.<rand>`（rename 原子，仅一个进程
     成功）取代 `rm`+`mkdir` 两步，封死 EEXIST 双夺；败者重试循环再判活；
  4. **跨主机禁自动夺锁**：info 的 host 与本机不同 → pid 判活无意义 → **报错**
     （除非 `--force-unlock`），不再自动夺取（P18）；
  5. **cleanup 所有权令牌核对**：锁 info 含唯一 `token`，cleanup/释放仅当
     `grep -Fxq token=<本进程令牌>` 命中才删，**绝不误删他人锁**（兑现下文承诺）；
  6. **回滚索引重写原子化/锁内**：复核冲突时索引重写用 `mktemp 模板 + mv`（原子
     rename）且全程在全局锁内，防孤儿索引行。
- **M-d（第三轮，全局 --force-unlock）**：全局锁支持与每 build 锁一致的
  `--force-unlock`——夺取**活锁/跨主机锁**时打印 `WARNING` 后 proceeds（P21）；
  夺陈旧锁无告警。回归 P4×10、P11×5、P18 均须恰一归档、无 info-ENOENT 死亡、
  跨主机 rc≠0 且不夺锁。
- 残留隐藏中间目录（`.boot-*`）**不参与**去重：崩溃的尝试没有归档证据，
  对同一 boot 重试是合法的；并发由锁保证。

### 锁与陈旧恢复（I4/N4/N7）

- 锁为目录 `out/<id>/evidence/.collect-lock`，mkdir 原子抢占；
  持锁后写入 `info`（pid/host/UTC 时间戳/**token 所有权令牌**）。
- **N7 判活**：`holder_alive` 读取 info 的 **host 字段**（跨主机 pid 无意义 → 判
  不可验证），`kill -0` 失败再查 `/proc/<pid>`（**EPERM**：他人进程仍存在 → 判活，
  避免误判 stale；Linux 有效）。
- 遇锁时打印锁路径、holder 信息与明确指引（手动 rmdir/rm -rf，或 `--force-unlock`）；
  活锁则提示等待。
- **N4**：`--force-unlock` 夺取**活锁**时打印 `WARNING`（显式旗标仍 proceeds，
  但告警提示可能打断并发采集）；夺陈旧锁则无告警。
- 失败进程只清理**自己持有**的锁，绝不误删他人锁。**第三轮（M-b）兑现**：cleanup
  与显式释放都先核对 info 的 `token` 是否等于本进程令牌，命中才 `rm -rf`；即便锁
  在极端竞态下被他人夺取，本进程也不会误删（令牌不符即跳过）。

### 其他（M1/M2/M4/M5/M6）

- 所有失败路径都有显式 stderr 诊断（不再静默 exit）。
- `hdc list targets` 单独校验退出码：hdc 自身故障报 "hdc list targets failed"，
  与"目标不在列表"区分。
- 多设备未指定 --target 时打印候选列表辅助选择。
- 参数解析不吞 flag（`--target --build-id …` 直接报缺值）；未知参数 exit 2。
- 设备列表按**首列**解析（容忍未来带状态列的输出），字面量剔除 `[Empty]`；
  用 while-read 而非 mapfile（bash 3.2 兼容，N6）。
- 增采 `/proc/uptime` 并与 boot_id 一起归档，供新鲜度交叉核对；
  timestamp 仍为主机 UTC 时间（设备时间基准未变，见报告 concerns）。

## 真机冒烟首验（R2，进入正式采证战役前必做）

OHOS 7.0 镜像实际搭载哪套 hdc daemon **尚未真机验证**（本轮禁碰设备）。两套实现
的回显/CR 行为不同，直接决定断言与哨兵是否成立：

- **C++ daemon（PTY 路径）**：默认 termios ECHO/ONLCR 开 → 可能有命令回显前导行
  与 CRLF。脚本已用独立行匹配 + 去 CR 容忍。
- **rust daemon（`sh -c`+管道路径）**：无回显、无 CR。

首验步骤（只读、不采证归档）：

```bash
# 1) 哨兵是否原样回传（nonce 形式）：期望末行恰为 __RC_<nonce>_0
hdc shell 'true; echo "__RC_smoke_$?"'
hdc shell 'false; echo "__RC_smoke_$?"'   # 期望末行 __RC_smoke_1
# 2) 回显/CR 形态：观察是否出现命令回显前导行、行尾是否带 \r
hdc shell 'cat /proc/sys/kernel/random/boot_id' | cat -A
# 3) daemon 形态：确认镜像搭载 C++ 还是 rust hdc（决定 PTY vs 管道）
```

若哨兵不回传或回显形态超出独立行匹配的容忍范围，须先调整采集脚本再正式采证。

**M-c（第三轮，仅文档不改代码）——abilities 列表形态须真机确认**：整行断言维持
**fail-closed**（目标能力须为独立列表行 `^[[:space:]]*<ability>[[:space:]]*$`）。
真机首验时**必须确认 `hidumper -ls` 的实际列表形态**：若真实输出是**带注解的行**
（如 `AbilityManagerService (pid=123)`、`AbilityManagerService [running]`），整行
断言会**拒绝**这类行而判失败。本轮不放宽断言（避免重新打开 R1 假成功口子）；
须按真机实测形态再决定是否、以及如何放宽（例如仅在确认注解格式后剥离已知后缀）。
首验命令：`hdc shell 'hidumper -ls' | cat -A`，核对目标能力行的确切字节形态。

## 回归测试

```bash
bash tests/collect-boot/run-mock-tests.sh   # 47 用例，全 mock，不碰真机
```

32 个第一轮用例 + 7 个第二轮门用例 expected-rc 全符（39 旧用例不回归），再加
8 个第三轮新增门用例全绿（bootid-multi-uuid / pid1-no-trailing-newline /
global-crosshost / global-force-live / dedup-crlf-external / errtrap-capture-death /
global-race-x10 / global-stale-x5），且**证据结构断言已入 rc 门**（R3：raw CR 计数、
commands.tsv 四列×7 行、失败现场保留、锁清理、第三轮 M-a/M-b/M-d/M-e/P10/P13 结构断言）。
harness 需 bash≥4 + python3（见上「兼容性声称」）。详见 `tests/collect-boot/README.md`。