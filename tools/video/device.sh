for n in 1 2 3 4 5 6; do
    sample "$n"
    sleep 3.8
done
uitest uiInput keyEvent Home
sleep 3
hilog -x -P "$p" -T DevVideo|tail -3
aa start -b org.panther.devprobe -a EntryAbility --ps probe video
sleep 4
sample 7
hilog -x -P "$p" -T DevVideo|tail -45
echo DONE
