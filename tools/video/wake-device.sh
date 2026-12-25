# Run inside the temporary directory created by wake.sh on panther.
set -eu
sample() {
    phase=$1
    read up rest </proc/uptime
    echo "sample $round $phase $up"
    state=$(hidumper -s PowerManagerService -a '-s' | sed -n 's/^Current State: \([A-Z]*\) .*/\1/p')
    app=$(pidof org.panther.devprobe)
    codec=$(pidof av_codec_service)
    wifi=$(pidof wifi_manager_service)
    read carrier </sys/class/net/wlan0/carrier_changes
    win=$(hidumper -s WindowManagerService -a '-a' | grep -E '^Focus window:|^devprobe0 |^ScreenLockWindow ')
    id=$(echo "$win" | sed -nE "s/^devprobe0 +0 +$app +([0-9]+) .*/\1/p")
    lock=$(echo "$win" | sed -nE 's/^ScreenLockWindow +0 +[0-9]+ +([0-9]+) .*/\1/p')
    focus=$(echo "$win" | sed -n 's/^Focus window: //p')
    echo "state=$state app=$app codec=$codec wifi=$wifi carrier=$carrier id=$id lock=${lock:-none} focus=$focus"
    grep 'MFC-0$' /proc/interrupts
    grep -E 'num_inst:|DEC Normal' /sys/kernel/debug/mfc/mfc_info
    hilog -x -P "$app" -T DevVideo | grep -E 'DevVideo: (position=|paused|started|playback failed)' |tail -1
    case "$phase" in
        sleep|asleep) test "$state" = SLEEP ;;
        awake)
            test "$state" = AWAKE
            test -n "$lock" && test "$focus" = "$lock" || exit 1
            gw=$(./resolve --wlan-gateway)
            case "$gw" in ''|*[!0-9.]*) exit 1;; esac
            ping -I wlan0 -W 1 -c 1 "$gw" 2>&1 | grep -q 'bytes from' && echo gateway-ok || echo gateway-failed
            ;;
        *)
            test "$state" = AWAKE
            test -n "$id" && test "$focus" = "$id" || exit 1
            ls -l /proc/$codec/fd |grep -q ' -> /dev/video6$' && echo codec-fd
            if [ "$phase" = resumed ] || [ "$phase" = playing ]; then
                snapshot_display -f "$PWD/$round-$phase.jpeg" | grep -q 'success: snapshot display'
                hidumper -s WindowManagerService -a '-a' | grep -qx "Focus window: $id"
                echo image-ok
            fi
            ;;
    esac
}
case "$step" in
    suspend)
        sample before
        power-shell suspend
        sleep 3
        sample sleep
        ;;
    resume)
        sample asleep
        date "+wake $round %H:%M:%S.%3N delay=$delay action=$action"
        power-shell wakeup
        sleep "$delay"
        sample awake
        date "+launch $round %H:%M:%S.%3N"
        case "$action" in
            start) aa start -b org.panther.devprobe -a EntryAbility --ps probe video ;;
            swipe) uitest uiInput swipe 540 1900 540 550 1500 ;;
            *) exit 1 ;;
        esac
        sleep 2
        sample resumed
        sleep 4
        sample playing
        date "+observed $round %H:%M:%S.%3N"
        ;;
esac
echo "done $round $step"
