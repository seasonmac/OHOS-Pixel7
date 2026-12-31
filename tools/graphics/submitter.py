"""Find where CompThread_0 was when a panel pulse preceded its submission."""


def timeline(chunk, tid):
    """Track only ioctls that actually sent a transaction to composer_host."""
    active = None
    submitted = {}
    intervals = []
    keys, arrivals, responses = {}, {}, []
    ready = None
    switches = []
    for line in chunk.splitlines():
        fields = line.split()
        if not fields or fields[0] not in ('I', 'T'):
            continue
        kind, thread, clock, event, *args = fields
        stamp = int(clock.replace('.', ''))
        if kind == 'I' and event == 'recv':
            arrivals[args[0]] = thread, stamp
        elif kind == 'I' and event == 'reply':
            responses.append((thread, stamp))
        if kind == 'I' and event == 'send' and args[-1] == tid:
            if active and active['op'] == '29 c0306201':
                keys[stamp] = args[0]
                active['sends'].append(stamp)
            continue
        if thread != tid:
            continue
        if kind == 'I':
            if event == 'wake':
                ready = stamp
            elif event == 'run' and ready is not None:
                switches.append((ready, stamp))
                ready = None
        elif event == 'in':
            active = dict(begin=stamp, op=' '.join(args), sends=[])
        elif event == 'out' and active:
            if active['op'].split()[0] != args[0] or stamp < active['begin']:
                raise ValueError('sender syscall order')
            active['end'] = stamp
            intervals.append(active)
            for sent in active['sends']:
                if sent in submitted or not active['begin'] <= sent <= stamp:
                    raise ValueError('ambiguous send')
                submitted[sent] = active
            active = None
    if 'REPLIES_V1' in chunk:
        for sent, op in submitted.items():
            if keys[sent] not in arrivals or len(op['sends']) != 1:
                continue
            receiver, at = arrivals[keys[sent]]
            replies = [t for thread,t in responses if thread == receiver and sent <= at <= t <= op['end']]
            if len(replies) == 1:
                op.update(received=at, replied=replies[0])
    return submitted, intervals, switches


def inspect_gap(data, previous, current, te):
    submitted, intervals, switches = data
    if previous not in submitted or current not in submitted or previous >= current:
        raise ValueError('missing consecutive sender calls')
    last = submitted[previous]
    middle = sorted(t for t in submitted if previous < t < current)
    result = dict(previous_exit=last['end']-te, intermediate=len(middle))
    if len(middle) == 1:
        result.update(intermediate_send=middle[0]-te,
                      intermediate_exit=submitted[middle[0]]['end']-te)
        if 'replied' in submitted[middle[0]]:
            result.update(intermediate_received=submitted[middle[0]]['received']-te,
                          intermediate_replied=submitted[middle[0]]['replied']-te)
    if 'replied' in last:
        result['previous_replied'] = last['replied']-te
    if current <= te:
        result['phase'] = 'already_sent'
    elif te < previous:
        result['phase'] = 'before_previous'
    else:
        phase = next((c for c in intervals if c['begin'] <= te < c['end']), None)
        if phase is last:
            result['phase'] = 'previous_submission'
        elif phase and phase['sends'] and phase['sends'][0] < current:
            result['phase'] = 'intermediate_request'
        else:
            result['phase'] = phase['op'] if phase else 'outside_tracked_calls'
        for wake, run in switches:
            if previous <= wake <= te < run <= current:
                result.update(ready=wake-te, scheduled=run-te)
                break
    return result
