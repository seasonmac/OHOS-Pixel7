# Panther CS40L26 单振动器

仅用于 input01 后的 Panther 增量镜像。使用现有 HDI 2.0 服务的单设备分支，
在产品镜像中替换 libhdi_vibrator_impl.z.so。使用框架默认的 deviceId -1 和
vibratorId 1。独立 vibrator_host 使用已有账号和 input 附加组。应用沿用
MiscDeviceService 权限校验。驱动按名称查找 CS40L26，不依赖 event3 编号。
支持定时振动和停止，未实现预设效果和自定义波形。重复请求先停止并释放上次的效果。

## 构建

从已核验的 input01/vendor.img 提取 /etc/hdfconfig/hdf_default.hcb。
在服务器 OHOS 源码根目录执行，WORK 需指向 out/panther 下独立的新目录，
其中放入上述文件和本目录的 build.py、panther.cpp、host.hcs。

```sh
python3 "$WORK/build.py" "$PWD"
sha256sum "$WORK/extended.hcb" "$WORK/libhdi_vibrator_impl.z.so"
```

工具先反编译再编回原 HCB。将 hc-gen 输出的 64 位负优先级还原为 -8，
逐字节比对原件后追加第十个主机。使用已有 Ninja 规则和 VDI 工厂编译。
将两份输出复制到本机 out/p1-haptic，PATH 加入 e2fsprogs，再执行

```sh
python3 scripts/haptic_incremental.py out/p1-audio/input01 out/p1-rs/stock/lp.bin \
  out/p1-kernel/link02 out/p1-haptic out/p1-haptic/haptic01
```

打包脚本固定输入摘要。源码变更后，须先审查构建结果并更新摘要。
输出目录须不存在。脚本不会操作 USB 或写入设备。

## 预设触感候选

默认构建保留 haptic01。另建两个独立 WORK，均放入上文文件，候选还需同目录下的 presets.h 和 presets.patch。在服务器 OHOS 根目录分别执行以下命令。对照需要原始 vdi.cpp 内容完全一致，保留它的编译路径以复现调试信息。

```sh
python3 "$CONTROL/build.py" "$PWD" --control haptic.SoQ48re8/vdi.cpp
python3 "$WORK/build.py" "$PWD" --presets
```

候选仅支持 haptic.effect.soft、hard、sharp，强度使用 1 至 100 的百分比。未承诺支持其他预设、自定义波形或 HD 触感。新库不适用于固定原版摘要的 haptic_incremental.py。部署只需替换已注册的 VDI，保留现有 HCB 和服务配置。参见[验证记录](../../../docs/validation/haptic-input01.md#fence01-预设触感)。
