"""One-off, read only: which CBB first-half totals do Novig and theScore Bet post? (Aidan, Dec 23 2026: "Yes just add NoVig. Look into ScoreBet as well")"""
import sys, os, json, collections
from datetime import datetime, timezone, timedelta
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
import cbb_halves as C
N = 'https://api.novig.us/nbx/v1'; now = datetime.now(timezone.utc); out = dict(at=now.isoformat(), events=[], an=[])
j = C.get(f'{N}/events/league-list?league=NCAAB'); L = j if isinstance(j, list) else j.get('events') or []
out['n'] = len(L)
for e in L:
    try:
        m, s = C.get(f"{N}/event-details/{e['eventId']}/markets"), C.get(f"{N}/event-details/{e['eventId']}/markets/state")
        F = [(k.get('type'), o.get('description')) for k in m.get('markets') or [] for o in k.get('outcomes') or []]; av = (s.get('outcomes') or {}).get('available') or []
        r = dict(start=e.get('scheduledStart'), a=(e.get('awayTeam') or {}).get('displayName'), h=(e.get('homeTeam') or {}).get('displayName'), same=len(F) == len(av), types=collections.Counter(t for t, _ in F))
        r['tot'] = [(t, d, a) for (t, d), a in zip(F, av) if 'TOTAL' in str(t) and a is not None]
        out['events'].append(r)
        if 'sample' not in out: out['sample'] = dict(state=str(s)[:3000], market=(m.get('markets') or [None])[0], event=e)
    except Exception as x: out['events'].append(dict(err=str(x)[:150], id=e.get('eventId')))
for k in (0, 1):
    d = (now.astimezone(C.ET).date() + timedelta(days=k)).isoformat().replace('-', '')
    for g in C.get(C.AN.format(b='69,75,49,2988,4620,68,79,71', d=d)).get('games') or []:
        mk = g.get('markets') or {}
        out['an'].append(dict(t=g.get('start_time'), g=[t.get('full_name') for t in g.get('teams') or []], u={b: C.pre(mk, b, 'firsthalf', 'under') for b in ('69', '75', '49', '2988', '4620', '68', '79', '71')}, f={b: C.pre(mk, b, 'event', 'under') for b in ('69', '75', '49', '2988', '4620', '68')}, sp=C.spread(mk)))
json.dump(out, open(sys.argv[1], 'w'))
