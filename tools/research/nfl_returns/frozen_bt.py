"""Backtest as the playoff sim sees it: every team's nfelo frozen at the origin week (no results in between), and only the
QB and injury terms projected. Compares carrying this week's QB and injuries forward (the sim now) with return curves."""
import pickle, sys, collections
import numpy as np, pandas as pd
from math import erf, sqrt
D = pickle.load(open(sys.argv[1], 'rb')); R = pickle.load(open(sys.argv[2], 'rb')); QB = pickle.load(open(sys.argv[3], 'rb')); WD = sys.argv[4]
bt, co_bt = D['bt'], D['co_bt']; E = R['E']; Q = QB['Q']
FR = {'STL': 'LA', 'SD': 'LAC', 'OAK': 'LV', 'LAR': 'LA', 'JAC': 'JAX', 'ARZ': 'ARI', 'BLT': 'BAL', 'CLV': 'CLE', 'HST': 'HOU', 'SL': 'LA'}
def norm(x):
    p = x.split('_'); p[2] = FR.get(p[2], p[2]); p[3] = FR.get(p[3], p[3]); return '_'.join(p)
n = pd.read_csv(f'{WD}/nfelo_games.csv'); n['gk'] = n.game_id.map(norm); n = n.drop_duplicates('gk')
NF = {}
for r in n.itertuples():
    p = r.gk.split('_'); aw, hm = p[2], p[3]
    NF[(r.gk, hm)] = (r.starting_nfelo_home, r.home_538_qb_adj); NF[(r.gk, aw)] = (r.starting_nfelo_away, r.away_538_qb_adj)
QR = {(r.team, r.origin, r.h): r.ret for r in Q.itertuples()}
B = bt.drop_duplicates('game_id').set_index('game_id')
rows = []
for (S, gid, h), x in E.groupby(['season', 'gid', 'h']):
    if gid not in B.index or len(x) != 2: continue
    b = B.loc[gid]; ci = co_bt[S]['d_inj']; cn = co_bt[S]['d_nf']
    xh = x[x.team == b.home_team]; xa = x[x.team == b.away_team]
    if len(xh) != 1 or len(xa) != 1: continue
    xh, xa = xh.iloc[0], xa.iloc[0]
    o = {}
    ok = True
    for side, z in (('h', xh), ('a', xa)):
        k = (norm(z.origin), z.team)
        if k not in NF: ok = False; break
        nf0, qb0 = NF[k]; o[side] = dict(nf=nf0, qbc=qb0, qbr=QR.get((z.team, z.origin, h), qb0), Vc=z.carry, Vr=z.retnd, Vd=z.ret)
    if not ok or any(pd.isna(v) for d_ in o.values() for v in d_.values()): continue
    base = b.p - cn * b.d_nf - ci * b.d_inj
    def m(qb, V): return base + cn * ((o['h']['nf'] + o['h'][qb]) - (o['a']['nf'] + o['a'][qb])) / 25 + ci * (o['h'][V] - o['a'][V])
    qbmiss = (o['h']['qbr'] != o['h']['qbc']) or (o['a']['qbr'] != o['a']['qbc'])
    rows.append(dict(season=S, h=h, result=b.result, qbmiss=qbmiss, carry=m('qbc', 'Vc'), qb_only=m('qbr', 'Vc'), inj_only=m('qbc', 'Vr'),
                     full=m('qbr', 'Vr'), full_decay=m('qbr', 'Vd')))
G = pd.DataFrame(rows); cols = ['carry', 'qb_only', 'inj_only', 'full', 'full_decay']
Phi = np.vectorize(lambda z: 0.5 * (1 + erf(z / sqrt(2))))
def report(G, label):
    print(f'\n{label}: n={len(G)}')
    print(G.groupby('h')[cols].apply(lambda x: x.sub(G.loc[x.index, 'result'], axis=0).abs().mean()).round(3).assign(n=G.groupby('h').size()).to_string())
    for c in cols[1:]:
        d = (G[c] - G.result).abs() - (G.carry - G.result).abs()
        k = G.result != 0; y = (G.result[k] > 0).astype(float)
        ll = lambda col: float(-(y * np.log(Phi(G[col][k] / 11.1).clip(1e-4, 1 - 1e-4)) + (1 - y) * np.log(1 - Phi(G[col][k] / 11.1).clip(1e-4, 1 - 1e-4))).mean())
        seas = sum(((x[c] - x.result).abs() - (x.carry - x.result).abs()).mean() < 0 for _, x in G.groupby('season'))
        print(f'{c:10} miss {d.mean():+.4f} (se {d.std() / np.sqrt(len(d)):.4f}); logloss {ll(c) - ll("carry"):+.5f}; better in {seas} of {G.season.nunique()} seasons')
report(G, 'All later games, nfelo frozen at the origin week')
report(G[G.qbmiss], 'Games where a team was missing its regular QB at the origin')
pickle.dump(G, open('frozen_bt.pkl', 'wb'))
