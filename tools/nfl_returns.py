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

Dec 15 2026 (Aidan: Rodgers was cut, Watson is out for the year, Maye/Shough/Penix are hurt, all shown as "Benched"):
 - nflverse has no roster or injury rows for the coming week until midweek, so each QB's newest status is used instead, and
   his return curve is read that many weeks further along.
 - A QB who was cut or whose season is over never comes back (kept in returns_players.csv with zeros, for the page's note).
 - A QB on injured reserve can't return until his team has played 4 games without him.
 - nfl-data/qb_status.csv (season,team,qb,earliest_week,injury,note) holds news the data doesn't: earliest_week = first week he
   could realistically play ('out' = season over, blank = injury text only). His curve starts that week
   (0 before it), read for the games he'll have missed by then; the IR minimum works the same way.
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
    RS, ST, TEAMNOW, NEWS = {}, {}, {}, {}
    try:
        rw = pd.read_parquet(os.path.join(WD, 'inj', f'rw_{SEASON}.parquet'), columns=['week', 'team', 'gsis_id', 'status'])
        for r in rw.sort_values('week').itertuples():
            RS[(int(r.week), FR.get(r.team, r.team), r.gsis_id)] = r.status; TEAMNOW[r.gsis_id] = FR.get(r.team, r.team)
    except Exception as e: print('no weekly rosters:', e)
    try:
        ij = pd.read_parquet(os.path.join(WD, 'inj', f'in_{SEASON}.parquet'), columns=['week', 'team', 'gsis_id', 'report_status'])
        for r in ij.itertuples(): ST[(int(r.week), FR.get(r.team, r.team), r.gsis_id)] = r.report_status
    except Exception as e: print('no injury reports:', e)
    try:
        for r in pd.read_csv(os.path.join(ND, 'qb_status.csv'), dtype=str).fillna('').itertuples():
            if int(r.season) == SEASON: NEWS[(r.team, r.qb)] = (r.earliest_week.strip().lower(), r.injury)
    except Exception as e: print('no hand-set QB news:', e)
    return RS, ST, TEAMNOW, NEWS
RS, ST, TEAMNOW, NEWS = status_maps()
DESIG = ('Out', 'Doubtful', 'Questionable')
def newest(t, q, wk):
    """(roster status, its week, injury designation, its week) for QB q on team t: this week's if published, else the newest before it."""
    rws = [w for (w, tt, _) in RS if tt == t and w <= wk]; rw_ = max(rws) if rws else wk   # team's newest roster week
    rs = RS.get((rw_, t, q))
    if rs is None: rs = 'CUT'                                     # on the team earlier, not on its newest roster
    if any(w == wk and tt == t and v in DESIG for (w, tt, _), v in ST.items()): return rs, rw_, ST.get((wk, t, q)), wk   # final report is out
    old = [w for (w, tt, p), v in ST.items() if tt == t and p == q and v in DESIG and wk - 2 <= w <= wk]
    return (rs, rw_, ST[(max(old), t, q)], max(old)) if old else (rs, rw_, None, rw_)
def ir_floor(t, q, rw_):
    """First week a QB on IR may play: his team's 5th game from the first one he was on IR for."""
    w0 = None
    for w in sorted({w for (w, tt, _) in RS if tt == t and w <= rw_}, reverse=True):
        if RS.get((w, t, q)) not in IRS: break
        w0 = w
    wks = sorted(int(w) for w in g[(g.season == SEASON) & (g.game_type == 'REG') & ((g.home_team == t) | (g.away_team == t))].week)
    after = [w for w in wks if w0 is not None and w >= w0] + [19, 20, 21, 22]
    return after[4] if w0 is not None and len(after) > 4 else 0

done = g[g.result.notna()]; left = g[g.result.isna() & (g.season == SEASON)]
CW = int(left.week.min()) if len(left) else 99
TG = collections.defaultdict(list)
for r in done.itertuples():
    if r.gk not in n.index: continue
    x = n.loc[r.gk]
    TG[r.home_team].append((r.home_qb_id, float(x.home_538_qb_adj), r.home_qb_name, int(r.week) if r.season == SEASON else 0))
    TG[r.away_team].append((r.away_qb_id, float(x.away_538_qb_adj), r.away_qb_name, int(r.week) if r.season == SEASON else 0))
nxt = {}
for r in left.sort_values('week').itertuples():   # each team's next game: its projected starter
    for t, q, qn in ((r.home_team, r.home_qb_id, r.home_qb_name), (r.away_team, r.away_qb_id, r.away_qb_name)):
        nxt.setdefault(t, (q, qn, int(r.week)))

# Dec 24 2026: this week's starter as the team grades now set it (nfl_weekly.py's nfl_qb_starters.csv: listed QB out, so his
# backup starts). The starter's value moves the same way the grade did.
QDL = {}
try:
    for r in pd.read_csv(os.path.join(WD, 'nfl_qb_starters.csv')).itertuples():
        if r.starter != r.listed and r.team in nxt:
            ids = [x[0] for x in TG[r.team] if x[2] == r.starter]
            nxt[r.team] = (ids[-1] if ids else 'name:' + r.starter, r.starter, nxt[r.team][2]); QDL[r.team] = float(r.starter_adj) - float(r.listed_adj)
except Exception as e: print('no starter changes file:', e)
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
            missed = []   # weeks he has missed in a row (nflverse sometimes lists a starter who was inactive)
            for x in reversed(prev):
                if x[0] == reg and RS.get((x[3], t, reg)) not in IRS | {'INA'}: break
                missed.append(x[3])
            rs, rsw, st, stw = newest(t, reg, wk); early, injury = NEWS.get((t, regname), ('', ''))
            if TEAMNOW.get(reg, t) != t: continue   # on another team's roster now: nothing to project
            cut = rs in GONE - {'DEV'}
            grp = 'gone' if rs in GONE else 'ir' if rs in IRS else 'out' if st in ('Out', 'Doubtful') else 'q' if st == 'Questionable' else 'idle'
            sw = stw if grp in ('out', 'q') else rsw                      # the week his status is from
            mb = mbucket(min(sum(w < sw for w in missed), 6)); off = max(wk - sw, 0)
            adj0 = float(sn.loc[t, 'qb_adj']) if t in sn.index else prev[-1][1] + QDL.get(t, 0.)
            full = W_NF * (regadj - adj0) / 25; floor = ir_floor(t, reg, rsw) if grp == 'ir' else 0
            status = STATUS[grp]
            if cut or early == 'out': qs = [0.] * (H + 1); status = 'Released' if cut else 'Out for season'; floor = 0
            elif early or floor > CW:   # read his curve from the eve of that week, with the games he'll have missed by then
                e_ = max(int(float(early or 0)), floor); mb = mbucket(min(len(missed) + e_ - CW, 6)); floor = e_
                qs = [0.] + [0. if CW + h < e_ else curve(grp, mb, CW + h - e_ + 1) for h in range(1, H + 1)]
            else: qs = [0.] + [curve(grp, mb, h + off) for h in range(1, H + 1)]
            d = np.array([full * q for q in qs])
            prow.append(dict(team=t, qb=regname, status=status, injury=injury, earliest=floor if floor > CW else '', games_missed=len(missed), starter_now=nqn, value_if_back=round(full, 2),
                             **{f'wk{CW + h}': round(qs[h], 2) for h in range(1, H + 1)}))
    for h in range(1, H + 1): out.append(dict(team=t, h=h, week=CW + h, grade_change=round(float(d[h]), 3)))
pd.DataFrame(out).to_csv(os.path.join(ND, 'returns.csv'), index=False)
pd.DataFrame(prow, columns=['team', 'qb', 'status', 'injury', 'earliest', 'games_missed', 'starter_now', 'value_if_back'] + [f'wk{CW + h}' for h in range(1, H + 1)]) \
    .sort_values('value_if_back', ascending=False).to_csv(os.path.join(ND, 'returns_players.csv'), index=False)
print('returns: week', CW, '|', '; '.join(f"{r['team']} {r['qb']} ({r['status']}, missed {r['games_missed']}, {r['value_if_back']:+.1f} if back) for {r['starter_now']}" for r in prow) or 'every team has its regular QB')
