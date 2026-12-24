# Pixel 7 动画回调与面板时序

2026-12-24，panther，p0-comparison-01，OpenHarmony 7.0.0.39，6.1.162。同一启动、同一 DevProbe 测试分发签名。原始记录位于主机 out/p1-live。测试结束面板恢复为 90 档，已卸载测试包并确认息屏。

## 观测

wake90.log 记录亮屏时独立 ftrace 实例的 dpu/dsi_tx。驱动发送 60 08、F7 0F，符合 panel-samsung-s6e3fc3-p10.c 的 90 Hz 请求。面板 refresh_rate 和 op_hz 都为 90，3.03 秒中 TE 增长 183。最后额外读取 power_mode 超时，退出清理执行。未确认面板内部是否采纳请求，未直接操作寄存器。

分别临时选择系统支持的两档，前两次使用同一进程。动画启动约一秒后，取前 8 个相邻秒级区间计算 TE 和完成速率，另一个独立原生客户端采集 241 次 NativeVSync 回调。间隔 P95 为第 228 个有序样本，不代表应用呈现帧时间。

| 日志 | 档位 Hz | TE / 完成每秒 | GetPeriod ms | VSync 时间戳间隔 P95 ms | 回调到达间隔 P95 ms | ArkUI 完成耗时 ms |
|---|---:|---:|---:|---:|---:|---:|
| ab90.log | 90 | 60.199 / 60.199 | 16.6025 | 16.6374 | 17.3398 | 20009 |
| ab60.log | 60 | 60.199 / 60.199 | 16.6028 | 16.6101 | 17.2237 | 20008 |
| logical90.log | 90 | 60.199 / 60.199 | 16.6020 | 16.6037 | 17.3202 | 20010 |

三轮均在约 10 秒时结束连续提交。第三轮临时指定 FinishCallbackType.LOGICALLY，同样延迟，已撤回该实验改动。未解决面板 90 Hz 问题。

## 完成通知失败

agent.log 同一进程在 22:25:14.035 发起代理注册，16.491 启动动画，RenderService 在 26.518 报 SendCommand no application agent registered，36.495 客户端触发超时，36.501 收到完成回调。rs_implicit_animator.cpp 的 ProcessAnimationFinishCallbackGuaranteeTask 按估计时长两倍兜底。该错误也在其他 PID 出现，尚未验证具体影响范围。

GKI drivers/android/binder.c 的单向事务将 t->from 置空，无发送线程时返回 sender_pid 0。OHOS BinderInvoker 从 tr.sender_pid 获取调用方 PID。RSClientToRenderConnectionStub 用 GetCallingPid() 注册代理，RSMainThread::SendCommands 按动画所属进程查找代理。原代理注册请求使用 TF_ASYNC。补丁 0077 仅将这次注册改为 TF_SYNC，沿用服务端进程身份识别。尚未在真机直接记录注册键或验证补丁效果。

构建机以 p0-1223/clean 的 Ninja 编译参数及已有依赖在 .build/rs-agent.MTFtgUSo 中单编代理并重新链接 librender_service_base.z.so。候选 SHA-256 为 a041a2b989053532a458fdb355a9f6068d2b2fb100c4c7dbf16a6c4e659a25b2，未部署。默认源码产物和候选动态导出集合一致，与真机旧库比较均多一个 RSSurfaceOhosGl 共享对象的虚表符号。见 [P0 差异](../p0-outstanding.csv)，该路径使用 pinned_input。不能用旧库覆盖候选做验收，也不能用符号比对替代部署验证。保留 P0 基线及原始哈希。

## 复测

使用当前镜像匹配的 SDK 和库。按 [DevProbe](../../tools/devprobe/README.md) 安装并启动，使用 uitest dumpLayout 确认 probeMotion 按钮中心 X、Y。关闭 WebGL。仅在原档位为 90、0 对应 90 且 1 对应 60 的开发机上运行。保持设备连接，脚本结束核对 restored 90 和 activeMode。异常断开时需先确认实际模式。

```bash
mkdir -p out/p1-live
hdc -t "$SERIAL" file recv /system/lib64/platformsdk/librender_service_client.z.so out/p1-live/librender_service_client.z.so
sh tools/graphics/cadence-build.sh
for hz in 90 60; do
  log="out/p1-live/retest-$hz.log"
  sh tools/graphics/cadence.sh "$SERIAL" "$hz" "$X" "$Y" | tr -d '\r' > "$log"
  python3 tools/graphics/cadence.py "$log" --hz "$hz"
done
```

脚本以 9.5 至 10.5 秒为本场景回调验收范围。另核对系统日志中对应 PID 无代理缺失及超时告警、面板持续提交约 10 秒、启动和切换无回退。脚本不对 90 Hz 达标作判断。部署后需确认加载库的 SHA-256，复测多进程、重启及应用退出。

## 服务端修复与真机对照

后续检查发现 RSClientToRenderConnection 在同步创建连接时已经保存 remotePid_，清理代理时也用该值。改为仅在注册进程号为 0 时取连接所有者，所有者无效则返回错误。正常非零调用保持原有处理。撤下先前未部署的客户端 0077 补丁，保留原有异步接口。适配放在 ports/phone/rs/rs_client_to_render_connection.cpp.patch，随 sources.json 指定的组件编译，并校验源文件及补丁后摘要。

构建机 p0-1223/clean/.build/openharmony/out/panther/rsOwner.Hdm4lPrl 用当前 GN 规则、p0-core01 组件源码和新补丁编译 10 个单元并链接。服务库 SHA-256 为 ec0a867637dbb2b9e924eaf7ad229e39fc09178469d6ff5e8a8b47b539764e1b。与真机库的 NEEDED 和 SONAME 一致，原导出仍在，新增 RSVideoDelay 相关符号和 tolower 导入。源码构建与旧库还有差异，本轮对照证明候选库整体有效，未做只改变一处代码的二进制对照。

临时挂载在 HDC 命名空间的首次尝试没有改变服务映射，rs-trial.log 确认已恢复。第二次在服务所在命名空间加载候选文件。rs-trial2.log 和 owner-maps.log 显示候选服务映射为 103:0f / 32097，挂载随即分离，原客户端仍为 fe:00 / 4921。基础服务、分配器、合成器随 RenderService 重启，HDC 进程保持。以下均为原版 DevProbe 的默认完成回调。

| 记录 | 服务库 | 档位 Hz | 进程 | 完成耗时 ms | VSync 时间戳间隔 P95 ms | TE Hz |
|---|---|---:|---|---:|---:|---:|
| ab90.log | 原版 | 90 | 基线 | 20009 | 16.6374 | 60.199 |
| owner90.log | 候选 | 90 | 首次 | 10038 | 16.6056 | 60.174 |
| owner60.log | 候选 | 60 | 同一进程 | 10030 | 16.6395 | 60.199 |
| owner90cold.log | 候选 | 90 | 强停重开 | 10027 | 16.6162 | 60.199 |
| owner90restored.log | 恢复原版 | 90 | 重开 | 20008 | 16.6758 | 60.199 |

owner-check.log 和 owner-cold.log 中两进程均未检出对应代理缺失告警。owner-restored.log 确认原映射 fe:00 / 3164，挂载无残留。约 10 秒时再次出现代理缺失，20 秒时执行超时回调。已卸载测试应用、清理临时文件，确认桌面进程、HDC、90 档及息屏。未改盘上系统，原系统仍存在延迟。尚未完成刷写、重启后验证、长期切换与视频回归。此修复未提高实际刷新率。

## 开发镜像选择

P0 对照模式会用旧版覆盖不同的库。仅在需要验证新版服务时，为 scripts/finish-p0.sh 的六个既有参数追加以下选项。已对上述两个实物文件单独验证选择逻辑。开发参数要求匹配组件路径及完整摘要，其他文件仍按原规则核对。摘要不符会失败，不能自动退回旧服务。默认 P0 行为不变。

```bash
--p0-comparison "$REFERENCE" --dev-rs-sha256 ec0a867637dbb2b9e924eaf7ad229e39fc09178469d6ff5e8a8b47b539764e1b
```

确认 provenance.json 中 system/lib64/librender_service.z.so 的 origin 为 adaptation、status 为 development，记录候选和基线摘要。重新编译不同摘要的库需要单独验证。当前 Mac 的 .build/inputs/phone162 和 phone162-kernel 指向缺失的原输出目录，尚未生成新版镜像。

## 已刷写并通过软件重启回归

2026-12-24，Pixel 7 panther，OpenHarmony 7.0.0.39，内核 6.1.162。P0-comparison-01 增量更新，仅使用已实测的服务端候选库。前述临时加载、恢复旧库和缺少完整构建输入均为历史阶段。当前真机已使用新库，未做全量源码重建。

从手机 super 只读取得前 405504 字节 LP 元数据和四个逻辑分区，核对 boot_a 中的映射、设备和 Mac 两端摘要。scripts/rs_incremental.py 固定本次输入摘要，在副本上用 debugfs 更新目标库，检查 e2fsck、系统目录导出内容、链接、权限、属主、组及安全属性。5215 项中只有目标库内容变化。构建时复用 phone162 的 LP 校验和 sparse 打包后读回检查。默认保留全部输入，输出目录需不存在。脚本只离线打包。

```bash
export PATH="/usr/local/opt/e2fsprogs/sbin:$PATH"
python3 scripts/rs_incremental.py out/p1-rs/stock out/p1-live/owner-rs.so out/p1-rs/next
python3 scripts/check_rs_install.py out/p1-rs/before out/p1-rs/after out/p1-rs/r1/candidate
```

Mac 私有工作区 out/p1-rs/r1 下，rollback/super.img 为刷前 OHOS 恢复包，candidate/super.img 为本次更新包。另有两套 SHA256SUMS、verified.json 和 flash.log。重打包时 ext4 时间可能变化，下面摘要只对应 r1。未提交镜像及个人设备记录。

| 文件 | SHA-256 |
|---|---|
| rollback/super.img | e014ccef046cd5331cbf126456d797bf7c7dee4dce0dbead0afbafc4e1e579dc |
| candidate/super.img | b177356d547abc44497ba4b146a4d40e1a08101350da0ac739e471156a4fcb6b |
| candidate/system.img | 24cbdcbea97dbeaa1d9939a2f73eb5375002c9be898c61f6eb6af8013966c467 |

锁定 USB 目标后核对 bootloader、panther、A 槽、已解锁和 super 容量 0x1fc800000。仅刷 super，重新选定 A 槽，重试计数从 1 恢复到 3。未擦除 userdata，未改写 boot_a、vbmeta_a。刷后四项分区回读通过，4994 个挂载文件中只有目标库变化，130 个内核模块集合相同。再次软件重启后，LP、system_dlkm_a 和 vendor_dlkm_a 回读相同。两次启动 ID 均不同，HDC、桌面、RenderService 可用，服务映射来自系统分区。未测试断电冷启动，也未验证系统是否会自动标记 A 槽成功。

| 阶段 | 档位 | 动画完成 ms | NativeVSync 时间戳间隔 P95 ms | TE Hz | out/p1-live 日志 |
|---|---:|---:|---:|---:|---|
| 刷后 | 90 | 10010 | 16.6481 | 60.199 | owner90installed.log |
| 刷后 | 60 | 10050 | 16.6081 | 60.199 | owner60installed.log |
| 再次软件重启 | 90 | 10030 | 16.6095 | 60.274 | owner90reboot2.log |

使用前述原版 DevProbe 和 cadence.sh。再次重启后首次 owner90reboot.log 仅有传输记录，未得到有效采样，保留该轮。复查服务就绪后复测通过。installed-check.log 和 owner-reboot-check.log 未见对应 PID 的代理缺失和动画超时。90 档实测 TE 仍在 60 Hz 附近，勿视为高刷通过。owner-dlkm.log 为分区补充回读。刷后同机 gpuinstalled.log 与 webinstalled-filtered.log 通过 tools/graphics/check.py，涵盖 GLES 逐像素回读、三类缓冲格式、Vulkan 计算和三轮 ArkWeb WebGL 1/2。第二次启动后卸载测试包，已清理设备侧备份及临时文件并恢复息屏。
