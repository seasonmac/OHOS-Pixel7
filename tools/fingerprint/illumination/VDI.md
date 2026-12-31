# Pixel 7 指纹图层到 Composer 的诊断

## 核验基线

复核使用构建机的 `/home/season/github/OHOS-Pixel7-repro/.build/p0-1223/clean/.build/openharmony`。该树的 `out/panther/p0-core02/composer_vdi/one.ninja` 使用 `p0-core02/composer/display_composer_vdi_impl.cpp`。不要套用 arm64_virt 的产品目录。移植仓库的 `ports/phone/build_components.py` 第 29、79–96 行把 QEMU 显示实现复制到独立工作目录后编译，`ports/phone/stage.py` 第 15 行负责入镜像。

| 对象 | SHA-256 |
| --- | --- |
| `display_composer_vdi_impl.cpp` 原始文件及工作副本 | `a2ab9068f50316726d57ecd8d14aae4be0bf59624d6f35b0810d54d0cf736478` |
| 同名 .h 原始文件及工作副本 | `7ca0e79cce106118984ebfe954f5c61b91091b3e7508d912502bd0df2ba2aa93` |
| 构建机 `out/panther/p0-core02/composer_vdi/libdisplay_composer_vdi_impl.z.so` | `45ca12dc0991388457160455a1f12e5ea857feaa850f95f67c489d0473fc87b0` |
| 本地 `out/trio2/gnss01/vendor.img` 内同名库 | `98cd2e97691e32e7e9fc619c68053e0e3d224fa60f35cd1184466dc8f9e01bd5` |
| 两者 .text，文件偏移 0x3fdc、长度 0x4bdc | `641fb828ac0c3993e106b27fa68ab6c29e110a23486c734828016028806aee52` |

两份 ELF 整库摘要不同。相同的 .text 支持下述指令级定位，不能据此认定整库或整个镜像已复现。

## 已核实的传递路径

1. `base/useriam/fingerprint_auth/services_ex/src/sensor_illumination_task.cpp` 第 184 行对光斑表面设置 SetFingerprint(true)。第 136、194–202 行按当前显示宽高将整数千分比截断为像素。
2. 以下路径相对 `foundation/graphic/graphic_2d/rosen/modules`。客户端 `render_service_client/core/ui/rs_surface_node.cpp:430` 发布 HasFingerprintCmdModifier。`render_service/core/pipeline/main_thread/rs_uni_render_visitor.cpp:415,839` 从表面节点收集标志、选择 RGBA_1010102，更新屏幕节点。屏幕层和普通表面参数的读取路径不同。
3. `render_service/core/pipeline/render_thread/rs_uni_render_processor.cpp:586–590,622–626` 在两种路径中分别读取屏幕节点或屏幕绘制参数，生成 HBM_SYNC 或 NORMAL。`render_service/composer/composer_service/layer_backend/hdi_layer.cpp:579–581,640–644` 只转发非 NORMAL 的值。这是仓库 `patches/0043-panther-frame-paths.patch` 里的优化。
4. 显示 HDI 的命令 80 带设备、图层和掩码，HBM_SYNC 为 1。`drivers/interface/display/composer/v1_0/display_command/display_cmd_responser.h:990–1012` 调用实现并在 errMaps_ 记录非成功结果。`drivers/peripheral/display/composer/hdi_service/src/display_composer_service.cpp:222` 查找 SetLayerMaskInfo。
5. `device/qemu/common/virt_full/hardware/display/src/display_device/display_composer_vdi_impl.cpp:565–567` 转入单例，第 343–347 行直接返回 HDF_ERR_NOT_SUPPORT。镜像中 0x7cf4 返回 -2。`ports/phone/composer/drm_connector.cpp.patch` 的 brightness 是普通背光。没有证据表明此路径能开关 local_hbm_mode。

## 可选离线诊断补丁

[vdi-mask-trace.patch](vdi-mask-trace.patch) 仅应用到单独构建的 composer 副本，不加入默认补丁序列。保留原返回值，不访问背光、凭据、指纹设备或触摸数据。对同一实例的前 16 个掩码请求，记录 FP_MASK 和同设备的下一次 Commit、对应层销毁或电源操作 FP_MASK_NEXT 及返回码。新请求覆盖未配对的旧请求。序号缺口、同一提交前出现多次请求或无下一次操作时，不推断上屏结果。

在具有独立构建输出的工作副本中设置 PORT 为移植仓库绝对路径、TREE 为 OHOS 源码根目录。以下是后续构建方法，本次只在本地副本验证了补丁正反向应用。

```bash
set -euo pipefail
cd "$TREE/out/panther"
work=p0-masktrace01
test ! -e "$work"
python3 "$PORT/ports/phone/build_components.py" "$PWD" --work "$work" --prepare-only --groups composer composer_vdi
(
  cd "$work/composer"
  echo 'a2ab9068f50316726d57ecd8d14aae4be0bf59624d6f35b0810d54d0cf736478  display_composer_vdi_impl.cpp' | sha256sum -c -
  echo '7ca0e79cce106118984ebfe954f5c61b91091b3e7508d912502bd0df2ba2aa93  display_composer_vdi_impl.h' | sha256sum -c -
  patch --fuzz=0 -p1 < "$PORT/tools/fingerprint/illumination/vdi-mask-trace.patch"
)
export PATH="$TREE/prebuilts/python/linux-x86/current/bin:$PATH"
ninja="$TREE/prebuilts/build-tools/linux-x86/bin/ninja"
"$ninja" -j4 -f "$work/composer/all.ninja" "$work/composer/libdisplay_composer_vendor.z.so"
"$ninja" -j4 -f "$work/composer_vdi/all.ninja" "$work/composer_vdi/libdisplay_composer_vdi_impl.z.so"
```

Commit 成功只能说明提交返回成功。实际接入时不得仅凭普通图层标记点亮局部高亮。必须单独核对可信会话与显示状态，按实际帧数验收。由于 NORMAL 可能不下发，应在每次提交消费本帧请求，下一次无请求、提交失败、层销毁、息屏、超时或会话断开时撤销，保留内核超时。
