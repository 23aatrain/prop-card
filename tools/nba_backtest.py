"""Walk-forward backtest of the NBA Team Grades model (ratings frozen the morning of each game, as the page uses them).

Usage: python3 -I tools/nba_backtest.py OUT.json TEAM_BOX_<season>.parquet ... (oldest first; each season's prior is the one before it)
Writes average miss on the margin and total, pick accuracy and the spread of results (used to turn a margin into a win chance).
Tuned on 2023-24 and 2024-25; 2025-26 and this season are blind tests.
"""
import sys, os, json
sys.path.insert(0, os.path.dirname(__file__))
import numpy as np, pandas as pd
import nba_model as M

OUT, *FILES = sys.argv[1:]
G = [M.load_games(f) for f in FILES]
tm = lambda g: sorted(set(g.home) | set(g.away))
out = {'seasons': []}
for k in range(1, len(G)):
    g, gp = G[k], G[k - 1]
    T, Tp = tm(g), tm(gp); ti = {t: i for i, t in enumerate(T)}
    prior = M.season_prior(M.solve(gp[gp.stype == 2], Tp, gp.dt.max() + pd.Timedelta(days=1), None, {**M.P, 'HALF': 1e9}), Tp, T)
    rs = g[g.stype == 2]; rows = []
    for d, day in rs.groupby('date'):
        r = M.solve(rs, T, pd.Timestamp(d).tz_localize('America/New_York'), prior)
        for x in day.itertuples():
            m, tot, _ = M.predict(r, ti, x.home, x.away)
            rows.append((x.gid, x.hp - x.ap, m, x.hp + x.ap, tot, x.dt.month))
    a = np.array(rows, dtype=float)
    e, et = a[:, 1] - a[:, 2], a[:, 3] - a[:, 4]
    late = a[:, 5] < 7
    lab = f"{int(g.season.iloc[0]) - 1}-{str(int(g.season.iloc[0]) % 100).zfill(2)}"
    out['seasons'].append(dict(season=lab, n=len(a), mae=round(float(np.abs(e).mean()), 2), sd=round(float(e.std()), 2),
                               tmae=round(float(np.abs(et).mean()), 2), tbias=round(float(et.mean()), 2),
                               pick=round(float(np.mean(np.sign(a[:, 1]) == np.sign(a[:, 2]))), 3),
                               blind=lab not in ('2023-24', '2024-25')))
    out.setdefault('_rows', {})[lab] = [[int(r[0]), round(r[2], 2), round(r[4], 2)] for r in rows]
    print(out['seasons'][-1])
rows = out.pop('_rows')
json.dump(out, open(OUT, 'w'), indent=1)
json.dump(rows, open(OUT.replace('.json', '_rows.json'), 'w'), separators=(',', ':'))
