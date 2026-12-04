"""Walk-forward backtest of the CFB Team Grades model against closing lines (Dec 4 2026).

Usage: python3 -I tools/cfb_backtest.py WORKDIR cfb-data/backtest.json

WORKDIR is a weekly run's work folder (cfb_weekly.py, the sched_*.csv / roster_*.csv files and x/ parquet data it
downloaded). The script takes the feature builder embedded in cfb_weekly.py, keeps postseason games (bowls, CFP)
as their own week after the regular season, and for each season 2023-2026 fits the model's game ridge (same
features, same penalty, regular season weeks 5-14 only) on EARLIER seasons alone, then predicts that season.
It grades every side against the closing line (cfbfastR betting data). This is the stats part of the live line
(the live line also blends in Massey's FLU and the ranking composites, which have no history here), so it tests
WHERE the model's gaps hold up, not the exact live numbers.
"""
import sys, os, json, subprocess, shutil
import numpy as np, pandas as pd

W, OUT = os.path.abspath(sys.argv[1]), sys.argv[2]
src = open(f'{W}/cfb_weekly.py').read()
ns = {}
exec(src[:src.index('EDGE=json')], ns)
FEAT = ns['FEAT']
old = "d=d[d.season_type=='regular'].copy();d['m']=d.home_points-d.away_points"
assert old in FEAT, 'feature builder changed; update cfb_backtest.py'
FEAT = FEAT.replace(old, "d=d.copy();mw=d[d.season_type=='regular'].week.max();d['post']=(d.season_type!='regular').astype(int);"
                         "d.loc[d.post==1,'week']=mw+1;d['m']=d.home_points-d.away_points")
FEAT = FEAT.replace("'conf':int(bool(gm.conference_game)),", "'conf':int(bool(gm.conference_game)),'post':gm.post,'notes':str(gm.notes),")
FEAT = FEAT.replace("F.to_pickle(f'{D}/F.pkl')", "F.to_pickle(f'{D}/F_bt.pkl')").replace("to_pickle(f'{D}/team26.pkl')", "to_pickle(f'{D}/team26_bt.pkl')")
open(f'{W}/feat_bt.py', 'w').write(FEAT)
subprocess.run([sys.executable, 'feat_bt.py', W], cwd=W, check=True, stdout=subprocess.DEVNULL)
F = pd.read_pickle(f'{W}/F_bt.pkl')
SEL = json.loads(src[src.index("SEL=json.loads('''") + 18:src.index("''')", src.index("SEL=json.loads('''"))])
C1 = SEL + ['fpi']
F['hf'] = 1 - F.neu
F['ccg'] = ((F.post == 0) & F.notes.str.contains('Championship', na=False)).astype(int)
out = []
for y in sorted(F.y.unique()):
    tr = F[(F.y < y) & (F.wk >= 5) & (F.n_min >= 3) & (F.wk <= 14) & (F.post == 0)]
    if len(tr) < 500: continue
    x = tr[C1].astype(float); mu = x.mean(); sd = x.std().replace(0, 1)
    Z = np.c_[((x - mu) / sd).fillna(0).values, tr.hf.values]
    b = np.linalg.solve(Z.T @ Z + np.diag([50] * len(C1) + [1e-6]), Z.T @ tr.m.clip(-35, 35).values)
    te = F[(F.y == y) & (F.wk >= 5) & (F.n_min >= 3)].copy()
    te['pred'] = np.c_[((te[C1].astype(float) - mu) / sd).fillna(0).values, te.hf.values] @ b
    out.append(te)
P = pd.concat(out); P = P[P.close.notna()].copy()
P['gap'] = P.pred - P.close; P['ag'] = P.gap.abs(); P['res'] = P.m - P.close
P['win'] = np.where(P.res == 0, np.nan, (np.sign(P.res) == np.sign(P.gap)).astype(float))
cfp = P.notes.str.contains('Playoff|CFP', na=False)
P['kind'] = np.where(P.post == 1, np.where(cfp, 'CFP', 'bowl'), np.where(P.ccg == 1, 'conf title', 'regular'))


def rec(d):
    w = int(d.win.sum()); n = int(d.win.notna().sum())
    return {'w': w, 'l': n - w, 'pct': round(100 * w / n, 1) if n else None}


res = {'built': pd.Timestamp.now(tz='America/New_York').strftime('%Y-%m-%d'), 'seasons': sorted(int(y) for y in P.y.unique()),
       'note': 'Walk-forward: each season predicted by a model fit only on earlier seasons; stats part of the line only; graded against closing lines.',
       'mae': {'model': round(float((P.m - P.pred).abs().mean()), 2), 'close': round(float((P.m - P.close).abs().mean()), 2), 'games': len(P)},
       'by_gap': {f'{lo}-{hi}': rec(P[(P.kind == 'regular') & (P.ag >= lo) & (P.ag < hi)]) for lo, hi in [(0, 3), (3, 5), (5, 7), (7, 10), (10, 99)]},
       'by_kind': {k: dict(games=int((P.kind == k).sum()), mae_model=round(float((d.m - d.pred).abs().mean()), 2), mae_close=round(float((d.m - d.close).abs().mean()), 2),
                           gap3=rec(d[d.ag >= 3]), ab=rec(d[d.ag >= 5])) for k, d in P.groupby('kind')},
       'regular_ab_by_phase': {'weeks 5-7': rec(P[(P.kind == 'regular') & (P.ag >= 5) & (P.wk <= 7)]),
                               'weeks 8+': rec(P[(P.kind == 'regular') & (P.ag >= 5) & (P.wk >= 8)])},
       'regular_ab_by_season': {str(int(y)): {'weeks 5-7': rec(d[(d.ag >= 5) & (d.wk <= 7)]), 'weeks 8+': rec(d[(d.ag >= 5) & (d.wk >= 8)])}
                                for y, d in P[P.kind == 'regular'].groupby('y')}}
json.dump(res, open(OUT, 'w'), indent=1)
print(json.dumps(res, indent=1))
