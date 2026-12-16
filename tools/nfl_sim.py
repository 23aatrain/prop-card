"""2026 NFL Playoff Simulator page (nfl-sim.html) from the NFL Team Grades model.

Usage: python3 -I tools/nfl_sim.py GAMES.csv nfl-data nfl-sim.html [N_SIMS]

GAMES.csv = nflverse games file (https://raw.githubusercontent.com/nflverse/nfldata/master/data/games.csv),
downloaded fresh so finished games count. nfl-data = the folder with grades.csv, hfa.csv, bets.csv, totals.csv.
Run by tools/nfl_auto.py after every NFL grades refresh, like tools/cfp_sim.py is for the CFP Simulator.

Win chances: model margin turned into a win chance as the NFL board does moneylines, P = Phi(margin / 11.1).
This week's games use the weekly model's own number (bets.csv); later weeks use the grade gap plus the home
team's home edge (hfa.csv), nothing at neutral sites. Totals: this week's from totals.csv, later games from the
over/under model's scoring ratings (same update rule as nfl_weekly.py), with no weather, QB or injury terms.
Simulates the rest of the regular season, the tiebreakers and the playoffs N_SIMS times (default 20,000),
plus a "favorites win" bracket run 200,000 times.
"""
import sys, collections, datetime, html
import numpy as np, pandas as pd
from math import erf, sqrt

GPATH, ND, OUT = sys.argv[1:4]
N = int(sys.argv[4]) if len(sys.argv) > 4 else 20000
SIG = 11.1
rng = np.random.default_rng(2026)
Phi = lambda x: 0.5 * (1 + erf(x / sqrt(2)))
pwin = lambda m: Phi(m / SIG)
FR = {'STL': 'LA', 'SD': 'LAC', 'OAK': 'LV', 'LAR': 'LA', 'JAC': 'JAX', 'ARZ': 'ARI', 'BLT': 'BAL', 'CLV': 'CLE', 'HST': 'HOU', 'SL': 'LA'}
DIV = {'AFC East': ['BUF', 'MIA', 'NE', 'NYJ'], 'AFC North': ['BAL', 'CIN', 'CLE', 'PIT'], 'AFC South': ['HOU', 'IND', 'JAX', 'TEN'],
       'AFC West': ['DEN', 'KC', 'LV', 'LAC'], 'NFC East': ['DAL', 'NYG', 'PHI', 'WAS'], 'NFC North': ['CHI', 'DET', 'GB', 'MIN'],
       'NFC South': ['ATL', 'CAR', 'NO', 'TB'], 'NFC West': ['ARI', 'LA', 'SF', 'SEA']}
NAME = {'ARI': 'Cardinals', 'ATL': 'Falcons', 'BAL': 'Ravens', 'BUF': 'Bills', 'CAR': 'Panthers', 'CHI': 'Bears', 'CIN': 'Bengals', 'CLE': 'Browns',
        'DAL': 'Cowboys', 'DEN': 'Broncos', 'DET': 'Lions', 'GB': 'Packers', 'HOU': 'Texans', 'IND': 'Colts', 'JAX': 'Jaguars', 'KC': 'Chiefs',
        'LA': 'Rams', 'LAC': 'Chargers', 'LV': 'Raiders', 'MIA': 'Dolphins', 'MIN': 'Vikings', 'NE': 'Patriots', 'NO': 'Saints', 'NYG': 'Giants',
        'NYJ': 'Jets', 'PHI': 'Eagles', 'PIT': 'Steelers', 'SEA': 'Seahawks', 'SF': '49ers', 'TB': 'Buccaneers', 'TEN': 'Titans', 'WAS': 'Commanders'}
TEAMS = sorted(NAME); TI = {t: i for i, t in enumerate(TEAMS)}; T = len(TEAMS)
DIVOF = np.array([[d for d, ts in DIV.items() if t in ts][0] for t in TEAMS])
CONF = np.array([d[:3] for d in DIVOF])

# ---- inputs ----
GR = pd.read_csv(f'{ND}/grades.csv').set_index('team').grade.to_dict()
HE = pd.read_csv(f'{ND}/hfa.csv').set_index('team').home_edge.to_dict()
BETS = pd.read_csv(f'{ND}/bets.csv'); TOT = pd.read_csv(f'{ND}/totals.csv')
WMARG = {r.matchup: r.model_home for r in BETS.itertuples()}
# QBs coming back (Dec 5 2026, Aidan): grade change for later weeks when a team's regular QB is out, from tools/nfl_returns.py
import os
RET = pd.read_csv(f'{ND}/returns.csv') if os.path.exists(f'{ND}/returns.csv') else pd.DataFrame(columns=['team', 'week', 'grade_change'])
RETP = pd.read_csv(f'{ND}/returns_players.csv') if os.path.exists(f'{ND}/returns_players.csv') else pd.DataFrame()
DQ = {(r.team, int(r.week)): float(r.grade_change) for r in RET.itertuples()}
DQMAX = {t: int(x.week.max()) for t, x in RET.groupby('team')}
def grw(t, wk=None):   # team grade in a given week (later weeks include its regular QB's chance to be back)
    if wk is None: return GR[t]
    return GR[t] + DQ.get((t, min(wk, DQMAX.get(t, wk))), 0.)
PO_WK = {'wc': 19, 'div': 20, 'conf': 21, 'sb': 22}   # playoff rounds as weeks   # "AWAY @ HOME" -> projected home margin
WTOT = {r.matchup: r.model_total for r in TOT.itertuples()}
g = pd.read_csv(GPATH, low_memory=False)
for c in ('home_team', 'away_team'): g[c] = g[c].replace(FR)
SEASON = int(g.season.max())

def scoring_ratings():   # same rule as nfl_weekly.py: 4% of each miss, 40% back to average each season, league level 1%
    gg = g[g.season >= 2013]; off = collections.defaultdict(float); de = collections.defaultdict(float); mu = 45.; ls = None
    for x in gg.itertuples():
        if x.season != ls:
            for t in list(off): off[t] *= .6; de[t] *= .6
            ls = x.season
        if pd.notna(x.home_score) and pd.notna(x.away_score):
            ph = mu / 2 + off[x.home_team] - de[x.away_team]; pa = mu / 2 + off[x.away_team] - de[x.home_team]
            eh = x.home_score - ph; ea = x.away_score - pa
            off[x.home_team] += .04 * eh; de[x.away_team] -= .04 * eh; off[x.away_team] += .04 * ea; de[x.home_team] -= .04 * ea; mu += .01 * (eh + ea)
    return off, de, mu
OFF, DEF, MU = scoring_ratings()
def proj_total(h, a, key=None):
    if key in WTOT and pd.notna(WTOT[key]): return float(WTOT[key])
    return MU + OFF[h] + OFF[a] - DEF[h] - DEF[a]
def margin(h, a, neutral, key=None, wk=None):
    if key in WMARG and pd.notna(WMARG[key]): return float(WMARG[key])
    return grw(h, wk) - grw(a, wk) + (0 if neutral else HE.get(h, 1.5))

s = g[(g.season == SEASON) & (g.game_type == 'REG')].sort_values(['week', 'gameday', 'gametime'])
done = s[s.result.notna()]; left = s[s.result.isna()]
GH = np.array([TI[t] for t in s.home_team]); GA = np.array([TI[t] for t in s.away_team]); NG = len(s)
FIXED = np.where(s.result.isna(), np.nan, np.sign(s.result.fillna(0)) * .5 + .5)   # home result: 1 win, .5 tie, 0 loss
LEFTI = np.where(s.result.isna())[0]
LG = []
for r in left.itertuples():
    key = f'{r.away_team} @ {r.home_team}'; neu = r.location == 'Neutral'
    m = margin(r.home_team, r.away_team, neu, key, int(r.week))
    LG.append(dict(week=int(r.week), date=r.gameday, h=r.home_team, a=r.away_team, neutral=neu, m=m, p=pwin(m), tot=proj_total(r.home_team, r.away_team, key)))
P = np.array([x['p'] for x in LG]); CW = int(left.week.min()) if len(left) else 18
SAMED = DIVOF[GH] == DIVOF[GA]; SAMEC = CONF[GH] == CONF[GA]

# ---- tiebreakers ----
class Season:
    def __init__(s_, res):
        s_.res = res; w = np.zeros(T); n = np.zeros(T)
        np.add.at(w, GH, res); np.add.at(w, GA, 1 - res); np.add.at(n, GH, 1); np.add.at(n, GA, 1)
        s_.w = w; s_.n = n; s_.pct = w / n; s_._c = {}
    def rec(s_, t, mask):   # (wins, games) for team t in games where mask
        mh = mask & (GH == t); ma = mask & (GA == t)
        return s_.res[mh].sum() + (1 - s_.res[ma]).sum(), mh.sum() + ma.sum()
    def pct_in(s_, t, mask):
        w, n = s_.rec(t, mask); return w / n if n else None
    def opps(s_, t):
        if ('o', t) not in s_._c: s_._c[('o', t)] = set(GA[GH == t]) | set(GH[GA == t])
        return s_._c[('o', t)]
    def sov(s_, t):
        beat = list(GA[(GH == t) & (s_.res == 1)]) + list(GH[(GA == t) & (s_.res == 0)])
        return s_.w[beat].sum() / s_.n[beat].sum() if beat else 0
    def sos(s_, t):
        op = list(GA[GH == t]) + list(GH[GA == t]); return s_.w[op].sum() / s_.n[op].sum()
    def among(s_, t, S):
        m = (np.isin(GH, S) & np.isin(GA, S)); return s_.pct_in(t, m)

def _best(vals):
    v = [x for x in vals.values() if x is not None]
    if not v or len(v) < len(vals): return None
    mx = max(v); return [t for t, x in vals.items() if abs(x - mx) < 1e-9]

def pick_best(S, se, kind):
    """The team that comes out on top of tied group S. kind: 'div' or 'wc'."""
    S = list(S)
    while len(S) > 1:
        steps = []
        if kind == 'div' or len(S) == 2:
            steps.append(lambda t: se.among(t, S))
        else:   # wild card, 3+: head-to-head only for a sweep
            def sweep(t):
                beat_all = all(se.among(t, [t, u]) == 1 for u in S if u != t)
                lost_all = all(se.among(t, [t, u]) == 0 for u in S if u != t)
                return 1 if beat_all else (0 if lost_all else .5)
            steps.append(sweep)
        if kind == 'div': steps.append(lambda t: se.pct_in(t, SAMED & ((GH == t) | (GA == t))))
        def common(t):
            com = set.intersection(*[se.opps(u) for u in S]) - set(S)
            if kind == 'wc' and len(com) < 4: return 0
            m = np.isin(GH, list(com)) | np.isin(GA, list(com)); return se.pct_in(t, m) or 0
        cf = lambda t: se.pct_in(t, SAMEC & ((GH == t) | (GA == t)))
        steps += [common, cf] if kind == 'div' else [cf, common]
        steps += [se.sov, se.sos]
        new = None
        for f in steps:
            b = _best({t: f(t) for t in S})
            if b is not None and len(b) < len(S): new = b; break
        if new is None: return S[rng.integers(len(S))]   # points-based steps not modeled: coin flip
        S = new   # restart from step 1 with the teams still tied
    return S[0]

def order(group, se, kind):
    out = []; rem = list(group)
    while rem:
        top = max(se.pct[t] for t in rem); tied = [t for t in rem if abs(se.pct[t] - top) < 1e-9]
        b = tied[0] if len(tied) == 1 else pick_best(tied, se, kind)
        out.append(b); rem.remove(b)
    return out

def seed(se):
    seeds = {}
    for cf in ('AFC', 'NFC'):
        divo = {d: order([TI[t] for t in ts], se, 'div') for d, ts in DIV.items() if d.startswith(cf)}
        winners = order([o[0] for o in divo.values()], se, 'wc')
        rest = [t for o in divo.values() for t in o[1:]]; wc = []
        while len(wc) < 3:
            top = max(se.pct[t] for t in rest); tied = [t for t in rest if abs(se.pct[t] - top) < 1e-9]
            if len(tied) > 1:   # only the best team from each division stays in
                tied = [min([t for t in tied if DIVOF[t] == d], key=lambda t: divo[d].index(t)) for d in sorted({DIVOF[t] for t in tied})]
            b = tied[0] if len(tied) == 1 else pick_best(tied, se, 'wc')
            wc.append(b); rest.remove(b)
        seeds[cf] = winners + wc
    return seeds

def pm(h, a, neutral=False, wk=None): return grw(TEAMS[h], wk) - grw(TEAMS[a], wk) + (0 if neutral else HE.get(TEAMS[h], 1.5))
def pg(h, a, neutral=False, wk=None): return pwin(pm(h, a, neutral, wk))
def playoffs(seeds, chalk=False, rr=None, path=None):
    rr = rr or rng.random
    def play(h, a, neu=False, wk=None):
        w = h if ((pg(h, a, neu, wk) >= .5) if chalk else (rr() < pg(h, a, neu, wk))) else a
        if path is not None: path.append(w)
        return w
    reach = collections.defaultdict(set); champs = {}
    for cf, sd in seeds.items():
        rank = {t: i for i, t in enumerate(sd)}
        reach['div'].add(sd[0]); alive = [sd[0]] + [play(sd[i], sd[7 - i], False, PO_WK['wc']) for i in (1, 2, 3)]
        for t in alive: reach['div'].add(t)
        alive.sort(key=rank.get); d1 = play(alive[0], alive[3], False, PO_WK['div']); d2 = play(alive[1], alive[2], False, PO_WK['div'])
        reach['conf'] |= {d1, d2}; h, a = sorted([d1, d2], key=rank.get); champs[cf] = play(h, a, False, PO_WK['conf']); reach['sb'].add(champs[cf])
    a, n = champs['AFC'], champs['NFC']
    return reach, play(a, n, True, PO_WK['sb'])

# ---- regular season + playoffs, N times ----
R = rng.random((N, len(LG))) < P
SEEDC = {'AFC': collections.Counter(), 'NFC': collections.Counter()}   # how often each exact 1-7 seeding comes up
ST = {k: np.zeros((N, T), bool) for k in ('div', 'po', 'one', 'rdiv', 'conf', 'sb', 'ch')}; WINS = np.zeros((N, T))
for i in range(N):
    res = FIXED.copy(); res[LEFTI] = R[i]; se = Season(res); WINS[i] = se.w
    sd = seed(se)
    for cf, x in sd.items():
        SEEDC[cf][tuple(x)] += 1
        ST['one'][i, x[0]] = 1; ST['po'][i, x] = 1; ST['div'][i, x[:4]] = 1
    reach, ch = playoffs(sd)
    ST['rdiv'][i, list(reach['div'])] = 1; ST['conf'][i, list(reach['conf'])] = 1; ST['sb'][i, list(reach['sb'])] = 1; ST['ch'][i, ch] = 1
M = {k: v.mean(0) for k, v in ST.items()}; PW = WINS.mean(0)
# projected bracket: each conference's most common exact seeding in the simulation, then the most common playoff result from it
CHALK = {}; SEEDF = {}
for cf in ('AFC', 'NFC'):
    tup, c = SEEDC[cf].most_common(1)[0]; CHALK[cf] = list(tup); SEEDF[cf] = c / N
NB = 200000; BR = {k: collections.Counter() for k in ('div', 'conf', 'sb', 'ch')}; PATHC = collections.Counter()
U = rng.random((NB, 13));
for i in range(NB):
    it = iter(U[i]); pth = []; reach, ch = playoffs(CHALK, rr=lambda: next(it), path=pth)
    for k in ('div', 'conf', 'sb'):
        for t in reach[k]: BR[k][t] += 1
    BR['ch'][ch] += 1; PATHC[tuple(pth)] += 1
MPATH, MPC = PATHC.most_common(1)[0]; MPF = MPC / NB   # game winners in order: AFC wc x3, div x2, conf; NFC same; Super Bowl
WIN = {'AFC': iter(MPATH[0:6]), 'NFC': iter(MPATH[6:12])}

# ---- page ----
e = html.escape
lg = lambda t: f'<img class="lg" src="logos/nfl/{t}.png" alt="" loading="lazy">'
nm = lambda t: f'{lg(t)}<span class="nm">{NAME[t]}</span>'
def half(x): return round(x * 2) / 2
def spread(h, a, m):
    if abs(m) < .25: return 'Pick'
    fav = h if m > 0 else a; v = half(abs(m)); v = v if v else .5
    return f'{fav} &minus;{v:g}'
def spread_cell(h, a, m):   # table cell: team lines up on the left, number on the right
    s = spread(h, a, m)
    return s if s == 'Pick' else '<span class="spx"><span>{}</span><span>{}</span></span>'.format(*s.split(' '))
def tot(x): return f'{half(x):g}'
def pc(x, sm=False):
    x *= 100
    if x == 0: return '0%' if not sm else '0.0%'
    if x == 100: return '100%' if not sm else '100.0%'
    if sm: return '&lt;0.1%' if x < .1 else ('&gt;99.9%' if x > 99.9 else f'{x:.1f}%')
    return '&lt;1%' if x < 1 else ('&gt;99%' if x > 99 else f'{x:.0f}%')
def rec(t):
    w = l = ti = 0
    for r in done.itertuples():
        if t not in (r.home_team, r.away_team): continue
        if r.result == 0: ti += 1
        elif (r.result > 0) == (r.home_team == t): w += 1
        else: l += 1
    return f'{w}-{l}' + (f'-{ti}' if ti else '')
REC = {t: rec(t) for t in TEAMS}
def bar(v, txt): return f'<span class="bar" style="--v:{min(100, v * 100):.1f}"></span><span class="v">{txt}</span>'

def gm(label, h, a, sh, sa, neutral=False, bye=False, wk=None, win=None):
    if bye: return f'<div class="gm bye"><div class="gl">Bye</div><div class="tm w"><span class="sd">1</span>{lg(TEAMS[h])}<span class="nm">{NAME[TEAMS[h]]}</span><span class="pc">bye</span></div></div>'
    p = pg(h, a, neutral, wk); H, A = TEAMS[h], TEAMS[a]; m = pm(h, a, neutral, wk)
    row = lambda t, sdn, q, w: f'<div class="tm{" w" if w else ""}"><span class="sd">{sdn}</span>{lg(t)}<span class="nm">{NAME[t]}</span><span class="pc">{q * 100:.0f}%</span></div>'
    hw = (p >= .5) if win is None else (win == h)
    return (f'<div class="gm"><div class="gl">{label}</div>{row(H, sh, p, hw)}{row(A, sa, 1 - p, not hw)}'
            f'<div class="ln">{spread(H, A, m)} · O/U {tot(proj_total(H, A))}</div></div>')

def conf_bracket(cf):
    sd = CHALK[cf]; rank = {t: i for i, t in enumerate(sd)}; sn = lambda t: rank[t] + 1; W = WIN[cf]
    c1 = [gm('', sd[0], None, 1, 0, bye=True)]; alive = [sd[0]]
    for i in (1, 2, 3):
        h, a = sd[i], sd[7 - i]; w = next(W); c1.append(gm(f'Wild card · at {NAME[TEAMS[h]]}', h, a, i + 1, 8 - i, wk=PO_WK['wc'], win=w)); alive.append(w)
    alive.sort(key=rank.get); c2 = []; nxt = []
    for h, a in ((alive[0], alive[3]), (alive[1], alive[2])):
        w = next(W); c2.append(gm(f'Divisional · at {NAME[TEAMS[h]]}', h, a, sn(h), sn(a), wk=PO_WK['div'], win=w)); nxt.append(w)
    h, a = sorted(nxt, key=rank.get)
    win = next(W); c3 = [gm(f'{cf} Championship · at {NAME[TEAMS[h]]}', h, a, sn(h), sn(a), wk=PO_WK['conf'], win=win)]
    return (f'<div class="conf"><div class="ch">{cf} <span class="sf">this seeding: {100 * SEEDF[cf]:.1f}% of runs</span></div><div class="bk"><div class="col">{"".join(c1)}</div><div class="col">{"".join(c2)}</div>'
            f'<div class="col">{"".join(c3)}</div></div></div>'), win, sn(win)

ba, wa, sa = conf_bracket('AFC'); bn, wn, sn_ = conf_bracket('NFC')
def roman(x):
    out = ''
    for v, r in ((50, 'L'), (40, 'XL'), (10, 'X'), (9, 'IX'), (5, 'V'), (4, 'IV'), (1, 'I')):
        while x >= v: out += r; x -= v
    return out
champ = MPATH[12]
sb = gm(f'Super Bowl {roman(SEASON - 1965)} · neutral site', wa, wn, sa, sn_, neutral=True, wk=PO_WK['sb'], win=champ)
bracket = (f'<div class="bkwrap">{ba}{bn}<div class="sbx">{sb}<div class="champ">Projected champion<br><b>{NAME[TEAMS[champ]]}</b> · wins it all '
           f'{100 * BR["ch"][champ] / NB:.1f}%<br><span class="sf">this exact playoff result: {100 * MPF:.2f}% of runs</span></div></div></div>')

# Column layouts (Dec 15 2026, Aidan: uniform columns). Fixed widths, so tables of the same kind line up with each other.
def tbl(kind, widths, head, body):
    cg = ''.join(f'<col style="width:{w}%">' for w in widths)
    return f'<div class="tw"><table class="fx {kind}"><colgroup>{cg}</colgroup><thead><tr>{head}</tr></thead><tbody>{body}</tbody></table></div>'
th = lambda *xs: ''.join(f'<th class="n">{x[1:]}</th>' if x.startswith('>') else f'<th>{x}</th>' for x in xs)
pc1 = lambda x: pc(x, True)
rows = []
for cf in ('AFC', 'NFC'):
    for i, t in enumerate(CHALK[cf]):
        d = 'bye' if i == 0 else f'{100 * BR["div"][t] / NB:.1f}%'
        rows.append(f'<tr><td>{nm(TEAMS[t])}</td><td>{cf}</td><td class="n">{i + 1}</td><td class="n">{GR[TEAMS[t]]:.1f}</td>'
                    + ''.join(f'<td class="n">{bar(v, txt)}</td>' for v, txt in ((BR['div'][t] / NB if i else 1, d),
                      (BR['conf'][t] / NB, f'{100 * BR["conf"][t] / NB:.1f}%'), (BR['sb'][t] / NB, f'{100 * BR["sb"][t] / NB:.1f}%'),
                      (BR['ch'][t] / NB, f'{100 * BR["ch"][t] / NB:.1f}%'))) + '</tr>')
run_tbl = tbl('run', (18, 7, 7, 8, 15, 15, 15, 15), th('Team', 'Conf.', '>Seed', '>Grade', '>Divisional', '>Conf. game', '>Super Bowl', '>Champion'), ''.join(rows))

def full(cf):
    ts = sorted([i for i in range(T) if CONF[i] == cf], key=lambda i: (-M['po'][i], -M['ch'][i], -PW[i]))
    r = ''.join(f'<tr><td>{nm(TEAMS[i])}</td><td class="n">{REC[TEAMS[i]]}</td><td class="n">{PW[i]:.1f}</td><td class="n">{GR[TEAMS[i]]:.1f}</td>'
                f'<td class="n">{pc1(M["div"][i])}</td><td class="n">{bar(M["po"][i], pc(M["po"][i], True))}</td><td class="n">{pc1(M["one"][i])}</td>'
                f'<td class="n">{pc(M["rdiv"][i], True)}</td><td class="n">{pc(M["conf"][i], True)}</td><td class="n">{pc(M["sb"][i], True)}</td>'
                f'<td class="n b">{pc(M["ch"][i], True)}</td></tr>' for i in ts)
    return (f'<section><h2>Full simulation: {cf}</h2>' + tbl('full', (14, 8, 7.5, 7.5, 8, 15, 8.5, 8.5, 7.5, 7.5, 8), th('Team', '>Record', '>Proj. W', '>Grade', '>Win div.',
            '>Playoffs', '>No. 1 seed', '>Divisional', '>Conf. gm', '>Super B.', '>Champ'), r))

divs = ''
for d, ts in DIV.items():
    ii = sorted([TI[t] for t in ts], key=lambda i: (-M['div'][i], -PW[i]))
    divs += tbl('dv', (40, 20, 20, 20), th(d, '>Record', '>Proj. W', '>Win div.'),
                ''.join(f'<tr><td>{nm(TEAMS[i])}</td><td class="n">{REC[TEAMS[i]]}</td><td class="n">{PW[i]:.1f}</td><td class="n b">{pc1(M["div"][i])}</td></tr>' for i in ii))

mx = lambda x: f'<span class="mx"><span class="t">{lg(x["a"])}{x["a"]}</span><span class="at">{"vs" if x["neutral"] else "at"}</span><span class="t">{lg(x["h"])}{x["h"]}</span></span>'
fmtd = lambda d: datetime.date.fromisoformat(d).strftime('%a %b ') + str(datetime.date.fromisoformat(d).day)
# swing: how much each team's playoff chance moves between a home win and an away win (blank when one side wins too rarely to measure)
PO = ST['po'].astype(float); big = []
for j, x in enumerate(LG):
    hw = R[:, j]; nh = hw.sum(); x['sw'] = []
    if nh < 300 or N - nh < 300: continue
    sw = np.abs(PO[hw].mean(0) - PO[~hw].mean(0)) * 100
    x['sw'] = [(TEAMS[t], sw[t]) for t in np.argsort(-sw)[:2]]; big.append((sw.sum(), x))
big.sort(key=lambda b: -b[0])
# both game tables use the same columns
GW = (10, 17, 12, 8, 11, 8, 17, 17)
def game_row(first, x):
    w = [f'<span class="sw"><span>{NAME[t]}</span><span class="v">{v:.0f} pts</span></span>' if v >= 2.5 else '<span class="dash">&ndash;</span>' for t, v in x['sw']]   # under 2.5 points is mostly simulation noise
    w += ['<span class="dash">&ndash;</span>'] * (2 - len(w))
    return (f'<tr><td>{first}</td><td>{mx(x)}</td><td><b>{NAME[x["h"] if x["p"] >= .5 else x["a"]]}</b></td><td class="n">{max(x["p"], 1 - x["p"]) * 100:.0f}%</td>'
            f'<td>{spread_cell(x["h"], x["a"], x["m"])}</td><td class="n">{tot(x["tot"])}</td><td>{w[0]}</td><td>{w[1]}</td></tr>')
gh = lambda a: th(a, 'Game', 'Pick', '>Chance', 'Spread', '>Total', 'Biggest swing', '2nd swing')
picks = tbl('gmt', GW, gh('Day'), ''.join(game_row(fmtd(x['date']), x) for x in LG if x['week'] == CW))
bigr = tbl('gmt', GW, gh('Week'), ''.join(game_row(f'Week {x["week"]}', x) for _, x in big[:12]))

# QBs coming back: each later week's chance the regular QB is back, and what it's worth to the team's grade
def ret_table():
    if RETP.empty: return '<p class="note">Every team is starting its regular QB this week, so nothing changes in later weeks.</p>'
    wks = [w for w in range(CW + 1, 23) if f'wk{w}' in RETP.columns]
    lab = lambda w: {19: 'WC', 20: 'Div.', 21: 'Conf.', 22: 'SB'}.get(w, f'Wk {w}')
    sv = lambda r, c: '' if pd.isna(getattr(r, c, '')) else str(getattr(r, c, ''))
    gone = [r for r in RETP.itertuples() if sv(r, 'status') in ('Released', 'Out for season')]
    back = [r for r in RETP.itertuples() if sv(r, 'status') not in ('Released', 'Out for season')]
    def stat(r):
        top = sv(r, 'status') + (f' · {sv(r, "injury")}' if sv(r, 'injury') else '')
        sub = f'{int(r.games_missed)} missed' + (f' · earliest {lab(int(float(sv(r, "earliest"))))}' if sv(r, 'earliest') else '')
        return f'{e(top)}<span class="sub">{e(sub)}</span>'
    pct = lambda v: '<span class="dash">&ndash;</span>' if v == 0 else f'{v * 100:.0f}%'
    body = ''.join(f'<tr><td>{nm(r.team)}</td><td>{e(str(r.qb))}</td><td>{stat(r)}</td><td>{e(str(r.starter_now))}</td><td class="n b">{r.value_if_back:+.1f}</td>'
                   + ''.join(f'<td class="n">{pct(getattr(r, f"wk{w}"))}</td>' for w in wks) + '</tr>' for r in back)
    pw = round(36 / max(len(wks), 1), 2)
    out = tbl('qb', (12, 14, 18, 13, 7) + (pw,) * len(wks), th('Team', 'Regular QB', 'Status', 'Starting now', '>Grade', *['>' + lab(w) for w in wks]), body) if back else ''
    if gone:
        out += ('<p class="sub2"><b>Not coming back:</b> ' + '; '.join(f'{e(str(r.qb))} ({NAME[r.team]}, {"released" if r.status == "Released" else "out for the season"}, {e(str(r.starter_now))} starting)' for r in gone) + '.</p>')
    return out

# nfelo posts its new ratings a day or so after the last game of a week; until then the grades are the ones from before that week's games
GWK = int(BETS.week.max()) if len(BETS) else CW
LAG = (f'<p class="lag">Records and results are final through Week {CW - 1}. Team grades are still the ones from before Week {GWK} games; the Week {CW} picks below use them plus home edge. They update on their own once nfelo posts its new ratings.</p>' if GWK < CW else '')

from zoneinfo import ZoneInfo
now = datetime.datetime.now(ZoneInfo('America/New_York'))
upd = now.strftime('%b. ') + str(now.day)
page = open(__file__.replace('nfl_sim.py', 'nfl_sim_template.html')).read()
for k, v in {'{{WEEK}}': str(CW), '{{UPDATED}}': upd, '{{LEFT}}': str(len(LG)), '{{BRACKET}}': bracket, '{{RUNTABLE}}': run_tbl, '{{NB}}': f'{NB:,}',
             '{{AFC}}': full('AFC'), '{{NFC}}': full('NFC'), '{{N}}': f'{N:,}', '{{DIVS}}': divs, '{{PICKS}}': picks, '{{BIG}}': bigr, '{{SEASON}}': str(SEASON), '{{RETURNS}}': ret_table(), '{{LAG}}': LAG}.items():
    page = page.replace(k, v)
open(OUT, 'w').write(page)
print(f'nfl-sim: week {CW}, {len(LG)} games left, {N} sims; champion favorite {NAME[TEAMS[int(M["ch"].argmax())]]} {M["ch"].max() * 100:.1f}%')
