# Pixel 7 直接内存回收与调度链表冲突

2026-12-16，6.1.162-android14-11-panther-ohos61。现场读取 super 时发生 kernel panic。该操作是现场负载，现有证据不表明 super 格式或闪存损坏。

## 现场证据

- 开机 4173.460816 秒，内核报告 list_del corruption。CPU 1 的 migration/1 在负载均衡路径中调用 rvh_dequeue_task_pixel_mod+0xcc，删除 kcompactd0 的链表节点时，发现前一个节点的 next 被改写。
- kcompactd0 的 task_struct 地址为 ffffff80032092c0，节点地址为 ffffff8003209ea8。前一节点地址为 ffffff800895d6e8，恰好等于 PID 4020 sha256sum 的任务地址 ffffff800895cb00 加 0xbe8。两个偏移相同。
- 错误指针 0x1000ec6a3 减 INITIAL_JIFFIES（无符号 32 位的 -300 × 250），再除以 CONFIG_HZ=250，得到 4173.420 秒，比报错早约 41 毫秒。该值吻合现场 jiffies。
- 6.1.162 BTF 显示 task_struct.android_vendor_data1 在 0xbd8。实际 vh_sched.ko 的 .text+0x924 计算节点偏移 0xbe8。Google GS 源码 057ab18a9cc0e318538b419eafc565a7fbe1d320 的 drivers/soc/google/vh/include/sched.h 定义时间戳在私有结构 +8、节点在 +16。重新使用该头文件和本次内核编译 mm/vmscan.c，静态断言及反汇编均验证时间戳应为 0xbe0。
- 真机 pixel_stat_mm.ko 在 vh_direct_reclaim_begin 通过 jiffies 重定位取值，在 .text+0x1654 写入 current+0xbe8，end 在 .text+0x167c 读同一地址。该位置是链表 next。模块导入符号 CRC 无法检查这种私有结构偏移。AccessToken 字段在 3648、3656，不与此位置重叠。

## 修复及验证边界

保留实际 vh_sched 和原有内存统计功能。试编译版缺少运行版的 android_rvh_try_alloc_pages_gfp 回调和 dump_pixel_meminfo 导出，未用它替换设备模块。完整构建由 scripts/pixel_reclaim.py 对哈希锁定的未签名原始统计模块做两处 AArch64 字段偏移适配，并刷新 GNU build ID。旧输入保留不变。变更模块或调度器时须重新验证布局。禁止直接沿用偏移。此处理不通用于其他设备或版本。

执行 python3 tests/test_pixel_reclaim.py -v。具备私有基线时，按真实指令偏移回放旧版覆盖、新版保持链表的结果。完整打包重建 init_boot 的压缩 ramdisk 及 AVB 摘要，回读后检查布局和模块 CRC，再同步 vbmeta。离线回放没有在设备上运行，仍需真机验证内存压力下的回收、调度和统计功能。
