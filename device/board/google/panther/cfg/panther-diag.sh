#!/system/bin/sh
M="$1"
echo "PDIAG-$M begin" > /dev/kmsg
id > /dev/kmsg 2>&1
ls -ld /dev /dev/binderfs > /dev/kmsg 2>&1
ls -l /dev/binder /dev/hwbinder /dev/vndbinder > /dev/kmsg 2>&1
ls -l /dev/binderfs > /dev/kmsg 2>&1
ls -lZ /dev/binderfs > /dev/kmsg 2>&1
cat /sys/fs/selinux/enforce > /dev/kmsg 2>&1
dd if=/dev/binder of=/dev/null count=0 > /dev/kmsg 2>&1
echo "PDIAG-$M dd-ret=$?" > /dev/kmsg
echo "PDIAG-$M end" > /dev/kmsg
