"""Check acknowledged OHAudio frames against complete HPAE callback traces."""
from pathlib import Path
import re
import sys

from tools.audio.stop import check, need


def account(text, block):
    boot, services, pid, _, drops = check(text, False, False)
    (kept, total), = re.findall(r'^# entries-in-buffer/entries-written: (\d+)/(\d+)', text, re.M)
    need(int(kept) > 0 and kept == total and text.count('TRACE_DONE\n') == 1, 'trace loss')
    session, = re.findall(r'Stop begin for sessionId (\d+) ', text)
    (calls, frames, written), = re.findall(r'^final callbacks=(\d+) frames=(\d+) written=(\d+)$', text, re.M)
    calls, frames, written = int(calls), int(frames), int(written)
    need(calls*block == frames and 0 < written <= frames, 'callback size')
    events = re.findall(r'tracing_mark_write: B\|(\d+)\|H:([^|\n]+)', text)
    prefix = 'HpaeRendererStreamImpl::'
    server, = [p for p,k in events if k == prefix+'Start['+session+']']
    need(server in services.split(), 'audio server')
    # The padding marker has no session id. Reject concurrent server streams.
    state = 'init'
    startup = reads = padding = padded_read = end = 0
    pending = False
    for p,k in events:
        if p != server:
            continue
        if k.startswith(prefix+'underrun mute frames '):
            need(state == 'Drain' and pending and not padding and not end, 'unexpected padding')
            padded_read = reads
            padding = int(k.split()[-1])
            need(0 < padding < 960, 'padding range')
            continue
        need('['+session+']' in k, 'ambiguous session')
        if k.startswith(prefix):
            action = k[len(prefix):].split('[')[0]
            need((state,action) in [('init','Start'),('Start','Drain'),('Drain','Stop')], 'lifecycle')
            state = action
        elif 'OnWriteData cacheCount:' in k:
            need(state in ('Start','Drain','Stop'), 'read outside stream')
            if pending:
                need((not padding or padded_read == reads) and not end, 'data after final block')
            reads += 1
            pending = True
        elif k.endswith('near underrun'):
            need(pending, 'unmatched empty read')
            pending = False
            reads -= 1
            if state == 'Start':
                need(not reads, 'empty read during playback')
                startup += 1
            else:
                end += 1
    need(state == 'Stop' and end == drops and end > 0 and not pending, 'stop accounting')
    need(text.count('HpaeSinkInputNode::DoProcess underflow') == startup+end, 'empty read count')
    need((not padding or padded_read == reads) and reads*960-padding == written, 'frame mismatch')
    return boot, services, pid, written, reads, padding, frames-written, startup, end


if __name__ == '__main__':
    rows = []
    for i,block in enumerate((960,1024,4458,4458,1024,960),1):
        row = account((Path(sys.argv[1])/f'{i}-{block}.log').read_text(),block)
        print(i,block,*row)
        rows.append(row)
    need(len({r[:2] for r in rows}) == 1 and len({r[2] for r in rows}) == 6, 'series identity')
