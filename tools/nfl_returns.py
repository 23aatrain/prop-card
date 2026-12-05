"""QBs coming back, for the NFL Playoff Simulator (Aidan, Dec 5 2026: "factor in when players will return from injury").

Usage: python3 tools/nfl_returns.py WORKDIR nfl-data
WORKDIR = the folder nfl_weekly.py just ran in (tools/nfl_auto.py's temp folder): games.csv, nfelo_games.csv,
elo_snapshot.csv, inj/in_SEASON.parquet, inj/rw_SEASON.parquet, inj/players.parquet.
Writes nfl-data/returns.csv (team, h = weeks after this week, grade change) and nfl-data/returns_players.csv.

The team grades rate every team with this week's starting QB for all of its games left. When a team's regular QB (4+ of
its last 8 starts) is not starting this week, this gives each later week his chance to be back, from his status now
(IR/PUP, Out/Doubtful, Questionable, not listed, cut) and the games he has missed in a row, using return curves learned
on 2014-2025 players (nfl-data/return_curves.json). The team's grade that week moves by
  nfelo weight x chance back x (regular QB's value - this week's starter's value) / 25,
QB values = nfelo's 538 QB adjustment (regular QB: median of his last 4 starts, this week's starter: nfelo's current).

Backtest (tools/research/nfl_returns/), 2016-2025, every game 1-10 weeks after each week, with every team's nfelo frozen
at that week as the sim does: margin miss -0.035 points (standard error 0.005), better in 9 of 10 seasons; on the 6,411
games of teams missing their regular QB, -0.101 (se 0.016). Projecting all other injured players the same way did not
help (+0.004, se 0.005), so their injuries are carried forward as before.
"""
import sys, os, json, collections
import numpy as np, pandas as pd

WD, ND = os.path.abspath(sys.argv[1]), os.path.abspath(sys.argv[2])
CUR = json.load(open(os.path.join(ND, 'return_curves.json'))); H = int(CUR['H']); CV = CUR['curves']
IRS = {'RES', 'PUP', 'NON', 'SUS', 'NWT', 'EXE'}; GONE = {'CUT', 'DEV', 'RET', 'TRD', 'TRC', 'TRT', 'RSN', 'UDF', 'UFA'}
FR = {'STL': 'LA', 'SD': 'LAC', 'OAK': 'LV', 'LAR': 'LA', 'JAC': 'JAX', 'ARZ': 'ARI', 'BLT': 'BAL', 'CLV': 'CLE', 'HST': 'HOU', 'SL': 'LA'}
STATUS = {'ir': 'IR', 'out': 'Out', 'q': 'Questionable', 'idle': 'Benched / not listed', 'gone': 'Released'}

def curve(grp, mb, h):
    h = min(h, H); v = CV.get(f'{grp}|{mb}|{h}')
    return v if v is not None else CV.get(f'{grp}|*|{h}', 0.5)
def mbucket(n): return '0' if n == 0 else '1' if n == 1 else '2-3' if n <= 3 else '4+'
def norm(x):
    p = x.split('_'); p[2] = FR.get(p[2], p[2]); p[3] = FR.get(p[3], p[3]); return '_'.join(p)

W_NF = float(pd.read_csv(os.path.join(ND, 'inputs.csv')).set_index('input').weight.get('nfelo team rating', 1.0))
g = pd.read_csv(os.path.join(WD, 'games.csv'), low_memory=False)
SEASON = int(g.season.max()); g = g[g.season >= SEASON - 1].copy()
for c in ('home_team', 'away_team'): g[c] = g[c].replace(FR)
g['gk'] = g.game_id.map(norm); g = g.sort_values(['gameday', 'gametime', 'game_id'])
n = pd.read_csv(os.path.join(WD, 'nfelo_games.csv')); n['gk'] = n.game_id.map(norm); n = n.drop_duplicates('gk').set_index('gk')
sn = pd.read_csv(os.path.join(WD, 'elo_snapshot.csv')); sn['team'] = sn.team.replace(FR)
sn = sn.sort_values(['season', 'week']).groupby('team').tail(1).set_index('team')
pl = pd.read_parquet(os.path.join(WD, 'inj', 'players.parquet'), columns=['gsis_id', 'pfr_id']).dropna(); g2p = dict(pl.values)

def status_maps():
    RS, ST, TEAMNOW = {}, {}, {}
    try:
        rw = pd.read_parquet(os.path.join(WD, 'inj', f'rw_{SEASON}.parquet'), columns=['week', 'team', 'gsis_id', 'status'])
        for r in rw.sort_values('week').itertuples():
            RS[(int(r.week), FR.get(r.team, r.team), r.gsis_id)] = r.status; TEAMNOW[r.gsis_id] = FR.get(r.team, r.team)
    except Exception as e: print('no weekly rosters:', e)
    try:
        ij = pd.read_parquet(os.path.join(WD, 'inj', f'in_{SEASON}.parquet'), columns=['week', 'team', 'gsis_id', 'report_status'])
        for r in ij.itertuples(): ST[(int(r.week), FR.get(r.team, r.team), r.gsis_id)] = r.report_status
    except Exception as e: print('no injury reports:', e)
    return RS, ST, TEAMNOW
RS, ST, TEAMNOW = status_maps()

done = g[g.result.notna()]; left = g[g.result.isna() & (g.season == SEASON)]
CW = int(left.week.min()) if len(left) else 99
TG = collections.defaultdict(list)
for r in done.itertuples():
    if r.gk not in n.index: continue
    x = n.loc[r.gk]
    TG[r.home_team].append((r.home_qb_id, float(x.home_538_qb_adj), r.home_qb_name))
    TG[r.away_team].append((r.away_qb_id, float(x.away_538_qb_adj), r.away_qb_name))
nxt = {}
for r in left.sort_values('week').itertuples():   # each team's next game: its projected starter
    for t, q, qn in ((r.home_team, r.home_qb_id, r.home_qb_name), (r.away_team, r.away_qb_id, r.away_qb_name)):
        nxt.setdefault(t, (q, qn, int(r.week)))

teams = sorted(set(left.home_team) | set(left.away_team)); out = []; prow = []
for t in teams:
    d = np.zeros(H + 1)
    prev = TG[t][-8:]
    if len(prev) >= 4 and t in nxt:
        cnt = collections.Counter(x[0] for x in prev if pd.notna(x[0])); reg, nreg = cnt.most_common(1)[0]
        nq, nqn, wk = nxt[t]
        if pd.isna(nq): nq, nqn = prev[-1][0], prev[-1][2]
        if reg != nq and nreg >= 4:
            vals = [x[1] for x in prev if x[0] == reg]; regadj = float(np.nanmedian(vals[-4:])); regname = [x[2] for x in prev if x[0] == reg][-1]
            miss = 0
            for x in reversed(prev):
                if x[0] == reg: break
                miss += 1
            rs = RS.get((wk, t, reg)); st = ST.get((wk, t, reg))
            moved = TEAMNOW.get(reg, t) != t   # on another team's roster now
            grp = 'gone' if rs in GONE or moved else 'ir' if rs in IRS else 'out' if st in ('Out', 'Doubtful') else 'q' if st == 'Questionable' else 'idle'
            adj0 = float(sn.loc[t, 'qb_adj']) if t in sn.index else prev[-1][1]
            full = W_NF * (regadj - adj0) / 25
            qs = [0.] + [0. if moved else curve(grp, mbucket(min(miss, 6)), h) for h in range(1, H + 1)]
            if moved: continue   # playing for another team: nothing to project
            d = np.array([full * q for q in qs])
            prow.append(dict(team=t, qb=regname, status=STATUS[grp], games_missed=miss, starter_now=nqn, value_if_back=round(full, 2),
                             **{f'wk{CW + h}': round(qs[h], 2) for h in range(1, H + 1)}))
    for h in range(1, H + 1): out.append(dict(team=t, h=h, week=CW + h, grade_change=round(float(d[h]), 3)))
pd.DataFrame(out).to_csv(os.path.join(ND, 'returns.csv'), index=False)
pd.DataFrame(prow, columns=['team', 'qb', 'status', 'games_missed', 'starter_now', 'value_if_back'] + [f'wk{CW + h}' for h in range(1, H + 1)]) \
    .sort_values('value_if_back', ascending=False).to_csv(os.path.join(ND, 'returns_players.csv'), index=False)
print('returns: week', CW, '|', '; '.join(f"{r['team']} {r['qb']} ({r['status']}, {r['value_if_back']:+.1f} if back) for {r['starter_now']}" for r in prow) or 'every team has its regular QB')
