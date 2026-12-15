"""Log, grade and CLV for the CBB total bets (Aidan, Dec 1 2026: log, grade and track CLV on totals).
Every Discord total alert (state.json "total_alerts" on the cbb-alerts-data branch) is kept in cbb-data/totals_log.json, counted as bet
at the alert's line and price. Graded from Action Network's final score; CLV = points between the bet's number and Action Network's
closing consensus total (book 15), positive when the close moved the bet's way. Units only, no dollar amounts.
usage: python3 tools/totals/log.py <state.json> <data dir with an_games.json.gz> <cbb-data/totals_log.json>"""
import json, gzip, sys, os
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
from cbb_bet_alerts import norm, risk
sp, dd, lp = sys.argv[1:4]
try: st = json.load(open(sp))
except Exception: st = {}
try: log = json.load(open(lp))
except Exception: log = {}
bets = {b['key']: b for b in log.get('bets') or []}
removed = set(log.get('removed') or [])   # bets taken out by hand (e.g. alerts at a stale Fanatics number, Dec 1 2026); never re-added
for a in (st.get('total_alerts') or []) + [x for x in st.get('alerts') or [] if x.get('market') == 'total']:
    k = f"{a['date']}|{a['away']}|{a['home']}"
    if k in removed: continue
    b = bets.get(k)
    if b is None:
        bets[k] = dict(key=k, date=a['date'], start=a.get('start'), away=a['away'], home=a['home'], neutral=a.get('neutral'), side=a['side'], line=a['side_line'], odds=a.get('best_odds') or -110,
                       book=a.get('best_book'), open_total=a.get('open_total'), model_total=a.get('model_total'), edge=a.get('edge'), units=a.get('units', 1), analysts=a.get('with_') or [],
                       against=a.get('against') or [], at=a.get('at'), an_id=a.get('an_id'), model=a.get('model') or 'v1', final=None, result='', close=None, clv_pts=None, units_won=None)
    elif a.get('units', 1) > b['units'] and not b['result']:
        b['units'] = a['units']; b['analysts'] = a.get('with_') or b['analysts']       # upgrade: keeps the first alert's line and price
A = json.load(gzip.open(os.path.join(dd, 'an_games.json.gz'), 'rt'))
byid = {g['id']: g for g in A}
for b in bets.values():
    if b['result']: continue
    g = byid.get(b.get('an_id'))
    if g is None:
        c = [g for g in A if g['day'] == b['date'] and {norm(g.get('home')), norm(g.get('away'))} == {norm(b['home']), norm(b['away'])}]
        g = c[0] if len(c) == 1 else None
    if not g or g.get('status') != 'complete' or g.get('hp') is None or g.get('ap') is None: continue
    cl = (g.get('close') or {}).get('over'); close = cl[0] if cl else (g.get('latest') or [None])[0]
    sgn = 1 if b['side'] == 'Over' else -1; tot = g['hp'] + g['ap']
    b['final'] = tot; d = (tot - b['line']) * sgn
    b['result'] = 'Win' if d > 0 else 'Loss' if d < 0 else 'Push'
    b['units_won'] = round(b['units'] if d > 0 else -risk(b['units'], b['odds']) if d < 0 else 0, 2)
    if close is not None: b['close'] = close; b['clv_pts'] = round((close - b['line']) * sgn, 1)
B = sorted(bets.values(), key=lambda b: (b['date'], b.get('start') or '', b['key']))


def record(S):
    G = [b for b in S if b['result']]; C = [b for b in G if b['clv_pts'] is not None]
    return dict(w=sum(b['result'] == 'Win' for b in G), l=sum(b['result'] == 'Loss' for b in G), p=sum(b['result'] == 'Push' for b in G), units=round(sum(b['units_won'] or 0 for b in G), 2),
                clv_n=len(C), clv_avg=round(sum(b['clv_pts'] for b in C) / len(C), 2) if C else None, clv_beat=sum(b['clv_pts'] > 0 for b in C), open=len(S) - len(G))


# "record" = the older totals model's alerts (Dec 1-4 2026); "record_v2" = totals model v2's alerts (Dec 15 2026 on)
rec = record([b for b in B if b.get('model') != 'v2']); rec2 = record([b for b in B if b.get('model') == 'v2'])
new = {'record': rec, 'record_v2': rec2, 'bets': B, 'removed': sorted(removed)}
if new != {k: log.get(k) for k in ('record', 'record_v2', 'bets', 'removed')}:
    from datetime import datetime, timezone
    new['updated'] = datetime.now(timezone.utc).isoformat(); json.dump(new, open(lp, 'w'), indent=0)
print('totals log', len(B), 'bets', rec, 'v2', rec2)
