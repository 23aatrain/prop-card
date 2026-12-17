"""One-off: past NBA full-game, first-half and second-half totals from Action Network's feed, for the half-totals backtest
(Aidan, Dec 16 2026: "test second halves", "test if the market has overadjusted").  python3 tools/nba_halves_hist.py OUT.csv SAMPLE.json"""
import sys, csv, json, time, os
from datetime import date, timedelta
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import nba_halves as N

SPANS = [(date(2023, 10, 24), date(2024, 4, 14)), (date(2024, 10, 22), date(2025, 4, 13)), (date(2025, 10, 21), date(2026, 4, 12)), (date(2026, 10, 20), date(2026, 12, 15))]
rows, bad, sample = [], 0, None
for a, b in SPANS:
    d = a
    while d <= b:
        try: gs = N.get(N.AN.format(b=','.join(N.BOOKS), d=d.strftime('%Y%m%d'))).get('games') or []
        except Exception as e:
            gs = []; bad += 1; print(d, type(e).__name__, e)
            if bad > 15: sys.exit('too many failed days')
        for g in gs:
            T = {t['id']: N.ALIAS.get(str(t.get('abbr')).upper(), str(t.get('abbr')).upper()) for t in g.get('teams') or []}
            mk = g.get('markets') or {}; r = dict(date=d.isoformat(), start=g.get('start_time'), status=g.get('status'), a=T.get(g.get('away_team_id')), h=T.get(g.get('home_team_id')))
            for k, p in (('fg', 'event'), ('h1', 'firsthalf'), ('h2', 'secondhalf')):
                for s, lv in (('', False), ('_live', True)):
                    L = N.total_at(mk, p, lv) or {}
                    r |= {k + s: L.get('l'), k + s + '_o': L.get('o'), k + s + '_u': L.get('u'), k + s + '_n': L.get('n')}
            rows.append(r)
            if sample is None and mk: sample = g
        d += timedelta(days=1); time.sleep(.4)
with open(sys.argv[1], 'w', newline='') as f:
    w = csv.DictWriter(f, fieldnames=list(rows[0])); w.writeheader(); w.writerows(rows)
json.dump(sample, open(sys.argv[2], 'w'))
print(len(rows), 'games;', {k: sum(r[k] is not None for r in rows) for k in ('fg', 'h1', 'h2', 'fg_live', 'h1_live', 'h2_live')}, 'failed days', bad)
