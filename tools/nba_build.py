"""Builds the data for NBA Team Grades (nba-grades.html) and its team profiles.

Usage: python3 -I tools/nba_build.py TEAM_BOX_THIS.parquet TEAM_BOX_LAST.parquet SCHEDULE_THIS.parquet PLAYER_BOX_THIS.parquet OUTDIR

Files come from the open hoopR dataset (https://github.com/sportsdataverse/hoopR-nba-data), refreshed from ESPN every day.
Writes OUTDIR/grades.json (grades, upcoming games with model lines) and OUTDIR/profiles.json (season stats and ranks,
results with the model's pre-game line, upcoming games, rotation and best player). Run by .github/workflows/nba-grades.yml.
"""
import sys, os, json, math, datetime as dt
sys.path.insert(0, __import__('os').path.dirname(__file__))
import numpy as np, pandas as pd
import nba_model as M
import nba_inj as NI
txt = lambda v: '' if v is None or v != v else str(v)   # missing text comes through as NaN

TB, TB0, SCH, PB, OUT = sys.argv[1:6]
INJ = sys.argv[6] if len(sys.argv) > 6 else None   # nba-data/injuries/latest.json (tools/nba_injuries.py)
ET = 'America/New_York'
SIG = M.SIG
Phi = lambda x: 0.5 * (1 + math.erf(x / math.sqrt(2)))
DIV = {'Atlantic': ['BOS', 'BKN', 'NY', 'PHI', 'TOR'], 'Central': ['CHI', 'CLE', 'DET', 'IND', 'MIL'],
       'Southeast': ['ATL', 'CHA', 'MIA', 'ORL', 'WSH'], 'Northwest': ['DEN', 'MIN', 'OKC', 'POR', 'UTAH'],
       'Pacific': ['GS', 'LAC', 'LAL', 'PHX', 'SAC'], 'Southwest': ['DAL', 'HOU', 'MEM', 'NO', 'SA']}
DIVOF = {t: d for d, ts in DIV.items() for t in ts}
CONF = {t: ('East' if d in ('Atlantic', 'Central', 'Southeast') else 'West') for t, d in DIVOF.items()}

g = M.load_games(TB); g0 = M.load_games(TB0)
# Injuries (Dec 14 2026): ratings are fit on full-strength results (missing regulars valued with NBA 2K ratings)
IJ = NI.Injuries(PB, INJ)
g = IJ.past(g)
# back-to-backs (Dec 14 2026): the second night of a back-to-back counts as M.B2B points missing, in the fit and in upcoming lines
_sb = pd.read_parquet(SCH)
B2BF = M.b2b_flags(pd.DataFrame({'gid': _sb.id.astype(int), 'dt': pd.to_datetime(_sb.date, utc=True), 'home': _sb.home_abbreviation, 'away': _sb.away_abbreviation}))
g['ah'] = g.ah + M.B2B * np.array([B2BF.get((i, t), 0) for i, t in zip(g.gid, g.home)])
g['aa'] = g.aa + M.B2B * np.array([B2BF.get((i, t), 0) for i, t in zip(g.gid, g.away)])
ODDS_PATH = os.path.join(OUT, 'odds_now.json')
ODDS = {r['gid']: r for r in json.load(open(ODDS_PATH))['rows']} if os.path.exists(ODDS_PATH) else {}
TEAMS = sorted(DIVOF); TI = {t: i for i, t in enumerate(TEAMS)}
T0 = sorted(set(g0.home) | set(g0.away))
prev = M.solve(g0[g0.stype == 2], T0, g0.dt.max() + pd.Timedelta(days=1), None, {**M.P, 'HALF': 1e9})
PRIOR = M.season_prior(prev, T0, TEAMS)
now = pd.Timestamp.now(tz=ET)
rat = M.solve(g, TEAMS, now, PRIOR)
GR = M.grades(rat)

# names / logos from the schedule
s = pd.read_parquet(SCH)
s['dt'] = pd.to_datetime(s.date, utc=True).dt.tz_convert(ET)
NAME, SHORT, LOGO, COLOR = {}, {}, {}, {}
for side in ('home', 'away'):
    for r in s[[f'{side}_abbreviation', f'{side}_display_name', f'{side}_short_display_name', f'{side}_logo', f'{side}_color']].drop_duplicates().itertuples(index=False):
        NAME[r[0]], SHORT[r[0]], LOGO[r[0]], COLOR[r[0]] = r[1], r[2], r[3], r[4]
counts = lambda x: x.type_abbreviation != 'CC'   # the NBA Cup final doesn't count in the standings

# Wk chg: grades at noon ET on the latest Monday vs the Monday before (fixed all week, like the CBB column).
m1 = (now - pd.Timedelta(days=now.weekday())).normalize() + pd.Timedelta(hours=12)
if m1 > now: m1 -= pd.Timedelta(days=7)
m0 = m1 - pd.Timedelta(days=7)
g1, g0w = M.grades(M.solve(g, TEAMS, m1, PRIOR)), M.grades(M.solve(g, TEAMS, m0, PRIOR))
rk = lambda v: {TEAMS[i]: r + 1 for r, i in enumerate(np.argsort(-v))}
rk1, rk0 = rk(g1), rk(g0w)

# records from finished regular-season games
fin = s[s.status_type_completed & (s.season_type == 2)].copy()
fin['hs'], fin['aws'] = fin.home_score.astype(float), fin.away_score.astype(float)
def records():
    R = {t: dict(w=0, l=0, hw=0, hl=0, aw=0, al=0, cw=0, cl=0, dw=0, dl=0, seq=[], pf=0, pa=0) for t in TEAMS}
    for x in fin.sort_values('dt').itertuples():
        if x.type_abbreviation == 'CC': continue
        for me, op, ms, os_, home in ((x.home_abbreviation, x.away_abbreviation, x.hs, x.aws, True),
                                       (x.away_abbreviation, x.home_abbreviation, x.aws, x.hs, False)):
            if me not in R: continue
            r = R[me]; win = ms > os_
            r['w' if win else 'l'] += 1; r[('h' if home else 'a') + ('w' if win else 'l')] += 1
            if CONF.get(op) == CONF[me]: r['cw' if win else 'cl'] += 1
            if DIVOF.get(op) == DIVOF[me]: r['dw' if win else 'dl'] += 1
            r['seq'].append('W' if win else 'L'); r['pf'] += ms; r['pa'] += os_
    return R
R = records()
def strk(seq):
    if not seq: return ''
    n = 1
    while n < len(seq) and seq[-n - 1] == seq[-1]: n += 1
    return f'{seq[-1]}{n}'

ortg = rat['lg'] + rat['O']; drtg = rat['lg'] - rat['D']; pace = rat['lgp'] + rat['Pace']
orank = {TEAMS[i]: r + 1 for r, i in enumerate(np.argsort(-ortg))}
drank = {TEAMS[i]: r + 1 for r, i in enumerate(np.argsort(drtg))}
prank = {TEAMS[i]: r + 1 for r, i in enumerate(np.argsort(-pace))}
grk = rk(GR)
teams_out = []
for t in sorted(TEAMS, key=lambda t: -GR[TI[t]]):
    i, r = TI[t], R[t]
    teams_out.append(dict(r=grk[t], t=t, n=NAME.get(t, t), sn=SHORT.get(t, t), c=CONF[t], dv=DIVOF[t], lg=LOGO.get(t, ''), col=COLOR.get(t, ''),
                          w=r['w'], l=r['l'], hr=f"{r['hw']}-{r['hl']}", ar=f"{r['aw']}-{r['al']}", cr=f"{r['cw']}-{r['cl']}",
                          l10='-'.join(map(str, (r['seq'][-10:].count('W'), r['seq'][-10:].count('L')))), st=strk(r['seq']),
                          g=round(float(GR[i]), 1), o=round(float(ortg[i]), 1), d=round(float(drtg[i]), 1), p=round(float(pace[i]), 1),
                          orank=orank[t], drank=drank[t], prank=prank[t],
                          pd=round((r['pf'] - r['pa']) / max(1, r['w'] + r['l']), 1),
                          wk=round(float(g1[i] - g0w[i]), 1), wkr=rk0[t] - rk1[t]))

# expected missing players for every game left (ESPN injury report, or who sat out last game if the report isn't there)
ADJ = {}
_nth = {}
_today = now.strftime('%Y-%m-%d')
for x in s[~s.status_type_completed].sort_values('dt').itertuples():
    days = (x.dt.normalize() - now.normalize()).days
    out = []
    for t in (x.home_abbreviation, x.away_abbreviation):
        k = _nth.get(t, 0); _nth[t] = k + 1
        v, who = IJ.upcoming(t, days, k, _today) if days <= 14 else (0.0, [])
        if B2BF.get((int(x.id), t)): v += M.B2B; who = who + [dict(n='Back-to-back', st='2nd night', p=1.0, pts=M.B2B, ovr=None)]
        out.append((v, who))
    ADJ[str(x.id)] = out

def line(h, a, neutral, r=rat, gid=None):
    m, tot, poss = M.predict(r, TI, h, a, neutral)
    if gid in ADJ: m -= ADJ[gid][0][0] - ADJ[gid][1][0]
    return round(m, 1), round(tot, 1), Phi(m / SIG)

# ---- grades for potential bets (Dec 14 2026), from the backtest against DraftKings' opening lines 2023-24 to this season ----
# Rebuilt Dec 16 2026 with only what's known before tip (players out of the team's last game): Spread A, model 6+ off the opener, 210-152
# (58.0%; the first version said 62.3%); Total A, 9+ off, 158-102 (60.8%, but 46-45 since 2025-26); Under B, 4+ under, 282-219 (56.3%).
# Smaller edges and overs under 9 didn't beat -110. Against closing lines none of it won: the edge is in betting early.
GR_RULES = dict(spread_a=6.0, total_a=9.0, under_b=4.0)
# How far past the opener a bet is still worth it. Win rate at the opener -> at this much worse: Spread A 58.0% -> 56.8%, Total A 60.8% ->
# 59.5%, Under B (4 to 9 under) 55.1% -> 54.0% (a full point worse it's 52.8%, about break-even).
SLIP = dict(spread_a=1.0, total_a=1.0, under_b=0.5)
UNITS = {'A': 1.0, 'B': 0.5}

def grade_game(gid, m, tot):
    o = ODDS.get(gid)
    if not o or o.get('sp_now') is None: return dict(mk=None, bets=[])
    sp, tl = o['sp_now'], o.get('tot_now')
    mk = dict(book=o.get('book', ''), sp=sp, tot=tl, oh=o.get('sp_odds_h'), oa=o.get('sp_odds_a'), ov=o.get('over_odds'), un=o.get('under_odds'),
              sp_open=o.get('sp_open'), tot_open=o.get('tot_open'))
    bets = []
    e = m + sp                     # model home margin minus the market's, now (shown on the page)
    if tl is not None: mk['tedge'] = round(tot - tl, 1)
    # Dec 16 2026 (Aidan): graded off the OPENER, where the record comes from, and only while the line is within SLIP of it.
    so, to = o.get('sp_open'), o.get('tot_open')
    if so is not None:
        eo = m + so; s = 1 if eo > 0 else -1                           # s: +1 home side, -1 road side
        if abs(eo) >= GR_RULES['spread_a'] and s * (sp - so) >= -SLIP['spread_a']:
            bets.append(dict(k='spread', side='home' if s > 0 else 'away', line=s * sp, odds=mk['oh' if s > 0 else 'oa'], g='A', edge=round(abs(eo), 1), open=s * so, worst=s * so - SLIP['spread_a']))
    if to is not None and tl is not None:
        eo = tot - to; s = 1 if eo > 0 else -1; r = 'total_a' if abs(eo) >= GR_RULES['total_a'] else 'under_b' if eo <= -GR_RULES['under_b'] else None
        if r and s * (tl - to) <= SLIP[r]:
            bets.append(dict(k='total', side='over' if s > 0 else 'under', line=tl, odds=mk['ov' if s > 0 else 'un'], g='A' if r == 'total_a' else 'B', edge=round(abs(eo), 1), open=to, worst=to + s * SLIP[r]))
    mk['edge'] = round(e, 1)
    return dict(mk=mk, bets=bets)

# upcoming games (next 10 days) with model lines
up = s[(~s.status_type_completed) & (s.dt >= now - pd.Timedelta(hours=4)) & (s.dt < now + pd.Timedelta(days=10))].sort_values('dt')
games = []
for x in up.itertuples():
    h, a = x.home_abbreviation, x.away_abbreviation
    if h not in TI or a not in TI: continue
    neu = bool(x.neutral_site)
    m, tot, ph = line(h, a, neu, gid=str(x.id))
    full_m = line(h, a, neu)[0]
    adj = ADJ.get(str(x.id), ((0, []), (0, [])))
    games.append(dict(id=str(x.id), t=x.dt.isoformat(), h=h, a=a, neu=neu, note=x.notes_headline or '', venue=x.venue_full_name or '',
                      sp=m, sp0=full_m, tot=tot, ph=round(ph, 3), live=x.status_type_state == 'in', st=x.status_type_short_detail or '',
                      ih=adj[0][1], ia=adj[1][1], **grade_game(str(x.id), m, tot)))

# ---- graded bet log (nba-data/bets.json): a bet is logged at the line when it first earns a grade; the last line seen before
# tip is kept as the close (CLV); results graded from final scores. Units only: u = units TO WIN (Aidan, Dec 22 2026: size paper bets
# to win 1 unit, not to risk 1), so a win is +u and a loss is minus what it took to win u at the price.
BL_PATH = os.path.join(OUT, 'bets.json')
BL = json.load(open(BL_PATH)) if os.path.exists(BL_PATH) else []
# never keep or log a bet from after tip-off (Dec 16 2026: a 10:32 PM run logged two 7 PM games; the schedule file lags, so 'live' can't be trusted)
BL = [b for b in BL if pd.Timestamp(b['logged']) < pd.Timestamp(b['t'])]
have = {(b['gid'], b['k']) for b in BL}
for gm in games:
    if gm['live'] or pd.Timestamp(gm['t']) <= now: continue
    for b in gm.get('bets', []):
        if (gm['id'], b['k']) not in have:
            BL.append(dict(gid=gm['id'], k=b['k'], t=gm['t'], h=gm['h'], a=gm['a'], side=b['side'], line=b['line'], odds=b['odds'], g=b['g'],
                           u=UNITS[b['g']], edge=b['edge'], open=b['open'], model=gm['sp'] if b['k'] == 'spread' else gm['tot'], logged=now.isoformat(), close=b['line']))
for b in BL:   # closing line = last line seen before tip
    gm = next((x for x in games if x['id'] == b['gid']), None)
    if gm and gm.get('mk') and not gm['live'] and pd.Timestamp(gm['t']) > now:
        b['close'] = (gm['mk']['sp'] if b['side'] == 'home' else -gm['mk']['sp']) if b['k'] == 'spread' else gm['mk']['tot']
    if 'res' in b: continue
    f = fin[fin.id.astype(str) == b['gid']]
    if not len(f): continue
    hs_, as_ = float(f.hs.iloc[0]), float(f.aws.iloc[0])
    if b['k'] == 'spread': v = (hs_ - as_ if b['side'] == 'home' else as_ - hs_) + b['line']
    else: v = (hs_ + as_ - b['line']) * (1 if b['side'] == 'over' else -1)
    b['res'] = 'W' if v > 0 else 'L' if v < 0 else 'P'
    b['score'] = f'{int(as_)}-{int(hs_)}'
for b in BL:   # worked out from the result every run, so older bets follow the same sizing
    if b.get('res'):
        o = b['odds'] or -110; b['risk'] = round(b['u'] * (-o / 100 if o < 0 else 100 / o), 3)
        b['pl'] = b['u'] if b['res'] == 'W' else -b['risk'] if b['res'] == 'L' else 0.0
json.dump(BL, open(BL_PATH, 'w'), indent=0, separators=(',', ':'))

# backtest summary from tools/nba_backtest.py, if present
try: BT = json.load(open(f'{OUT}/backtest.json'))
except Exception: BT = None

meta = dict(asof=now.strftime('%Y-%m-%d'), updated=now.strftime('%a %b %-d, %-I:%M %p ET'), games=int((g.stype == 2).sum()),
            hca=round(float(rat['h'] * rat['lgp'] / 100), 2), lg=round(float(rat['lg']), 1), lgp=round(float(rat['lgp']), 1), sig=SIG,
            wk_from=m0.strftime('%Y-%m-%d'), wk_to=m1.strftime('%Y-%m-%d'), season=f"{now.year if now.month >= 10 else now.year - 1}-{str((now.year + 1 if now.month >= 10 else now.year) % 100).zfill(2)}",
            params=M.P, bt=BT, b2b=M.B2B, rules=GR_RULES, odds_updated=json.load(open(ODDS_PATH)).get('updated', '') if os.path.exists(ODDS_PATH) else '', inj=dict(src='ESPN injury report' if IJ.report is not None else 'sat out last game', updated=(IJ.report or {}).get('updated', ''),
                                        k2=NI.K.K2, r2=NI.K.R2))
json.dump(dict(m=meta, g=teams_out, up=games), open(f'{OUT}/grades.json', 'w'), separators=(',', ':'))

# ---------------- team profiles ----------------
tb = pd.read_parquet(TB); tb = tb[tb.season_type == 2].copy()
num = lambda c: pd.to_numeric(tb[c], errors='coerce').fillna(0)
for c in ['field_goals_made', 'field_goals_attempted', 'three_point_field_goals_made', 'three_point_field_goals_attempted', 'free_throws_made',
          'free_throws_attempted', 'offensive_rebounds', 'defensive_rebounds', 'total_rebounds', 'assists', 'steals', 'blocks', 'total_turnovers',
          'team_score', 'opponent_team_score', 'points_in_paint', 'fast_break_points', 'turnover_points']:
    tb[c] = num(c)
opp = tb[['game_id', 'team_abbreviation', 'field_goals_made', 'field_goals_attempted', 'three_point_field_goals_made', 'three_point_field_goals_attempted',
          'total_rebounds', 'offensive_rebounds', 'total_turnovers', 'free_throws_attempted', 'points_in_paint']].rename(columns=lambda c: c if c == 'game_id' else 'o_' + c)
tb = tb.merge(opp, on='game_id'); tb = tb[tb.team_abbreviation != tb.o_team_abbreviation]
agg = tb.groupby('team_abbreviation').agg('sum', numeric_only=True); gp = tb.groupby('team_abbreviation').size()
ST = pd.DataFrame({
    'ppg': agg.team_score / gp, 'opp': agg.opponent_team_score / gp,
    'fg': 100 * agg.field_goals_made / agg.field_goals_attempted,
    'efg': 100 * (agg.field_goals_made + .5 * agg.three_point_field_goals_made) / agg.field_goals_attempted,
    'tp': 100 * agg.three_point_field_goals_made / agg.three_point_field_goals_attempted, 'tpa': agg.three_point_field_goals_attempted / gp,
    'ft': 100 * agg.free_throws_made / agg.free_throws_attempted, 'fta': agg.free_throws_attempted / gp,
    'reb': agg.total_rebounds / gp, 'orb': 100 * agg.offensive_rebounds / (agg.offensive_rebounds + agg.o_total_rebounds - agg.o_offensive_rebounds),
    'ast': agg.assists / gp, 'tov': agg.total_turnovers / gp, 'stl': agg.steals / gp, 'blk': agg.blocks / gp,
    'pip': agg.points_in_paint / gp, 'fbp': agg.fast_break_points / gp,
    'ofg': 100 * agg.o_field_goals_made / agg.o_field_goals_attempted,
    'oefg': 100 * (agg.o_field_goals_made + .5 * agg.o_three_point_field_goals_made) / agg.o_field_goals_attempted,
    'otp': 100 * agg.o_three_point_field_goals_made / agg.o_three_point_field_goals_attempted,
    'oreb': agg.o_total_rebounds / gp, 'otov': agg.o_total_turnovers / gp, 'opip': agg.o_points_in_paint / gp})
LOWER = {'opp', 'tov', 'ofg', 'oefg', 'otp', 'oreb', 'opip'}   # lower is better
SRK = {c: ST[c].rank(ascending=c in LOWER, method='min').astype(int) for c in ST.columns}

# model's pre-game line for every finished game (ratings frozen the morning of the game)
# pre-game lines use what was knowable then: regulars who also sat out the team's previous game (no injury report history yet)
PREV = {}
_gd = dict(zip(g.gid, g.dt.dt.strftime('%Y-%m-%d')))
for r in IJ.ab.itertuples():
    d_ = _gd.get(r.gid)
    if d_: PREV[(r.gid, r.team)] = sum(IJ.val(a, em, gsv, r.team, d_)[0] for a, em, gsv in r.ids_prev)
pre = {}
for d, day in fin.groupby(fin.dt.dt.date):
    r = M.solve(g, TEAMS, pd.Timestamp(d).tz_localize(ET), PRIOR)
    for x in day.itertuples():
        if x.home_abbreviation in TI and x.away_abbreviation in TI:
            pre[str(x.id)] = M.predict(r, TI, x.home_abbreviation, x.away_abbreviation, bool(x.neutral_site))[0] - (PREV.get((int(x.id), x.home_abbreviation), 0) - PREV.get((int(x.id), x.away_abbreviation), 0)) \
                - M.B2B * (B2BF.get((int(x.id), x.home_abbreviation), 0) - B2BF.get((int(x.id), x.away_abbreviation), 0))

# players
pb = pd.read_parquet(PB); pb = pb[pb.season_type == 2].copy()
pb['dt'] = pd.to_datetime(pb.game_date_time, utc=True).dt.tz_convert(ET)
for c in ['minutes', 'points', 'rebounds', 'assists', 'steals', 'blocks', 'turnovers', 'field_goals_made', 'field_goals_attempted',
          'three_point_field_goals_made', 'three_point_field_goals_attempted', 'free_throws_made', 'free_throws_attempted', 'offensive_rebounds',
          'defensive_rebounds', 'fouls', 'plus_minus']:
    pb[c] = pd.to_numeric(pb[c], errors='coerce').fillna(0)
played = pb[pb.minutes > 0].copy()
# Hollinger game score per game: the "best player" measure
played['gs'] = (played.points + .4 * played.field_goals_made - .7 * played.field_goals_attempted - .4 * (played.free_throws_attempted - played.free_throws_made)
                + .7 * played.offensive_rebounds + .3 * played.defensive_rebounds + played.steals + .7 * played.assists + .7 * played.blocks
                - .4 * played.fouls - played.turnovers)

def rotation(t):
    tg = pb[pb.team_abbreviation == t]
    if tg.empty: return dict(players=[], best=None, out=[])
    last_gid = tg.sort_values('dt').game_id.iloc[-1]
    ngames = tg.game_id.nunique()
    p = played[played.team_abbreviation == t]
    # players who left the team (traded) show only if they're still on it: keep those whose latest game is the team's latest 15
    recent_ids = set(tg.sort_values('dt').game_id.drop_duplicates().iloc[-15:])
    rows = []
    for aid, x in p.groupby('athlete_id'):
        if not set(x.game_id) & recent_ids and tg[tg.athlete_id == aid].game_id.isin(recent_ids).sum() == 0: continue
        last = tg[(tg.athlete_id == aid)].sort_values('dt').iloc[-1]
        n = len(x)
        rows.append(dict(id=str(aid), n=x.athlete_display_name.iloc[-1], pos=txt(x.athlete_position_abbreviation.iloc[-1]), j=txt(x.athlete_jersey.iloc[-1]),
                         hs=txt(x.athlete_headshot_href.iloc[-1]), gp=n, gs=int(x.starter.fillna(False).astype(bool).sum()),
                         l5s=int(x.sort_values('dt').tail(5).starter.fillna(False).astype(bool).sum()),   # starts in his own last 5 games (injured starters stay starters)
                         mpg=round(x.minutes.mean(), 1), ppg=round(x.points.mean(), 1), rpg=round(x.rebounds.mean(), 1), apg=round(x.assists.mean(), 1),
                         spg=round(x.steals.mean(), 1), bpg=round(x.blocks.mean(), 1),
                         fg=round(100 * x.field_goals_made.sum() / max(1, x.field_goals_attempted.sum()), 1),
                         tp=round(100 * x.three_point_field_goals_made.sum() / max(1, x.three_point_field_goals_attempted.sum()), 1),
                         pm=round(x.plus_minus.mean(), 1), gsc=round(x.gs.mean(), 1),
                         last=bool(last.game_id == last_gid and float(last.minutes or 0) > 0),
                         dnp=(last.reason or '') if last.game_id == last_gid and not float(last.minutes or 0) > 0 else ''))
    rows.sort(key=lambda r: -r['mpg'] * r['gp'])
    rows = [r for r in rows if r['gp'] >= 3 or r['mpg'] >= 15][:13]
    # starting five: most starts in the last 5 games, then minutes
    st = sorted(rows, key=lambda r: (-r['l5s'], -r['gs'], -r['mpg']))[:5]
    sid = {r['id'] for r in st}
    for r in rows: r['st'] = r['id'] in sid
    rows.sort(key=lambda r: (not r['st'], -r['mpg']))
    reg = [r for r in rows if r['gp'] >= max(3, ngames * 0.4)]
    best = max(reg or rows, key=lambda r: r['gsc'] * min(1, r['gp'] / max(1, ngames * .6))) if rows else None
    out = [dict(n=r['n'], why=r['dnp']) for r in rows if not r['last'] and r['mpg'] >= 15 and r['gp'] >= 3]
    return dict(players=rows, best=best['id'] if best else None, out=out, games=int(ngames))

# share of the regulars' Game Score missing from the team's last game: the number the Injury watch paper test uses (tools/nba_v2.py)
try:
    import nba_v2; MISS = nba_v2.missing_now(PB)
except Exception as e: print('no missing Game Score:', e); MISS = {}

prof = {}
for t in TEAMS:
    i = TI[t]
    res = []
    for x in fin[(fin.home_abbreviation == t) | (fin.away_abbreviation == t)].sort_values('dt').itertuples():
        home = x.home_abbreviation == t
        op = x.away_abbreviation if home else x.home_abbreviation
        ms, os_ = (x.hs, x.aws) if home else (x.aws, x.hs)
        ml = pre.get(str(x.id)); ml = None if ml is None else round(ml if home else -ml, 1)
        res.append(dict(d=x.dt.strftime('%Y-%m-%d'), o=op, h=bool(home), neu=bool(x.neutral_site), s=f'{int(ms)}-{int(os_)}', r='W' if ms > os_ else 'L',
                        mg=int(ms - os_), ml=ml, note=x.notes_headline or ''))
    nxt = []
    for x in s[(~s.status_type_completed) & ((s.home_abbreviation == t) | (s.away_abbreviation == t))].sort_values('dt').head(8).itertuples():
        home = x.home_abbreviation == t; op = x.away_abbreviation if home else x.home_abbreviation
        if op not in TI: continue
        m, tot, ph = line(x.home_abbreviation, x.away_abbreviation, bool(x.neutral_site), gid=str(x.id))
        nxt.append(dict(t=x.dt.isoformat(), o=op, h=bool(home), neu=bool(x.neutral_site), sp=round(m if home else -m, 1), tot=tot,
                        p=round(ph if home else 1 - ph, 3), note=x.notes_headline or ''))
    # schedule strength: average grade of opponents played / left
    sos_p = np.mean([GR[TI[r['o']]] for r in res]) if res else None
    sos_l = np.mean([GR[TI[r['o']]] for r in nxt]) if nxt else None
    left = s[(~s.status_type_completed) & ((s.home_abbreviation == t) | (s.away_abbreviation == t)) & counts(s)]
    sos_rest = np.mean([GR[TI[(x.away_abbreviation if x.home_abbreviation == t else x.home_abbreviation)]] for x in left.itertuples()]) if len(left) else None
    stats = {c: [round(float(ST.loc[t, c]), 1), int(SRK[c][t])] for c in ST.columns} if t in ST.index else {}
    ats = [r for r in res if r['ml'] is not None]
    injl = []
    if IJ.report is not None:
        regv = {str(a): (em, gsv) for a, em, gsv, nm, pl in IJ.now.get(t, [])}
        for r in IJ.report['rows']:
            if r.get('team') != t: continue
            em, gsv = regv.get(str(r.get('id')), (0, 0))
            v, o = IJ.val(r.get('id'), em, gsv, t, _today) if em else (0, IJ.rat(_today).get(r.get('name', ''), t))
            injl.append(dict(n=r.get('name', ''), st=r.get('status', ''), ret=r.get('ret', ''), what=r.get('what', ''), note=r.get('note', ''),
                             pts=round(v, 1), ovr=o, reg=bool(em)))
        injl.sort(key=lambda z: -z['pts'])
    prof[t] = dict(miss=dict(s=round(float(MISS[t][0]), 3), who=MISS[t][1][:6]) if t in MISS else None, stats=stats, res=res, next=nxt, rot=rotation(t), inj=injl,
                   sos=[None if sos_p is None else round(float(sos_p), 1), None if sos_rest is None else round(float(sos_rest), 1)],
                   vs_model=[sum(1 for r in ats if r['mg'] + 0 > r['ml']), sum(1 for r in ats if r['mg'] < r['ml'])])
def clean(o):   # NaN isn't valid JSON: one player without a headshot blanked the NBA player grades page (Dec 28 2026)
    if isinstance(o, dict): return {k: clean(v) for k, v in o.items()}
    if isinstance(o, (list, tuple)): return [clean(v) for v in o]
    return None if isinstance(o, float) and not math.isfinite(o) else o
json.dump(dict(updated=meta['updated'], prof=clean(prof)), open(f'{OUT}/profiles.json', 'w'), allow_nan=False, separators=(',', ':'))
print(f"NBA grades: {len(teams_out)} teams, {len(games)} upcoming games, home court {meta['hca']} pts, top {teams_out[0]['t']} {teams_out[0]['g']} -> {OUT}")
