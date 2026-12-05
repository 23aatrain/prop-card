"""Build cfb-data/team_stats.json: season stats and ranks for the team profiles on cfb-grades.html.

Aidan, Dec 5 2026: "add more stats similar to NFL and include their ranking in that stat". Same set as the NFL Team Grades
team panel, from cfbfastR play-by-play (sportsdataverse) and ESPN team box scores:
  offense and defense (what it allowed): points, yards per play, EPA per play, rushing and passing EPA, success rate,
  3rd-down conversions, explosive plays, runs stuffed, sack rate, turnovers, plays per game, pass rate, penalty yards;
  special teams: field goals, extra points, net punt, kick and punt return averages (for and allowed).
Ranks are among FBS teams, 1 = best (for defense, 1 = allows the least). "adj" ranks and the Overall offense / defense
ranks are opponent-adjusted: offense and defense effects fit together game by game (FCS opponents pooled), shrunk toward
average, the same fit the Line Shop's matchup panel uses. Information only: not used by the spread model.

Usage: python3 -I tools/cfb_profiles.py SCHEDULE.parquet PBP.parquet TEAM_BOX.parquet OUT.json
"""
import json, sys, datetime
import numpy as np, pandas as pd

SCHED, PBP, BOX, OUT = sys.argv[1:5]

s = pd.read_parquet(SCHED)
s = s[(s.completed == True) & s.home_points.notna() & s.away_points.notna()].copy()
Y = int(s.season.max())
fbs = set(s.loc[s.home_division == 'fbs', 'home_id']) | set(s.loc[s.away_division == 'fbs', 'away_id'])
name = dict(zip(s.home_id, s.home_team)) | dict(zip(s.away_id, s.away_team))
G = s.set_index('game_id')
done = set(G.index)

# ---------- points (every completed game, FCS opponents included) ----------
pf = pd.concat([s[['game_id', 'home_id', 'away_id', 'home_points', 'away_points', 'neutral_site']].set_axis(['g', 't', 'o', 'pf', 'pa', 'neu'], axis=1).assign(ha=1),
                s[['game_id', 'away_id', 'home_id', 'away_points', 'home_points', 'neutral_site']].set_axis(['g', 't', 'o', 'pf', 'pa', 'neu'], axis=1).assign(ha=-1)])
pf['ha'] = np.where(pf.neu == True, 0, pf.ha)

# ---------- plays ----------
COLS = ['game_id', 'pos_team_id', 'def_pos_team_id', 'scrimmage_play', 'rush', 'pass', 'sack', 'EPA', 'EPA_success', 'statYardage',
        'start.down', 'start.distance', 'touchdown', 'turnover_vec', 'type.text', 'kneel_down',
        'kickoff_play', 'kickoff_tb', 'yds_kickoff_return', 'kick_return_team', 'kickoff_return_player_name',
        'punt', 'punt_tb', 'punt_blocked', 'yds_punted', 'yds_punt_return', 'punt_return_team', 'punt_return_player_name',
        'fg_attempt', 'fg_made', 'fg_team', 'yds_fg', 'xp_attempt', 'xp_made']
d = pd.read_parquet(PBP, columns=COLS)
d = d[d.game_id.isin(done)].copy()
for c in ('pos_team_id', 'def_pos_team_id', 'kick_return_team', 'punt_return_team', 'fg_team'):
    d[c] = pd.to_numeric(d[c], errors='coerce')
B = lambda c: d[c].fillna(False).astype(bool)

sc = d[B('scrimmage_play') & (B('rush') | B('pass')) & ~B('kneel_down') & d.EPA.notna() & d.pos_team_id.notna() & d.def_pos_team_id.notna()].copy()
p = sc['pass'].fillna(False).astype(bool); r = ~p
y = sc.statYardage.fillna(0)
sc['re'] = sc.EPA.where(r); sc['pe'] = sc.EPA.where(p)
sc['sr'] = sc.EPA_success.fillna(False).astype(float)
sc['ex'] = ((r & (y >= 10)) | (p & (y >= 20))).astype(float)
sc['st'] = (y <= 0).where(r).astype(float)
sc['sk'] = sc.sack.fillna(False).astype(float).where(p)
sc['p'] = p.astype(float); sc['y'] = y
t3 = sc['start.down'] == 3
sc['t3n'] = t3.astype(float)
sc['t3'] = (t3 & ((y >= sc['start.distance']) | sc.touchdown.fillna(False).astype(bool)) & ~sc.turnover_vec.fillna(False).astype(bool)).astype(float)
TO_TYPES = ('Interception Return', 'Interception Return Touchdown', 'Fumble Recovery (Opponent)', 'Fumble Recovery (Opponent) Touchdown', 'Fumble Return Touchdown')
sc['to'] = sc['type.text'].isin(TO_TYPES).astype(float)

# per team-game rows (offense side), for the opponent-adjusted fit
gg = sc.groupby(['game_id', 'pos_team_id', 'def_pos_team_id'], as_index=False).agg(
    epa=('EPA', 'mean'), rush_epa=('re', 'mean'), pass_epa=('pe', 'mean'), sr=('sr', 'mean'), expl=('ex', 'mean'), stuff=('st', 'mean'),
    ypp=('y', 'mean'), n=('y', 'size'))
gg = gg[gg.n >= 20]
gg['ha'] = [0 if G.at[g, 'neutral_site'] == True else (1 if G.at[g, 'home_id'] == o else -1) for g, o in zip(gg.game_id, gg.pos_team_id)]
gg = gg.merge(pf[['g', 't', 'pf']].rename(columns={'g': 'game_id', 't': 'pos_team_id', 'pf': 'ppg'}), on=['game_id', 'pos_team_id'], how='left')

ADJ = {'epa': True, 'rush_epa': True, 'pass_epa': True, 'sr': True, 'expl': True, 'stuff': False, 'ypp': True, 'ppg': True}
L = gg.copy()
L['o'] = np.where(L.pos_team_id.isin(fbs), L.pos_team_id, -1); L['de'] = np.where(L.def_pos_team_id.isin(fbs), L.def_pos_team_id, -1)
T = sorted(set(L.o) | set(L.de)); ix = {k: i for i, k in enumerate(T)}; n = len(T)
R = {}
for m in ADJ:
    Lm = L.dropna(subset=[m])
    A = np.zeros((len(Lm), 2 * n + 2)); rr = np.arange(len(Lm))
    A[rr, [ix[k] for k in Lm.o]] = 1; A[rr, [n + ix[k] for k in Lm.de]] = 1; A[:, 2 * n] = 1; A[:, 2 * n + 1] = Lm.ha.values
    b = np.linalg.solve(A.T @ A + np.diag(np.r_[np.full(2 * n, 4.0), 1e-6, 1e-6]), A.T @ Lm[m].values)
    R[m] = dict(o=dict(zip(T, b[:n])), d=dict(zip(T, b[n:2 * n])))
F = sorted(fbs & set(T))


def adj_rank(m, side):
    v = R[m][side]; good = ADJ[m]
    key = (lambda k: -v[k]) if (good is True) == (side == 'o') else (lambda k: v[k])
    return {k: i + 1 for i, k in enumerate(sorted(F, key=key))}


AR = {(m, sd): adj_rank(m, sd) for m in ADJ for sd in ('o', 'd')}

# ---------- season numbers on offense and on defense ----------
def side(k):
    g = sc.groupby(k)
    o = pd.DataFrame({'ypp': g.y.mean(), 'epa': g.EPA.mean(), 'rush_epa': g.re.mean(), 'pass_epa': g.pe.mean(), 'sr': g.sr.mean(),
                      'expl': g.ex.mean(), 'stuff': g.st.mean(), 'sack_rate': g.sk.mean(), 'pass_rate': g.p.mean(),
                      'third': g.t3.sum() / g.t3n.sum().clip(lower=1), 'to_n': g.to.sum(), 'n': g.size(), 'games': g.game_id.nunique()})
    o['to_pg'] = o.to_n / o.games; o['plays'] = o.n / o.games
    return o


O, D = side('pos_team_id'), side('def_pos_team_id')
pts = pf.groupby('t').agg(gp=('pf', 'size'), pf=('pf', 'mean'), pa=('pa', 'mean'), w=('pf', lambda x: 0))
O['ppg'] = pts.pf; D['ppg'] = pts.pa
# penalty yards per game (ESPN box: "count-yards"), own and the opponents'
bx = pd.read_parquet(BOX, columns=['game_id', 'team_id', 'totalPenaltiesYards'])
bx = bx[bx.game_id.isin(done)].copy()
bx['pen'] = pd.to_numeric(bx.totalPenaltiesYards.astype(str).str.split('-').str[-1], errors='coerce')
bo = bx.merge(bx[['game_id', 'team_id', 'pen']].rename(columns={'team_id': 'opp', 'pen': 'pen_o'}), on='game_id')
bo = bo[bo.team_id != bo.opp]
O['pen_ypg'] = bo.groupby('team_id').pen.mean(); D['pen_ypg'] = bo.groupby('team_id').pen_o.mean()

GOOD = {'ppg': True, 'ypp': True, 'epa': True, 'rush_epa': True, 'pass_epa': True, 'sr': True, 'third': True, 'expl': True,
        'stuff': False, 'sack_rate': False, 'to_pg': False, 'pen_ypg': False, 'plays': None, 'pass_rate': None}


def ranks(df, k, defense):
    good = GOOD[k]
    if good is None:
        return {}
    ser = df.loc[df.index.isin(F), k].dropna()
    # offense: higher is better unless the stat is a bad one; defense flips it (pen_ypg on defense = opponents' penalties: more is better)
    asc = (good is False) != defense
    if k == 'pen_ypg' and defense:
        asc = False
    return ser.round(5).rank(method='min', ascending=asc).astype(int).to_dict()


RK = {(k, w): ranks(df, k, w == 'def') for k in GOOD for w, df in (('off', O), ('def', D)) if k in df.columns}

# ---------- special teams ----------
gt = pd.concat([s[['game_id', 'home_id', 'away_id']].set_axis(['g', 'a', 'b'], axis=1), s[['game_id', 'away_id', 'home_id']].set_axis(['g', 'a', 'b'], axis=1)])
opp = {(g, a): b for g, a, b in zip(gt.g, gt.a, gt.b)}
ko = d[B('kickoff_play') & d.kick_return_team.notna()].copy()
ko['kick_team'] = [opp.get((g, t)) for g, t in zip(ko.game_id, ko.kick_return_team)]
kr = ko[~B('kickoff_tb').loc[ko.index] & ko.kickoff_return_player_name.notna() & ko.yds_kickoff_return.notna()]
pu = d[B('punt') & d.punt_return_team.notna() & d.yds_punted.notna() & ~B('punt_blocked')].copy()
pu['punt_team'] = [opp.get((g, t)) for g, t in zip(pu.game_id, pu.punt_return_team)]
tb = pu.punt_tb.fillna(False).astype(bool)   # on a touchback cfbfastR puts the 20 yards in yds_punt_return
pu['net'] = pu.yds_punted - pu.yds_punt_return.fillna(0).where(~tb, 0) - 20 * tb.astype(float)
prt = pu[~tb & pu.punt_return_player_name.notna() & pu.yds_punt_return.notna()]
fg = d[B('fg_attempt') & d.fg_team.notna()]
xp = d[B('xp_attempt') & d.pos_team_id.notna()]
fgp = fg.groupby('fg_team').fg_made.apply(lambda x: x.fillna(False).astype(bool).mean()); fga = fg.groupby('fg_team').size()
f40 = fg[fg.yds_fg >= 40].groupby('fg_team').fg_made.apply(lambda x: f"{int(x.fillna(False).astype(bool).sum())}/{len(x)}")
ST = {'fg_pct': (fgp, True), 'xp_pct': (xp.groupby('pos_team_id').xp_made.apply(lambda x: x.fillna(False).astype(bool).mean()), True),
      'punt_net': (pu.groupby('punt_team').net.mean(), True), 'kr_avg': (kr.groupby('kick_return_team').yds_kickoff_return.mean(), True),
      'pr_avg': (prt.groupby('punt_return_team').yds_punt_return.mean(), True),
      'kr_allowed': (kr.groupby('kick_team').yds_kickoff_return.mean(), False), 'pr_allowed': (prt.groupby('punt_team').yds_punt_return.mean(), False)}
STO = {}
for k, (ser, good) in ST.items():
    ser = ser[ser.index.isin(F)].dropna()
    rk = ser.round(4).rank(method='min', ascending=not good).astype(int).to_dict()
    for tm, v in ser.items():
        STO.setdefault(tm, {})[k] = {'v': round(float(v), 4), 'rank': rk[tm]}
for tm in STO:
    if tm in fga: STO[tm]['fga'] = int(fga[tm])
    if tm in f40: STO[tm]['fg40'] = f40[tm]

# ---------- write ----------
teams = {}
for tm in F:
    if tm not in O.index or tm not in D.index:
        continue
    e = {'gp': int(pts.gp.get(tm, 0))}
    for w, df in (('off', O), ('def', D)):
        u = {}
        for k in GOOD:
            if k not in df.columns or pd.isna(df.at[tm, k]) if tm in df.index else True:
                continue
            u[k] = {'v': round(float(df.at[tm, k]), 4)}
            rk = RK.get((k, w), {})
            if tm in rk: u[k]['rank'] = rk[tm]
            if k in ADJ: u[k]['adj_rank'] = AR[(k, 'o' if w == 'off' else 'd')][tm]
        e[w] = u
    e['overall'] = {'off': AR[('epa', 'o')][tm], 'def': AR[('epa', 'd')][tm]}
    if tm in STO: e['st'] = STO[tm]
    teams[name.get(tm, str(tm))] = e

wk = int(s[s.season_type == 'regular'].week.max()) if (s.season_type == 'regular').any() else int(s.week.max())
json.dump({'season': Y, 'updated': datetime.date.today().isoformat(), 'through': str(pd.to_datetime(s.start_date).max().date()),
           'through_week': wk, 'fbs_teams': len(F), 'teams': teams}, open(OUT, 'w'), separators=(',', ':'))
print(len(teams), 'teams written; season', Y)
