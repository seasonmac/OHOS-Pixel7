# linear01 的 Vulkan HDR 验证

2026-12-25，Pixel 7 panther，OpenHarmony 7.0.0.39，内核 6.1.162，启动 0203e741，Mali-G710。**HDR 未通过**。本轮未更改系统库。沿用 [linear01](vulkan-present.md#linear01-真机交换链与灰阶) 的 10 位 A2B10G10R10 交换链，四图像，1080×2292。普通 HAP 的 SHA-256 为 05fedb3a14826fbccaf8f0ab3e549b8e79332235120f33e1925cafae52e544fb。

## 结果

SDR、BT.2020 PQ 和 BT.2020 HLG 各做一次正常启动和一次息屏唤醒后显式拉回。后者在第 121 帧后中断，核对 AWAKE → SLEEP → AWAKE、同一进程释放和重建 Surface。六组均完成 480 帧，截图能分辨五档灰阶。以下为每组 VSync 两段共 238 个提交返回间隔，不能代表物理呈现帧时间。

| 模式 | Vulkan 色彩空间 | 窗口读回 | 正常启动 P95 ms / 超过 25 ms | 唤醒后 P95 ms / 超过 25 ms | 唤醒后 show 至首次提交返回 ms |
|---|---:|---:|---:|---:|---:|
| SDR | 0 | 25 | 31.093 / 25 | 33.863 / 47 | 82 |
| PQ | 1000104008 | 31 | 33.019 / 29 | 35.634 / 49 | 72 |
| HLG | 1000104010 | 30 | 32.841 / 33 | 35.039 / 46 | 67 |

- display.hdrFormats 和 colorSpaces 均为空。Vulkan 提供 swapchain_colorspace 和 hdr_metadata 扩展。PQ、HLG 均调用 vkSetHdrMetadataEXT，该接口无返回值。窗口创建后和第 480 帧后的色彩空间读回均匹配别名。
- OH_NativeWindow_GetLastFlushedBufferV2 回读末帧，原生格式 34。六组的颜色空间、HDR 类型和静态元数据查询全返回 50002000，底层日志为 40602000（GSERROR_NO_ENTRY）。没有证据证明元数据到达合成端。
- 三种模式写入相同的归一化码值 0.08、0.18、0.30、0.44、0.58，并用变化的小方块驱动刷新。聚焦时每个灰块中央取 16×16 个像素，系统 JPEG 截图的 RGB 中位数均为 20、46、77、112、148。DRM 状态仅见 RX24，活动 bpc 为 8。截图本身无法测量面板亮度或证明色调映射正确。

## 定位与修复边界

1. 设备与构建树 p0-core02/buffer_vdi 的 libdisplay_buffer_vdi_impl.z.so 哈希同为 bccd832e0ef261ca9e7f835ef8eba8a18caa1d0a37137ae4199ccef119da6393。应用映射此库，METADATA_SRV 的 RegisterBuffer 第 123 行报错。ports/phone/build_components.py 使用 device/qemu/common/virt_full/hardware/display/src/display_gralloc/display_buffer_vdi_impl.cpp，RegisterBuffer、SetMetadata、GetMetadata、ListMetadataKeys、EraseMetadataKey 直接返回 DISPLAY_NOT_SUPPORT。下一步需要支持跨进程共享缓冲区的元数据注册、读写和释放，验证生产者写入和消费者读回，再核对合成、色调映射与面板能力。单进程缓存无法满足要求。
2. 设备与构建树 libvulkan_swapchain.so 同为 793b8046e43936238493458287fc533cf2e76a748380310bd91f2c38d0115ffc。native_window.cpp 反向查表可返回 DISPLAY 别名，HDI 2.4 的 CM_BT2020_HLG_FULL 和 CM_DISPLAY_BT2020_HLG 值相同。实测 HLG 返回 30，原 SetMetaData 仅判断 4，会走 HDR10 分支。这条源码路径可确定，但元数据读取已失败，无法声称真机缓冲区已写入 HDR10。
3. [0078 补丁](../../patches/0078-vulkan-hlg-alias.patch) 已注册进 patches/series。针对 SHA-256 为 36d4900a63d26a95acad6a28a19c2fc5eff8c61a9c6c86528e953b03a4bff1ae 的 swapchain_layer.cpp 无模糊应用，使用产品 Ninja 头文件及库、SDK 23 交叉编译原版与候选，18 个动态导出一致。主机测试执行补丁分支，4 和 30 均选择 HLG，5 和 31 均选择 HDR10。本机交叉编译对照与服务器正式产物哈希不同，未将库部署到手机。该补丁不实现 VDI 或面板 HDR。

## 复测

沿用 [Vulkan HAP 构建和签名](vulkan-present.md) 的两份着色器。开始时确认设备无同名应用，使用新目录，结束后卸载本次安装包并恢复息屏。

```bash
export WITH_VULKAN=1 HDR_PROBE=1 SHADER_DIR="$PWD/out/p2-present"
d=out/p2-hdr-repeat
mkdir "$d"
bash tools/devprobe/build.sh >"$d/build.log" 2>&1
bash tools/devprobe/sdk-sign.sh "$(tail -1 "$d/build.log")" >"$d/sign.log" 2>&1
hdc -t "$serial" install "$(tail -1 "$d/sign.log")"
for mode in steady wake; do
    for s in sdr pq hlg; do
        bash tools/graphics/present/capture.sh "$serial" "$d/$mode-$s" "$mode" 64 4 "$s"
    done
done
hdc -t "$serial" shell 'aa force-stop org.panther.devprobe; power-shell suspend'
hdc -t "$serial" uninstall org.panther.devprobe
python3 tools/graphics/present/hdr_check.py "$d"
```

本机 out/p2-hdr/buffer 下各组 render.log、drm.log、frame.jpeg，另有 hlg-errors.log、live.log、end.log。out/p2-hdr/summary.log 为检查结果，当前预期非零退出。第一版测试程序三次在 vkEnumerateDeviceExtensionProperties 附近崩溃，见 out/p2-hdr/crash.log。移除约 65 KiB 固定栈数组，按扩展数在堆上分配后，窗口预试和六组正式测试均未再出现该崩溃。收尾时测试包已卸载，RenderService 981 保持，HDC 和 Wi-Fi 在线，手机息屏。
