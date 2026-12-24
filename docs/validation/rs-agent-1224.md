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
