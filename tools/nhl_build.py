"""Builds the data for NHL Team Grades (nhl-grades.html), its team profiles and Potential bets (nhl-bets.html).

Usage: python3 -I tools/nhl_build.py RAWDIR SEASON OUTDIR [INJURIES.json]
RAWDIR holds the open fastRhockey files for SEASON and SEASON-1 (nhl_schedule, linescore, team_box, goalie_box, skater_box, scoring).
OUTDIR/odds_now.json (tools/nhl_espn.py now) adds ESPN's probable goalies; OUTDIR/shop.json (tools/nhl_shop.py) adds the best
prices at Aidan's own sportsbooks, the only lines bets are shown, graded and logged at (Dec 17 2026); OUTDIR/rules.json
(tools/nhl_grade_rules.py) says which edges earn a bet grade. Writes OUTDIR/grades.json, profiles.json and bets.json.
Run by .github/workflows/nhl-grades.yml. Aidan, Dec 14 2026: "look into what we did for NBA and do the same for NHL".
"""
import sys, os, json, math
sys.path.insert(0, os.path.dirname(__file__))
import numpy as np, pandas as pd
import nhl_model as M
import nhl_inj as NI

RAW, SEASON, OUT = sys.argv[1], int(sys.argv[2]), sys.argv[3]
INJ = sys.argv[4] if len(sys.argv) > 4 else None
ET = M.ET
f = lambda t, s=SEASON: os.path.join(RAW, f'{t}_{s}.parquet')
DIV = {'Atlantic': ['BOS', 'BUF', 'DET', 'FLA', 'MTL', 'OTT', 'TBL', 'TOR'], 'Metropolitan': ['CAR', 'CBJ', 'NJD', 'NYI', 'NYR', 'PHI', 'PIT', 'WSH'],
       'Central': ['CHI', 'COL', 'DAL', 'MIN', 'NSH', 'STL', 'UTA', 'WPG'], 'Pacific': ['ANA', 'CGY', 'EDM', 'LAK', 'SEA', 'SJS', 'VAN', 'VGK']}
DIVOF = {t: d for d, ts in DIV.items() for t in ts}
CONF = {t: ('East' if d in ('Atlantic', 'Metropolitan') else 'West') for t, d in DIVOF.items()}
FULL = {'ANA': 'Anaheim Ducks', 'BOS': 'Boston Bruins', 'BUF': 'Buffalo Sabres', 'CGY': 'Calgary Flames', 'CAR': 'Carolina Hurricanes',
        'CHI': 'Chicago Blackhawks', 'COL': 'Colorado Avalanche', 'CBJ': 'Columbus Blue Jackets', 'DAL': 'Dallas Stars', 'DET': 'Detroit Red Wings',
        'EDM': 'Edmonton Oilers', 'FLA': 'Florida Panthers', 'LAK': 'Los Angeles Kings', 'MIN': 'Minnesota Wild', 'MTL': 'Montréal Canadiens',
        'NSH': 'Nashville Predators', 'NJD': 'New Jersey Devils', 'NYI': 'New York Islanders', 'NYR': 'New York Rangers', 'OTT': 'Ottawa Senators',
        'PHI': 'Philadelphia Flyers', 'PIT': 'Pittsburgh Penguins', 'SJS': 'San Jose Sharks', 'SEA': 'Seattle Kraken', 'STL': 'St. Louis Blues',
        'TBL': 'Tampa Bay Lightning', 'TOR': 'Toronto Maple Leafs', 'UTA': 'Utah Mammoth', 'VAN': 'Vancouver Canucks', 'VGK': 'Vegas Golden Knights',
        'WSH': 'Washington Capitals', 'WPG': 'Winnipeg Jets'}
SHORT = {t: n.split(' ', 2)[-1] if t in ('NJD', 'NYI', 'NYR', 'TBL', 'LAK', 'SJS', 'STL', 'VGK') else n.split()[-1] for t, n in FULL.items()}
SHORT.update({'TOR': 'Maple Leafs', 'DET': 'Red Wings', 'CBJ': 'Blue Jackets', 'VGK': 'Golden Knights', 'STL': 'Blues', 'TBL': 'Lightning',
              'LAK': 'Kings', 'SJS': 'Sharks', 'NJD': 'Devils', 'NYI': 'Islanders', 'NYR': 'Rangers'})
LOGO = lambda t: f'https://assets.nhle.com/logos/nhl/svg/{t}_light.svg'
TEAMS = sorted(DIVOF); TI = {t: i for i, t in enumerate(TEAMS)}
SEAS = f'{SEASON - 1}{SEASON}'
B2B = 0.35   # goals a team gives up on the second night of a back-to-back (backtest: better in all four seasons; 0.3-0.45 about the same)

# ---------------- ratings ----------------
g = M.load_games(f('nhl_schedule'), f('linescore'), f('team_box'), f('goalie_box'), f('scoring'))
g0 = M.load_games(f('nhl_schedule', SEASON - 1), f('linescore', SEASON - 1), f('team_box', SEASON - 1), f('goalie_box', SEASON - 1), f('scoring', SEASON - 1))
GR, GR0 = M.goalie_rows(f('goalie_box')), M.goalie_rows(f('goalie_box', SEASON - 1))
IJ = NI.Injuries(f('skater_box'), INJ)
g = IJ.past(g)
s = M._sched(f('nhl_schedule'))
B2BF = M.b2b_flags(pd.DataFrame({'gid': s.game_id.astype(int), 'dt': s.dt, 'home': s.home_team_abbr, 'away': s.away_team_abbr}))
g['mh'] = g.mh + B2B * np.array([B2BF.get((i, t), 0) for i, t in zip(g.gid, g.home)])
g['ma'] = g.ma + B2B * np.array([B2BF.get((i, t), 0) for i, t in zip(g.gid, g.away)])
end0 = g0.dt.max() + pd.Timedelta(days=1)
GK0, _ = M.goalie_ratings(GR0, end0)
T0 = sorted(set(g0.home) | set(g0.away))
PRIOR = M.season_prior(M.solve(g0[g0.stype == 'R'], T0, end0, None, {**M.P, 'HALF': 1e9}, GK0), T0, TEAMS)
now = pd.Timestamp.now(tz=ET)
GK, LSV = M.goalie_ratings(GR, now, GK0)
rat = M.solve(g, TEAMS, now, PRIOR, M.P, GK)
GRD = M.grades(rat)
rk = lambda v: {TEAMS[i]: r + 1 for r, i in enumerate(np.argsort(-v))}

# Wk chg: Monday noon to Monday noon, fixed all week (like NBA / CBB)
m1 = (now - pd.Timedelta(days=now.weekday())).normalize() + pd.Timedelta(hours=12)
if m1 > now: m1 -= pd.Timedelta(days=7)
m0 = m1 - pd.Timedelta(days=7)
gw1, gw0 = (M.grades(M.solve(g, TEAMS, m, PRIOR, M.P, M.goalie_ratings(GR, m, GK0)[0])) for m in (m1, m0))
rk1, rk0 = rk(gw1), rk(gw0)

# ---------------- standings (regular season) ----------------
fin = g[g.stype == 'R']
R = {t: dict(w=0, l=0, otl=0, rw=0, row=0, hw=0, hl=0, hot=0, aw=0, al=0, aot=0, seq=[], gf=0, ga=0) for t in TEAMS}
for x in fin.itertuples():
    for me, op, ms, os_, home in ((x.home, x.away, x.hsc, x.asc, True), (x.away, x.home, x.asc, x.hsc, False)):
        r = R[me]; k = 'h' if home else 'a'
        if ms > os_:
            r['w'] += 1; r[k + 'w'] += 1; r['seq'].append('W')
            if not x.ot: r['rw'] += 1
            if not x.so: r['row'] += 1
        elif x.ot: r['otl'] += 1; r[k + 'ot'] += 1; r['seq'].append('O')
        else: r['l'] += 1; r[k + 'l'] += 1; r['seq'].append('L')
        r['gf'] += ms; r['ga'] += os_
for r in R.values(): r['pts'] = 2 * r['w'] + r['otl']; r['gp'] = r['w'] + r['l'] + r['otl']


def strk(seq):
    if not seq: return ''
    n = 1
    while n < len(seq) and seq[-n - 1] == seq[-1]: n += 1
    return f"{'OT' if seq[-1] == 'O' else seq[-1]}{n}"


# ---------------- goalies: who starts ----------------
gnames = GR.groupby('pid').name.last().to_dict()
gteam = GR.sort_values('date').groupby('pid').team.last().to_dict()


def starters(t, n=10):
    """Share of the team's last n starts by each goalie still with the team."""
    d = GR[(GR.team == t) & GR.start].sort_values('date').tail(n)
    sh = d.pid.value_counts(normalize=True)
    return [(pid, float(v)) for pid, v in sh.items() if gteam.get(pid) == t]


def gval(pid): return float(GK.get(pid, 0.0))


ODDS_PATH = os.path.join(OUT, 'odds_now.json')
ODDS = {int(r['gid']): r for r in json.load(open(ODDS_PATH))['rows']} if os.path.exists(ODDS_PATH) else {}
# best prices at his books only (Dec 17 2026). Too old (a run that couldn't reach the books) = no line rather than a stale one.
SHOP_PATH = os.path.join(OUT, 'shop.json')
SHOPF = json.load(open(SHOP_PATH)) if os.path.exists(SHOP_PATH) else {}
if SHOPF and now - pd.Timestamp(SHOPF['at']) > pd.Timedelta(hours=6): print('shop.json is old, no lines this run'); SHOPF = {}
SHOP = {int(r['gid']): r for r in SHOPF.get('rows', [])}
RULES_PATH = os.path.join(OUT, 'rules.json')
RULES = json.load(open(RULES_PATH)).get('rules', []) if os.path.exists(RULES_PATH) else []


def goalie_for(gid, t, side, b2b):
    """(value, who): ESPN's probable starter if listed, else a blend of recent starters (backup more likely on a back-to-back)."""
    pr = ((ODDS.get(gid) or {}).get('prob') or {}).get(side)
    if pr and pr.get('name'):
        k = NI.nkey(pr['name'])
        pid = next((p for p in gnames if gteam.get(p) == t and NI.nkey(gnames[p]) == k), None)
        if pid is not None:
            return gval(pid), dict(n=pr['name'], src=pr.get('st') or 'Probable', v=round(gval(pid) * M.SH, 2), sv=None)
    sh = starters(t)
    if not sh: return 0.0, None
    if b2b and len(sh) > 1:   # second night of a back-to-back: the No. 1 usually sits
        top = sh[0]; rest = sh[1:]; tot = sum(v for _, v in rest) or 1
        sh = [(top[0], 0.35)] + [(p, 0.65 * v / tot) for p, v in rest]
    v = sum(gval(p) * w for p, w in sh)
    p0, w0 = max(sh, key=lambda z: z[1])
    return v, dict(n=gnames.get(p0, ''), src=f'Expected ({round(100 * w0)}% of recent starts)', v=round(gval(p0) * M.SH, 2))


# ---------------- upcoming games ----------------
half_up = lambda v: math.ceil(v * 2 - 1e-9) / 2
nv = lambda a, b: (M.implied(a) / (M.implied(a) + M.implied(b))) if a is not None and b is not None else None
UNITS = 1.0
today_n = {}
up = s[(s.game_type == 'R') & ~s.game_state.isin(['OFF', 'FINAL']) & (s.dt >= now - pd.Timedelta(hours=4)) & (s.dt < now + pd.Timedelta(days=10))].sort_values('dt')
games = []


def proj(x, use_odds=True):
    gid = int(x.game_id); h, a = x.home_team_abbr, x.away_team_abbr
    days = (x.dt.normalize() - now.normalize()).days
    ih, ia = [], []
    mh = ma = 0.0
    for t, L, side in ((h, ih, 'home'), (a, ia, 'away')):
        n = today_n.get(t, 0); today_n[t] = n + 1
        v, who = IJ.upcoming(t, days, n) if days <= 14 else (0.0, [])
        if B2BF.get((gid, t)): v += B2B; who = who + [dict(n='Back-to-back', st='2nd night', p=1.0, g=B2B, pos='')]
        L.extend(who)
        if side == 'home': mh = v
        else: ma = v
    vh, gh = goalie_for(gid, h, 'home', B2BF.get((gid, h)))
    va, ga = goalie_for(gid, a, 'away', B2BF.get((gid, a)))
    lh, la = M.expect(rat, TI, h, a, False, vh, va, mh, ma)
    lh0, la0 = M.expect(rat, TI, h, a)
    return gid, h, a, lh, la, lh0, la0, ih, ia, gh, ga


for x in up.itertuples():
    if x.home_team_abbr not in TI or x.away_team_abbr not in TI: continue
    gid, h, a, lh, la, lh0, la0, ih, ia, gh, ga = proj(x)
    o = SHOP.get(gid) or {}
    tl = o.get('tot')
    pr = M.probs(lh, la, tl if tl is not None else 6.5)
    pr0 = M.probs(lh0, la0)
    mk, bets = None, []
    if o.get('ml_h') is not None and o.get('ml_a') is not None:
        q = o['q']   # home no-vig chance: middle of his books
        mk = dict(ml_h=o['ml_h'], ml_h_bk=o['ml_h_bk'], ml_a=o['ml_a'], ml_a_bk=o['ml_a_bk'], tot=tl,
                  ov=o.get('over'), ov_bk=o.get('over_bk'), un=o.get('under'), un_bk=o.get('under_bk'),
                  q=round(q, 3), edge=round(pr['ph'] - q, 3))
        if tl is not None:
            qo = o['qo']
            mk['qo'] = round(qo, 3); mk['tedge'] = round(pr['over'] - qo, 3)
        for r in RULES:   # only bet types that beat the sportsbooks in the backtest earn a grade
            if not o.get('nb' if r['kind'] == 'ml' else 'nbt'): continue   # only an exchange has it so far: wait for a sportsbook
            if r['kind'] == 'ml':
                for side, e, odds in (('home', pr['ph'] - q, o['ml_h']), ('away', (1 - pr['ph']) - (1 - q), o['ml_a'])):
                    if e >= r['th']:
                        p_ = pr['ph'] if side == 'home' else 1 - pr['ph']
                        bets.append(dict(k='ml', side=side, line=None, odds=odds, bk=o['ml_h_bk' if side == 'home' else 'ml_a_bk'], g='A', edge=round(e, 3), worst=round(M.to_american(p_ - r['th'])), when=r['when']))
            elif tl is not None and r['kind'] in ('tot_over', 'tot_under'):
                side = r['kind'][4:]
                e = (pr['over'] - mk['qo']) if side == 'over' else (pr['under'] - (1 - mk['qo']))
                if e >= r['th']:
                    bets.append(dict(k='total', side=side, line=tl, odds=o[side], bk=o[side + '_bk'], g='A', edge=round(e, 3), worst=None, when=r['when']))
    games.append(dict(id=str(gid), t=x.dt.isoformat(), h=h, a=a, venue=x.venue or '', live=x.game_state in ('LIVE', 'CRIT') or x.dt <= now,   # the open data's game state lags: past puck drop = started
                      xh=round(lh, 2), xa=round(la, 2), ph=round(pr['ph'], 3), tot=round(lh + la + pr['tie'], 2), tie=round(pr['tie'], 3),
                      over=round(pr['over'], 3), tl=tl if tl is not None else 6.5, pl_h=round(pr['h_m15'], 3), pl_a=round(pr['a_m15'], 3),
                      ph0=round(pr0['ph'], 3), fair_h=round(M.to_american(pr['ph'])), fair_a=round(M.to_american(1 - pr['ph'])),
                      gh=gh, ga=ga, ih=ih, ia=ia, mk=mk, bets=bets))

# ---------------- graded bet log (units only; u = units TO WIN, Aidan, Dec 22 2026: win = +u, loss = minus the risk) ----------------
BL_PATH = os.path.join(OUT, 'bets.json')
BL = json.load(open(BL_PATH)) if os.path.exists(BL_PATH) else []
have = {(b['gid'], b['k']) for b in BL}
for gm in games:
    if gm['live']: continue
    for b in gm['bets']:
        if (gm['id'], b['k']) not in have:
            BL.append(dict(gid=gm['id'], k=b['k'], t=gm['t'], h=gm['h'], a=gm['a'], side=b['side'], line=b['line'], odds=b['odds'], bk=b['bk'], g=b['g'],
                           u=UNITS, edge=b['edge'], logged=now.isoformat(), close=b['odds'] if b['k'] == 'ml' else b['line'], close_odds=b['odds']))
fin_by = {str(x.gid): x for x in fin.itertuples()}
for b in BL:
    gm = next((x for x in games if x['id'] == b['gid']), None)
    if gm and gm.get('mk') and not gm['live']:   # closing number = last seen before puck drop
        if b['k'] == 'ml': b['close'] = gm['mk']['ml_h'] if b['side'] == 'home' else gm['mk']['ml_a']
        else: b['close'] = gm['mk']['tot']; b['close_odds'] = gm['mk']['ov'] if b['side'] == 'over' else gm['mk']['un']
    if 'res' in b or b['gid'] not in fin_by: continue
    x = fin_by[b['gid']]
    if b['k'] == 'ml': v = (x.hsc - x.asc) * (1 if b['side'] == 'home' else -1)
    else: v = (x.hsc + x.asc - b['line']) * (1 if b['side'] == 'over' else -1)
    b['res'] = 'W' if v > 0 else 'L' if v < 0 else 'P'
    b['score'] = f'{int(x.asc)}-{int(x.hsc)}{" OT" if x.ot and not x.so else " SO" if x.so else ""}'
for b in BL:   # worked out from the result every run, so older bets follow the same sizing
    if b.get('res'):
        o = b['odds'] or -110; b['risk'] = round(b['u'] * (-o / 100 if o < 0 else 100 / o), 3)
        b['pl'] = b['u'] if b['res'] == 'W' else -b['risk'] if b['res'] == 'L' else 0.0
json.dump(BL, open(BL_PATH, 'w'), indent=0, separators=(',', ':'))

# ---------------- team table ----------------
tb = pd.read_parquet(f('team_box')); tb['team_abbrev'] = tb.team_abbrev.replace({'ARI': 'UTA'})
tb = tb[tb.game_id.isin(fin.gid)]
gf_r = rat['lg'] + rat['O']; ga_r = rat['lg'] - rat['D']
orank = {TEAMS[i]: r + 1 for r, i in enumerate(np.argsort(-gf_r))}
drank = {TEAMS[i]: r + 1 for r, i in enumerate(np.argsort(ga_r))}
grk = rk(GRD)
teams_out = []
for t in sorted(TEAMS, key=lambda t: -GRD[TI[t]]):
    i, r = TI[t], R[t]
    sh = starters(t)
    g1 = sh[0][0] if sh else None
    seq10 = r['seq'][-10:]
    teams_out.append(dict(r=grk[t], t=t, n=FULL[t], sn=SHORT[t], c=CONF[t], dv=DIVOF[t], lg=LOGO(t),
                          w=r['w'], l=r['l'], otl=r['otl'], pts=r['pts'], gp=r['gp'], rw=r['rw'], row=r['row'],
                          hr=f"{r['hw']}-{r['hl']}-{r['hot']}", ar=f"{r['aw']}-{r['al']}-{r['aot']}",
                          l10=f"{seq10.count('W')}-{seq10.count('L')}-{seq10.count('O')}", st=strk(r['seq']),
                          g=round(float(GRD[i]), 1), o=round(float(gf_r[i]), 2), d=round(float(ga_r[i]), 2), orank=orank[t], drank=drank[t],
                          gd=round((r['gf'] - r['ga']) / max(1, r['gp']), 2),
                          wk=round(float(gw1[i] - gw0[i]), 1), wkr=rk0[t] - rk1[t],
                          g1=dict(n=gnames.get(g1, ''), v=round(gval(g1) * M.SH, 2), sh=round(sh[0][1], 2)) if g1 else None))

meta = dict(asof=now.strftime('%Y-%m-%d'), updated=now.strftime('%a %b %-d, %-I:%M %p ET'), games=int(len(fin)),
            hca=round(rat['h'], 3), lg=round(rat['lg'], 2), sh=M.SH, lsv=round(LSV, 4), ot=M.OT_SHARE, b2b=B2B, ks=NI.KS,
            wk_from=m0.strftime('%Y-%m-%d'), wk_to=m1.strftime('%Y-%m-%d'), season=f'{SEASON - 1}-{str(SEASON % 100).zfill(2)}', params=M.P,
            rules=RULES, odds_updated=SHOPF.get('updated', ''), books=SHOPF.get('books', []),
            inj=dict(src='ESPN injury report' if IJ.report is not None else 'missed last game', updated=(IJ.report or {}).get('updated', '')))
for k_, fn in (('bt', 'backtest.json'), ('grading', 'rules.json')):
    try: meta[k_] = json.load(open(os.path.join(OUT, fn)))
    except Exception: meta[k_] = None
json.dump(dict(m=meta, g=teams_out, up=games), open(f'{OUT}/grades.json', 'w'), separators=(',', ':'))

# ---------------- inputs for the playoff sim (tools/nhl_sim.py) ----------------
today_n = {}
left = s[(s.game_type == 'R') & ~s.game_state.isin(['OFF', 'FINAL'])].sort_values('dt')
LEFT, TIMES, n7 = [], [], 0
for x in left.itertuples():
    gid, h, a, lh, la, lh0, la0, *_ = proj(x)
    LEFT.append([h, a, round(lh - lh0, 3), round(la - la0, 3)]); TIMES.append(x.dt.isoformat())
    if x.dt < now + pd.Timedelta(days=7): n7 += 1
order = [TI[t['t']] for t in teams_out]
json.dump(dict(O=[float(rat['O'][i]) for i in order], D=[float(rat['D'][i]) for i in order], lg=rat['lg'], h=rat['h'], left=LEFT, times=TIMES, n7=n7),
          open(f'{OUT}/_sim_in.json', 'w'), separators=(',', ':'))

# ---------------- team profiles ----------------
for c in ['goals', 'shots_on_goal', 'pim', 'hits', 'blocked_shots', 'giveaways', 'takeaways', 'power_play_goals', 'faceoff_win_pctg', 'saves', 'goals_against']:
    tb[c] = pd.to_numeric(tb[c], errors='coerce').fillna(0)
opp = tb[['game_id', 'team_abbrev', 'shots_on_goal', 'power_play_goals', 'hits']].rename(columns=lambda c: c if c == 'game_id' else 'o_' + c)
tb = tb.merge(opp, on='game_id'); tb = tb[tb.team_abbrev != tb.o_team_abbrev]
agg = tb.groupby('team_abbrev').agg('sum', numeric_only=True); gp = tb.groupby('team_abbrev').size()
ST = pd.DataFrame({'gf': agg.goals / gp, 'ga': agg.goals_against / gp, 'sf': agg.shots_on_goal / gp, 'sa': agg.o_shots_on_goal / gp,
                   'shp': 100 * agg.goals / agg.shots_on_goal, 'svp': 100 * agg.saves / agg.o_shots_on_goal,
                   'ssh': 100 * agg.shots_on_goal / (agg.shots_on_goal + agg.o_shots_on_goal), 'ppg': agg.power_play_goals / gp,
                   'oppg': agg.o_power_play_goals / gp, 'fo': 100 * tb.groupby('team_abbrev').faceoff_win_pctg.mean(),
                   'hits': agg.hits / gp, 'blk': agg.blocked_shots / gp, 'tk': agg.takeaways / gp, 'gv': agg.giveaways / gp, 'pim': agg.pim / gp})
LOWER = {'ga', 'sa', 'oppg', 'gv', 'pim'}
SRK = {c: ST[c].rank(ascending=c in LOWER, method='min').astype(int) for c in ST.columns}

# model's pre-game numbers for each finished game (ratings frozen that morning; goalies who actually started)
pre = {}
for d, day in fin.groupby('date'):
    asof = pd.Timestamp(d).tz_localize(ET)
    gk = M.goalie_ratings(GR, asof, GK0)[0]
    r_ = M.solve(g, TEAMS, asof, PRIOR, M.P, gk)
    for x in day.itertuples():
        lh, la = M.expect(r_, TI, x.home, x.away, False, gk.get(x.hgk, 0.0), gk.get(x.agk, 0.0), x.mh, x.ma)
        pre[x.gid] = (lh, la, M.probs(lh, la)['ph'])

# skaters and goalies
S = IJ.S
sk = pd.read_parquet(f('skater_box')); sk['team'] = sk.team_abbrev.replace({'ARI': 'UTA'})
for c in ['goals', 'assists', 'points', 'plus_minus', 'shots_on_goal', 'hits', 'blocked_shots', 'power_play_goals']:
    sk[c] = pd.to_numeric(sk[c], errors='coerce').fillna(0)
sk = sk.merge(S[['gid', 'player_id', 'min']].rename(columns={'gid': 'game_id'}), on=['game_id', 'player_id'], how='inner')
last_team = S.sort_values('date').groupby('player_id').team.last().to_dict()
regv = {t: {pid: (v, em, pl) for pid, nm, v, pos, pl, em in L} for t, L in IJ.now.items()}


def roster(t):
    x = sk[(sk.team == t) & (sk.player_id.map(last_team) == t)]
    if x.empty: return dict(players=[], goalies=[], best=None)
    ngames = (fin.home.eq(t) | fin.away.eq(t)).sum()
    last_gid = S[S.team == t].sort_values('date').gid.iloc[-1]
    rows = []
    for pid, p in x.groupby('player_id'):
        n = len(p); pos = str(p.position.iloc[-1] or '')
        v = regv.get(t, {}).get(pid, (None, None, None))[0]
        rows.append(dict(id=str(pid), n=p.player_name.iloc[-1], pos=pos, j=str(p.sweater_number.iloc[-1] or ''), gp=n,
                         g=int(p.goals.sum()), a=int(p.assists.sum()), p=int(p.points.sum()), pm=int(p.plus_minus.sum()),
                         sog=int(p.shots_on_goal.sum()), ppg=int(p.power_play_goals.sum()), toi=round(p['min'].mean(), 1),
                         hits=int(p.hits.sum()), blk=int(p.blocked_shots.sum()),
                         hs=f'https://assets.nhle.com/mugs/nhl/{SEAS}/{t}/{pid}.png', last=bool(last_gid in set(p.game_id)),
                         v=None if v is None else round(v, 2)))
    rows.sort(key=lambda r: -r['toi'] * r['gp'])
    rows = [r for r in rows if r['gp'] >= 3 or r['toi'] >= 12][:22]
    best = max(rows, key=lambda r: (r['v'] or 0) * min(1, r['gp'] / max(1, ngames * .6)) + r['p'] / 1000, default=None)
    gl = []
    d = GR[GR.team == t]
    for pid, q in d.groupby('pid'):
        if gteam.get(pid) != t: continue
        sa, ga = q.sa.sum(), q.ga.sum()
        gl.append(dict(id=str(pid), n=q.name.iloc[-1], gp=int((q.sa > 0).sum()), gs=int(q.start.sum()), sv=round(1 - ga / max(1, sa), 3),
                       gsax=round(float(sa * (1 - LSV) - ga), 1), v=round(gval(pid) * M.SH, 2),
                       hs=f'https://assets.nhle.com/mugs/nhl/{SEAS}/{t}/{pid}.png'))
    gl = [z for z in gl if z['gp'] > 0]
    gl.sort(key=lambda z: -z['gs'])
    return dict(players=rows, goalies=gl, best=best['id'] if best else None, games=int(ngames))


prof = {}
for t in TEAMS:
    res = []
    for x in fin[(fin.home == t) | (fin.away == t)].itertuples():
        home = x.home == t; op = x.away if home else x.home
        ms, os_ = (x.hsc, x.asc) if home else (x.asc, x.hsc)
        pp = pre.get(x.gid)
        res.append(dict(d=x.dt.strftime('%Y-%m-%d'), o=op, h=bool(home), s=f'{int(ms)}-{int(os_)}', r='W' if ms > os_ else ('OTL' if x.ot else 'L'),
                        x=' SO' if x.so else ' OT' if x.ot else '', p=None if pp is None else round(pp[2] if home else 1 - pp[2], 3),
                        xg=None if pp is None else [round(pp[0] if home else pp[1], 2), round(pp[1] if home else pp[0], 2)]))
    nxt = []
    for x in s[(s.game_type == 'R') & ~s.game_state.isin(['OFF', 'FINAL']) & ((s.home_team_abbr == t) | (s.away_team_abbr == t))].sort_values('dt').head(8).itertuples():
        home = x.home_team_abbr == t; op = x.away_team_abbr if home else x.home_team_abbr
        gm = next((z for z in games if z['id'] == str(x.game_id)), None)
        if gm: ph, xs = gm['ph'], (gm['xh'], gm['xa'])
        else:
            lh, la = M.expect(rat, TI, x.home_team_abbr, x.away_team_abbr); ph, xs = M.probs(lh, la)['ph'], (lh, la)
        nxt.append(dict(t=x.dt.isoformat(), o=op, h=bool(home), p=round(ph if home else 1 - ph, 3),
                        xg=[round(xs[0] if home else xs[1], 2), round(xs[1] if home else xs[0], 2)]))
    sos = np.mean([GRD[TI[r['o']]] for r in res]) if res else None
    left = s[(s.game_type == 'R') & ~s.game_state.isin(['OFF', 'FINAL']) & ((s.home_team_abbr == t) | (s.away_team_abbr == t))]
    sos_l = np.mean([GRD[TI[x.away_team_abbr if x.home_team_abbr == t else x.home_team_abbr]] for x in left.itertuples()]) if len(left) else None
    injl = []
    if IJ.report is not None:
        rv = {NI.nkey(nm): v for pid, nm, v, pos, pl, em in IJ.now.get(t, [])}
        for r in IJ.report['rows']:
            if r.get('team') != t: continue
            v = rv.get(NI.nkey(r.get('name', '')))
            injl.append(dict(n=r.get('name', ''), st=r.get('status', ''), ret=r.get('ret', ''), what=r.get('what', ''), note=r.get('note', ''),
                             g=None if v is None else round(v, 2)))
        injl.sort(key=lambda z: -(z['g'] or 0))
    ex = sum(1 for r in res if r['p'] is not None and ((r['r'] == 'W') - r['p']) > 0)
    prof[t] = dict(stats={c: [round(float(ST.loc[t, c]), 2), int(SRK[c][t])] for c in ST.columns} if t in ST.index else {},
                   res=res, next=nxt, rot=roster(t), inj=injl,
                   sos=[None if sos is None else round(float(sos), 1), None if sos_l is None else round(float(sos_l), 1)],
                   vs_model=round(sum(((r['r'] == 'W') - r['p']) for r in res if r['p'] is not None), 1))
json.dump(dict(updated=meta['updated'], prof=prof), open(f'{OUT}/profiles.json', 'w'), separators=(',', ':'))
print(f"NHL grades: {len(teams_out)} teams, {len(games)} upcoming games, home ice {meta['hca']} goals, top {teams_out[0]['t']} {teams_out[0]['g']} -> {OUT}")
