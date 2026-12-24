# Aggregate ALSA WRITEI_FRAMES only. Never print buffers or trace arguments.
/^phase / {
    if ($2 != (phase=="" ? "idle" : "active") || phase=="active") bad=1
    phase=$2; fd=$3; next
}
/^callbacks=/ {print; samples++; next}
/entries-in-buffer/ {
    print phase, $0
    split($3, counts, "/")
    if ($3 !~ /^[0-9]+\/[0-9]+$/ || counts[1]!=counts[2] || headers[phase]++) bad=1
}
/sys_enter: NR 29 / {
    tid=$1; sub(/^.*-/,"",tid)
    if (tid in pending) bad=1
    sub(/^.*NR 29 \(/,"")
    gsub(/[ ,]+/," ")
    if ($1==fd && $2=="40184150") {pending[tid]=phase; count[phase]++}
}
/sys_exit: NR 29 / {
    tid=$1; sub(/^.*-/,"",tid)
    if (tid in pending) {
        if (pending[tid]!=phase) bad=1
        rc[phase " rc=" $NF]++
        if ($NF=="-11") {
            n=++retry[phase,tid]
            if (n>peak) peak=n
        }
        else if ($NF=="0") {
            for (i=1; i<=NF; i++) if ($i=="sys_exit:") {
                stamp=$(i-1)+0
                if (last && stamp-last>gap) gap=stamp-last
                if (!last) first=stamp
                last=stamp
            }
            recovered[phase]+=retry[phase,tid]
            delete retry[phase,tid]
        } else bad=1
        delete pending[tid]
    }
}
/^COMPLETE$/ {complete=1}
END {
    for (code in rc) print code, rc[code]
    for (key in pending) bad=1
    for (key in retry) tail+=retry[key]
    print "trailing EAGAIN", tail+0, "peak consecutive", peak+0
    print "successful ioctl span (s)", last-first, "max gap (ms)", gap*1000
    print "idle requests", count["idle"]+0, "active requests", count["active"]+0
    print "active EAGAIN followed by same-thread success", recovered["active"]+0
    if (!complete || samples!=6 || !headers["idle"] || !headers["active"] ||
        bad || tail>1 || peak>1 || last-first<5 || gap>0.1 || !rc["active rc=0"] || count["idle"]) exit 1
}
