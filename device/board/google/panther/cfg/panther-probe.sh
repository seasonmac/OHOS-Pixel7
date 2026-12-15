#!/system/bin/sh
sleep 3
echo "BPROBE begin" > /dev/kmsg
id > /dev/kmsg 2>&1
ls -l /dev/binder /dev/binderfs/binder > /dev/kmsg 2>&1
dd if=/dev/binder of=/dev/null count=0 > /dev/kmsg 2>&1
echo "BPROBE dd1-ret=$?" > /dev/kmsg
dd if=/dev/binderfs/binder of=/dev/null count=0 > /dev/kmsg 2>&1
echo "BPROBE dd2-ret=$?" > /dev/kmsg
echo "BPROBE end" > /dev/kmsg
