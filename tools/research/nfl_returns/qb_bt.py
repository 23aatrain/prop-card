"""Backtest: when a team's regular QB is out, project his return instead of carrying the backup forward.
QB value = nfelo's 538 QB adjustment (in Elo points; /25 = points). Origin = a team's game where its starter is not its
regular QB. For games h = 1..8 later, projected QB adjustment = q * regular QB's last value + (1 - q) * backup's value,
q = chance the regular QB is back by then, from his status at the origin (same return curves as other players, learned
on earlier seasons only). Compared with carrying the origin starter forward (what the sim does now)."""
import pickle, collections, sys
import numpy as np, pandas as pd

D = pickle.load(open(sys.argv[1], 'rb')); R = pickle.load(open(sys.argv[2], 'rb'))
bt, RS, ST, co_bt = D['bt'], D['RS'], D['ST'], D['co_bt']
WD = sys.argv[3]
FR = {'STL': 'LA', 'SD': 'LAC', 'OAK': 'LV', 'LAR': 'LA', 'JAC': 'JAX', 'ARZ': 'ARI', 'BLT': 'BAL', 'CLV': 'CLE', 'HST': 'HOU', 'SL': 'LA'}
IRS = {'RES', 'PUP', 'NON', 'SUS', 'NWT', 'EXE'}; GONE = {'CUT', 'DEV', 'RET', 'TRD', 'TRC', 'TRT', 'RSN', 'UDF', 'UFA'}
H = 8
g = pd.read_csv(f'{WD}/games.csv', low_memory=False); g = g[g.season >= 2013].copy()
for c in ('home_team', 'away_team'): g[c] = g[c].replace(FR)
def norm(x):
    p = x.split('_'); p[2] = FR.get(p[2], p[2]); p[3] = FR.get(p[3], p[3]); return '_'.join(p)
g['gk'] = g.game_id.map(norm)
n = pd.read_csv(f'{WD}/nfelo_games.csv'); n['gk'] = n.game_id.map(norm); n = n.drop_duplicates('gk').set_index('gk')
pl = pd.read_parquet(f'{WD}/inj/players.parquet')[['gsis_id', 'pfr_id']].dropna(); g2p = dict(zip(pl.gsis_id, pl.pfr_id))
g = g.sort_values(['gameday', 'gametime', 'game_id'])
TG = collections.defaultdict(list)   # team -> [(season, week, game_id, gk, qb gsis, qb_adj)]
for r in g.itertuples():
    if r.gk not in n.index: continue
    x = n.loc[r.gk]
    TG[r.home_team].append((r.season, r.week, r.game_id, r.gk, r.home_qb_id, float(x.home_538_qb_adj), r.home_qb_name))
    TG[r.away_team].append((r.season, r.week, r.game_id, r.gk, r.away_qb_id, float(x.away_538_qb_adj), r.away_qb_name))

QALL = R['QALL']
def qtab_for(S):   # learned on earlier seasons: rebuild from the player table saved by return_bt
    return R['QBY'][S] if 'QBY' in R else QALL

def status(s, w, t, pfr, missed):
    rs = RS.get((s, w, t, pfr)); st = ST.get((s, w, t, pfr))
    if rs in GONE: grp = 'gone'
    elif rs in IRS: grp = 'ir'
    elif st in ('Out', 'Doubtful'): grp = 'out'
    elif st == 'Questionable': grp = 'q'
    else: grp = 'idle'
    mb = '0' if missed == 0 else '1' if missed == 1 else '2-3' if missed <= 3 else '4+'
    return grp, mb

rows = []
for t, L in TG.items():
    for i, (s, w, gid, gk, qb, adj, qn) in enumerate(L):
        if s < 2016 or pd.isna(qb): continue
        prev = [x for x in L[max(0, i - 8):i]]
        if len(prev) < 4: continue
        cnt = collections.Counter(x[4] for x in prev); reg, nreg = cnt.most_common(1)[0]
        if reg == qb or nreg < 4: continue
        # regular QB's last value with this team, and games he has missed in a row
        regadj = float(np.nanmedian([x[5] for x in prev if x[4] == reg][-4:]))
        missed = 0
        for x in reversed(prev):
            if x[4] == reg: break
            missed += 1
        grp, mb = status(s, w, t, g2p.get(reg), missed)
        for h in range(1, H + 1):
            if i + h >= len(L) or L[i + h][0] != s: break
            f = L[i + h]
            rows.append(dict(season=s, team=t, origin=gid, gid=f[2], h=h, grp=grp, mb=mb, reg=reg, back=f[4] == reg,
                             carry=adj, regadj=regadj, actual=f[5], reg_name=[x[6] for x in prev if x[4] == reg][-1], origin_qb=qn))
Q = pd.DataFrame(rows)
print('origins where the regular QB was not starting:', Q[Q.h == 1].shape[0])
print(Q[Q.h == 1].groupby(['grp', 'mb']).size())
print('\nQB back h games later, actual rate by status:')
print(Q.groupby(['grp', 'h']).back.mean().unstack().round(2))

# projected QB adjustment with the general return curves (QALL learned 2014-25 is in-sample: also try season-held-out)
def qv(r, tab):
    v = tab.get((r.grp, r.mb, r.h)) or tab.get((r.grp, '*', r.h)); return v[0] if v else 0.5
Q['q'] = [qv(r, QALL) for r in Q.itertuples()]
Q['ret'] = Q.q * Q.regadj + (1 - Q.q) * Q.carry
Q['all_back'] = Q.regadj
print('\nTeam QB value miss vs actual starter value (points = Elo/25):')
for m in ('carry', 'ret', 'all_back'): print(m, round(((Q[m] - Q.actual) / 25).abs().mean(), 3))

# game level: swap the projected QB value into the walk-forward prediction for the later game
B = bt.drop_duplicates('game_id').set_index('game_id')
E = []
for gid, x in Q.groupby('gid'):
    if gid not in B.index: continue
    b = B.loc[gid]; cn = co_bt[b.season]['d_nf']
    for (origin, h), y in x.groupby(['origin', 'h']):
        r = dict(season=b.season, h=h, result=b.result, line=b.spread_line, actual=b.p)
        for m in ('carry', 'ret', 'all_back'):
            adj = 0.
            for z in y.itertuples():
                sgn = 1 if z.team == b.home_team else -1
                adj += sgn * (getattr(z, m) - z.actual) / 25 * cn
            r[m] = b.p + adj
        E.append(r)
E = pd.DataFrame(E)
print('\nGame margin mean abs miss, games where a team was missing its regular QB at the origin (n=%d)' % len(E))
cols = ['carry', 'ret', 'all_back', 'actual']
print(E.groupby('h')[cols].apply(lambda x: x.sub(E.loc[x.index, 'result'], axis=0).abs().mean()).round(3).assign(n=E.groupby('h').size()).to_string())
print('all', {m: round((E[m] - E.result).abs().mean(), 3) for m in cols})
d = (E.ret - E.result).abs() - (E.carry - E.result).abs(); print(f'ret minus carry {d.mean():+.3f} (se {d.std() / np.sqrt(len(d)):.3f})')
d = (E.all_back - E.result).abs() - (E.carry - E.result).abs(); print(f'all_back minus carry {d.mean():+.3f} (se {d.std() / np.sqrt(len(d)):.3f})')
print('by season ret-carry', {S: round(((x.ret - x.result).abs() - (x.carry - x.result).abs()).mean(), 3) for S, x in E.groupby('season')})
from math import erf, sqrt
Phi = np.vectorize(lambda z: 0.5 * (1 + erf(z / sqrt(2))))
k = E.result != 0; y = (E.result[k] > 0).astype(float)
for m in cols:
    p = Phi(E[m][k] / 11.1).clip(1e-4, 1 - 1e-4); print(m, 'logloss', round(float(-(y * np.log(p) + (1 - y) * np.log(1 - p)).mean()), 4))
pickle.dump(dict(Q=Q, E=E), open('qb_bt.pkl', 'wb'))
