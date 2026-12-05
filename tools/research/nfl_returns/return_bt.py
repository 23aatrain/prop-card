"""Backtest: does projecting injured players' returns beat carrying this week's injury number forward?
Origin = a team's game in week W (its injury report). For each later game h = 1..8 team games ahead (same season),
project the team's injury number three ways and swap it into the walk-forward model's prediction for that game.
"""
import pickle, collections, sys
import numpy as np, pandas as pd

D = pickle.load(open(sys.argv[1], 'rb'))
PP, a, bt, RS, ST, snap, tgl, co_bt = D['PP'], D['a'], D['bt'], D['RS'], D['ST'], D['snap'], D['tgl'], D['co_bt']
RHO = 0.5 ** (1 / 12)
H = 10
IRS = {'RES', 'PUP', 'NON', 'SUS', 'NWT', 'EXE'}   # can come back
GONE = {'CUT', 'DEV', 'RET', 'TRD', 'TRC', 'TRT', 'RSN', 'UDF', 'UFA'}

pp = PP[PP.pid.notna()].copy()
pp['w'] = np.where(pp.contrib.abs() > 1e-9, pp.pts / pp.contrib.replace(0, np.nan), np.nan)
pp['w'] = pp.w.fillna((pp.ovr - 62).clip(lower=0) / D['MNORM'])
IJ = PP.groupby(['game_id', 'team']).pts.sum().to_dict()

# team schedules, index of each game
SCHED = {t: sorted(L) for t, L in tgl.items()}
POS = {(gid, t): i for t, L in SCHED.items() for i, (_, gid, s, w) in enumerate(L)}

def played(gid, t, pid): return snap.get((gid, t), {}).get(pid, 0) > 0.05

def sgroup(s, w, t, pid, status):
    rs = RS.get((s, w, t, pid))
    if rs in GONE: return 'gone'
    if rs in IRS: return 'ir'
    return {'out': 'out', 'qL': 'q', 'qN': 'q'}.get(status, 'active' if status in ('listedL', 'noneL') else 'idle')

rows = []
for r in pp.itertuples():
    t = r.team; i = POS.get((r.game_id, t))
    if i is None: continue
    L = SCHED[t]; _, gid, s, w = L[i]
    miss = 0
    for j in range(i - 1, max(-1, i - 9), -1):
        if L[j][2] != s and j < i - 1: break
        if played(L[j][1], t, r.pid): break
        miss += 1
    g = sgroup(s, w, t, r.pid, r.status)
    fut = []
    for h in range(0, H + 1):
        if i + h < len(L) and L[i + h][2] == s: fut.append(played(L[i + h][1], t, r.pid) if (L[i + h][1], t) in snap else None)
        else: fut.append(None)
    rows.append((r.game_id, t, s, w, r.pid, r.c, r.p, r.baked, r.w, g, min(miss, 6), *fut))
X = pd.DataFrame(rows, columns=['gid', 'team', 'season', 'week', 'pid', 'c', 'p', 'baked', 'w', 'grp', 'miss'] + [f'f{h}' for h in range(H + 1)])
X['mb'] = pd.cut(X.miss, [-1, 0, 1, 3, 99], labels=['0', '1', '2-3', '4+']).astype(str)
print('player rows', len(X))

def qtable(tr):
    out = {}
    for h in range(1, H + 1):
        y = tr[f'f{h}'].dropna().astype(float); g = tr.loc[y.index]
        for k, v in y.groupby([g.grp, g.mb]):
            out[(k[0], k[1], h)] = ((v.sum() + 1) / (len(v) + 2), len(v))
        for k, v in y.groupby(g.grp): out[(k, '*', h)] = ((v.sum() + 1) / (len(v) + 2), len(v))
    return out

# return curves for the page (all seasons 2014-2025)
QALL = qtable(X[X.season.between(2014, 2025)])
print('\nP(plays h games later), by status now and games already missed')
for gname in ('ir', 'out', 'q', 'gone', 'idle', 'active'):
    for mb in ('0', '1', '2-3', '4+'):
        v = [QALL.get((gname, mb, h)) for h in range(1, H + 1)]
        if v[0] and v[0][1] >= 200: print(f'{gname:6} {mb:3}', ' '.join(f'{x[0]:.2f}' for x in v), f'n={v[0][1]}')

def project(Xo, Q, method):
    """Projected injury number per (origin row team) for h=1..H."""
    res = {}
    for r in Xo.itertuples():
        qs = []
        for h in range(1, H + 1):
            if method == 'carry' or (method == 'hyb' and r.grp in ('active', 'idle')): q = r.p
            else:
                q = Q.get((r.grp, r.mb, h)) or Q.get((r.grp, '*', h)); q = q[0] if q else r.p
            qs.append(q)
        b = r.baked; q0 = r.p
        exp_pc = [r.c * q0] + [r.c * q for q in qs]
        for h in range(1, H + 1):
            if method != 'retnd': b = b * RHO + (1 - RHO) * exp_pc[h - 1]
            res[(r.gid, r.team, h)] = res.get((r.gid, r.team, h), 0) + (r.c * qs[h - 1] - b) * r.w
    return res

# evaluation games: walk-forward model predictions
B = bt.set_index('game_id')
out = []
for S in range(2016, 2026):
    Q = qtable(X[(X.season < S) & (X.season >= 2014)])
    Xs = X[X.season == S]
    P_ret = project(Xs, Q, 'ret'); P_bk = project(Xs, Q, 'carry'); P_hy = project(Xs, Q, 'hyb'); P_nd = project(Xs, Q, 'retnd')
    ci = co_bt[S]['d_inj']
    for t, L in SCHED.items():
        for i, (_, gid, s, w) in enumerate(L):
            if s != S: continue
            V0 = IJ.get((gid, t), np.nan)
            for h in range(1, H + 1):
                if i + h >= len(L) or L[i + h][2] != S: break
                out.append((S, w, t, gid, L[i + h][1], h, V0, P_bk.get((gid, t, h), 0.), P_ret.get((gid, t, h), 0.), P_hy.get((gid, t, h), 0.), P_nd.get((gid, t, h), 0.), IJ.get((L[i + h][1], t), np.nan), ci))
E = pd.DataFrame(out, columns=['season', 'week', 'team', 'origin', 'gid', 'h', 'carry', 'decay', 'ret', 'hyb', 'retnd', 'actual', 'ci'])
# team-level: how close is each projection to the injury number the model actually used at game time
print('\nTeam injury number, mean abs miss vs the number used at game time (points of grade):')
for h, x in E.groupby('h'):
    x = x.dropna()
    print(h, ' '.join(f'{m}={(x.ci * (x[m] - x.actual)).abs().mean():.3f}' for m in ('carry', 'decay', 'ret', 'hyb')), len(x))

# game-level: same origin week for both teams
G = []
for (S, gid, h), x in E.groupby(['season', 'gid', 'h']):
    if gid not in B.index or len(x) != 2: continue
    b = B.loc[gid]
    if isinstance(b, pd.DataFrame): b = b.iloc[0]
    xh = x[x.team == b.home_team]; xa = x[x.team == b.away_team]
    if len(xh) != 1 or len(xa) != 1 or xh.origin.iloc[0] == xa.origin.iloc[0] and False: pass
    if len(xh) != 1 or len(xa) != 1: continue
    ci = x.ci.iloc[0]; base = b.p - ci * b.d_inj
    r = dict(season=S, h=h, result=b.result, line=b.spread_line, actual=b.p, none=base + ci * 0)
    for m in ('carry', 'decay', 'ret', 'hyb'): r[m] = base + ci * (xh[m].iloc[0] - xa[m].iloc[0])
    G.append(r)
G = pd.DataFrame(G)
print('\nGame margin mean abs miss, by games ahead (lower is better). actual = injuries as reported at game time')
cols = ['carry', 'decay', 'ret', 'hyb', 'none', 'actual']
T = G.groupby('h')[cols].apply(lambda x: x.sub(G.loc[x.index, 'result'], axis=0).abs().mean()).round(3)
T['n'] = G.groupby('h').size(); print(T.to_string())
allm = {m: (G[m] - G.result).abs().mean() for m in cols}
print('all', {k: round(v, 4) for k, v in allm.items()}, len(G))
# paired difference and its standard error
for m in ('ret', 'hyb', 'decay', 'none'):
    d = (G[m] - G.result).abs() - (G.carry - G.result).abs()
    print(f'{m} minus carry: {d.mean():+.4f} (se {d.std() / np.sqrt(len(d)):.4f})')
for m in ('ret', 'decay', 'none'):
    for S, x in G.groupby('season'):
        pass
print('\nby season hyb-carry:', {S: round(((x.hyb - x.result).abs() - (x.carry - x.result).abs()).mean(), 3) for S, x in G.groupby('season')})
print('\nby season ret-carry:', {S: round(((x.ret - x.result).abs() - (x.carry - x.result).abs()).mean(), 3) for S, x in G.groupby('season')})
# squared error / win-prob log loss with sigma 11.1
from math import erf, sqrt
Phi = np.vectorize(lambda z: 0.5 * (1 + erf(z / sqrt(2))))
for m in cols:
    pw = Phi(G[m] / 11.1).clip(1e-4, 1 - 1e-4); y = (G.result > 0).astype(float); k = G.result != 0
    print(m, 'logloss', round(float(-(y[k] * np.log(pw[k]) + (1 - y[k]) * np.log(1 - pw[k])).mean()), 5), 'rmse', round(float(np.sqrt(((G[m] - G.result) ** 2).mean())), 4))
pickle.dump(dict(QALL=QALL, G=G, E=E), open('ret_bt.pkl', 'wb'))
import json
json.dump({'note': 'Chance an NFL player plays h team games later, by his status now and team games already missed in a row. Learned on 2014-2025 nflverse snap counts, injury reports and weekly rosters (tools/research/nfl_returns). ir = IR/PUP/NFI/suspended list, out = Out or Doubtful, q = Questionable, gone = cut/traded/retired, idle = not playing but not listed, active = played last game and not listed.',
           'H': H, 'curves': {f'{k[0]}|{k[1]}|{k[2]}': round(v[0], 4) for k, v in QALL.items()},
           'n': {f'{k[0]}|{k[1]}|{k[2]}': v[1] for k, v in QALL.items() if k[2] == 1}}, open('return_curves.json', 'w'), indent=0)
print('curves saved')
