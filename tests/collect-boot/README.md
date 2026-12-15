# collect-boot 离线回归测试（mock hdc）· 第三轮 T5-collect-fix3

对 `scripts/collect-boot.sh` 的失败模式回归测试，全程不接触真实设备：
所有 hdc 交互由 bash mock shim 回放，产物全部落在 gitignore 的
`out/collect-boot-verify/` 内。

## 运行

```bash
bash tests/collect-boot/run-mock-tests.sh
```

- 仓库根自动从脚本位置推导（`tests/collect-boot/../..`），可用 `REPO=<path>` 覆盖。
- 依赖：**bash ≥4**（harness 用关联数组 `declare -A`）+ coreutils + **python3**
  （仅用于从 nonce shim 派生 4 个变体 shim）。**被测采集脚本本身**只需 bash ≥3.2
  （带空数组守卫）+ coreutils，无 python 依赖——两者依赖分开，见 `docs/collect-boot.md`。
- 退出码：全部用例与预期 rc 一致 **且证据结构门通过** → 0 并打印
  `ALL 47 CASES MATCH EXPECTED RC + STRUCTURE GATE PASS`；任何不一致 → 1 并打印
  `MISMATCH`/`MISSING CASE`/`STRUCT-FAIL`。
- 结果明细：`out/collect-boot-verify/results.tsv`（用例名 / 实际 rc / 参数），
  每用例日志与 hdc 调用序列在 `logs/`，证据结构检查在 `logs/evidence-inspection.log`。

## mock 协议（nonce 哨兵）

shim（运行时生成于 `out/collect-boot-verify/bin/hdc`）按 `MOCK_SCENARIO` 目录回放：

- `list targets` → `targets.txt`；`list.rc` 注入 hdc 传输层失败。
- `shell '<cmd>; echo "__RC_<nonce>_$?"'` → 从被包裹命令中**提取本次调用的 nonce**，
  剥掉哨兵后按命令名映射到 `<name>.out`（stdout）/ `<name>.err`（stderr）/
  `<name>.rc`（**远端命令**退出码，经 nonce 哨兵 `__RC_<nonce>_<rc>` 回传）/
  `<name>.hdcrc`（**hdc 传输层**退出码，默认 0，与真实 hdc 恒 0 一致）。
  nonce 解析失败 → exit 64（协议漂移会被门捕获）。
- 真实 hdc 不传回远端退出码（见 `docs/collect-boot.md` 源码结论），
  因此 mock 用 nonce 哨兵模拟远端 shell 的 `echo __RC_<nonce>_$?`，用 `.hdcrc`
  单独模拟传输层。

**变体 shim**（由 nonce shim 派生，注入特定缺陷）：

- `hdc-nosent`：抑制 abilities 的哨兵回传（模拟截断丢哨兵，N1a）。
- `hdc-late`：在真哨兵之后迟到追加伪造 token（N1b）。
- `hdc-echo`：C++ PTY 命令回显前导行 + ONLCR CRLF（R2）。
- `hdc-race`：在 uptime 调用处设屏障，同步两个并发实例（N2）。

每个用例把被测脚本复制到 `cases/<name>/scripts/`（伪造仓库根），
既隔离证据目录，又真实检验脚本的仓库根锚定（I3）。

## 用例覆盖（47 = 32 第一轮 + 7 第二轮 + 8 第三轮）

### 第一轮 32 用例（expected-rc 全符）

- tester T5-collect-verify 的 25 个用例全部重跑（含契约六类失败模式与正常路径）。
- 三个已复现绕过的封死证明：`falsepass-probe`（#13 假成功）、
  `cross-build-dup`（#20 跨 build-id 重复 boot）、`bypass21-newdir`（#21 换 cwd 绕过）
  ——修复后均 rc=1。
- 加固用例：`word-boundary`（能力名子串不算数）、`hdc-transport`（传输层 rc≠0）、
  `multi-col`（M6 首列解析）、`arg-flag-as-value`（M5 不吞 flag）、
  `force-unlock`（I4 陈旧锁恢复）、`bad-uptime`（M6 uptime 格式断言）。
- `hidden-workdir` 预期 rc=0：残留中间目录不参与去重（失败尝试未归档证据，
  同一 boot 重试合法；并发由锁保证），与 tester #22 的判定一致。

### 第二轮 7 个门用例（评审 P3/P3b/P4/P5/P6/P7/P8 固化）

| 用例 | 对应 | 构造 | 预期 rc |
|---|---|---|---|
| `sentinel-decoy-trunc` | N1a/P3 | hdc-nosent 丢 abilities 哨兵 + 输出内伪造 `__RC__0` | 1 |
| `sentinel-late-fake` | N1b/P3b | hdc-late 真哨兵后迟到伪造 token | 1 |
| `abilities-prose-bypass` | R1/P5 | rc=0 + `AbilityManagerService is not responding` 措辞 | 1 |
| `abilities-failover-noise` | N3/P6 | 干净目标列表行 + 别处 failover 注释噪声 | 0 |
| `pty-echo-preamble` | R2/P7 | hdc-echo 命令回显前导行 + CRLF | 0 |
| `force-live-warn` | N4/P8 | --force-unlock 夺活锁（须告警） | 0 |
| `concurrent-cross-build` | N2/P4 | hdc-race 屏障同步两实例，同 UUID 异 build | 0（恰一归档） |

`concurrent-cross-build` 的判定：两实例 rc 恰一 0 一 1、归档数=1、索引行=1
（全局锁 + mv-then-index 复核回滚保证同 UUID 不双重归档）。

### 第三轮 8 个门用例（评审轮 2 P4/P10/P11/P13/P18/P19b/P21/P22 + M-a 固化）

| 用例 | 对应 | 构造 | 预期 rc |
|---|---|---|---|
| `bootid-multi-uuid` | P10 | boot_id 输出含两条 UUID 行（前置诱饵） | 1（count==1 fail-closed） |
| `pid1-no-trailing-newline` | P13 | `printf '/init'` 无尾换行，哨兵粘行尾 | 0（拆行后规范化=/init） |
| `global-crosshost` | M-b/P18 | 全局锁 info host=some-other-host | 1（禁自动夺锁，锁保留） |
| `global-force-live` | M-d/P21 | 全局活锁（pid=1 本机）+ --force-unlock | 0（夺锁须 WARNING） |
| `dedup-crlf-external` | M-e/P22 | 外来 CRLF boot_id.txt（B0 夹具）+ B1 同 UUID | 1（去重命中，恰一归档） |
| `errtrap-capture-death` | P19b | fake awk 命中 capture 末行提取（set -E） | 0（rc≠0 且现场留存） |
| `global-race-x10` | M-b/P4×10 | 跨 build 并发 10 次 | 0（每次恰一归档/索引、无 ENOENT 死亡） |
| `global-stale-x5` | M-b/P11×5 | 陈旧全局锁并发夺取 5 次 | 0（每次恰一归档、无 EEXIST 双夺） |

`errtrap-capture-death`/`global-race-x10`/`global-stale-x5` 为合成门用例：其 rc 由
harness 按结构条件计算（现场留存数 / 多次试验恰一归档计数），再入 expected-rc 门。
`global-race-x10` 用 `hdc-race` 屏障同步两实例并重复 10 次，要求每次恰一成功、
归档=1、索引=1、日志无 `No such file or directory`/`Unexpected failure`（封死 info-ENOENT
死亡）；`global-stale-x5` 预置死 pid 全局锁重复 5 次，要求无 `File exists`/`Unexpected
failure`（封死 EEXIST 双夺）。`errtrap-capture-death` 把仅对 `NF{l=$0}` 末行提取失败的
fake awk 置于 PATH 首位，验证 `set -E` 使 ERR trap 继承进 `capture()` 而留存现场。

## 证据结构门（R3，已入 rc 门，不再仅 informational）

全部用例跑完后统一断言，任一不符即 `STRUCT-FAIL`（rc=1）：

- `normal` 证据树完整（raw/规范化/stderr/commands.tsv/target/timestamp 到齐）。
- `commands.tsv` 恰为**四列**（name/command/hdc_rc/remote_rc）× **7 行** + 表头。
- 7 条命令均有 `<name>.raw.txt`。
- `cr-strip`：raw CR 计数 > 0（abilities=4、其余=1），规范化副本 CR 计数全 0。
- 失败用例均保留 `failures/failed-*` 现场。
- 锁清理：残留 `.collect-lock` 仅 `stale-lock` 夹具；`.collect-global-lock` 仅
  `global-crosshost` 外来夹具（须保留 host=some-other-host，未被夺取）；残留 `.boot-*`
  目录仅 `hidden-workdir` 夹具（`.boot-id-index` 为文件，不计）。
- `force-live-warn` 与 `global-force-live` 日志含 `WARNING`（N4/M-d 夺活锁告警）。
- 第三轮：`no-device` 日志含干净消息 `HDC target is not connected` 且**无**
  `unbound variable`（M-a bash3.2 空数组守卫）；`dedup-crlf-external` 归档数=1（M-e）；
  `pid1-no-trailing-newline` 规范化 pid1=`/init` 且已归档（P13）；`bootid-multi-uuid`
  有失败现场且无归档（P10）；`global-crosshost` 无归档（M-b 拒夺）。