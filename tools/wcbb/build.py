"""Women's college basketball: team grades, team profiles and the totals model's inputs (Aidan, Dec 17 2026: yes to a WCBB totals paper tracker,
"want to build a wcbb team grades too?").

Same engine as the men's model (tools/totals/model.py: tempo x efficiency ratings, walk-forward, refit after every day of games), fed with
women's results. Data: the free wehoop dataset (ESPN box scores), topped up from ESPN's own pages for any finished game it doesn't have yet.

usage: python3 tools/wcbb/build.py <dir with tb.parquet tb0.parquet sch.parquet sch0.parquet pb.parquet> wcbb-data
Writes grades.json (wcbb-grades.html), profiles.json (its team profiles), model.json (tools/wcbb/track.py) and lines.json (closing totals)."""
import gzip, json, math, os, runpy, sys, time, urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo
import numpy as np, pandas as pd

SRC, OUT = sys.argv[1:3]
HERE = os.path.dirname(os.path.abspath(__file__)); WORK = os.path.join(SRC, 'work'); os.makedirs(WORK, exist_ok=True); os.makedirs(OUT, exist_ok=True)
OFFLINE = os.environ.get('WCBB_OFFLINE') == '1'          # test runs without ESPN
ET = ZoneInfo('America/New_York'); now = datetime.now(ET); TODAY = now.date(); SEA = TODAY.year + (TODAY.month >= 10)
L = 'womens-college-basketball'
SB = f'https://site.api.espn.com/apis/site/v2/sports/basketball/{L}/scoreboard?dates={{}}&groups=50&limit=400'
SM = f'https://site.api.espn.com/apis/site/v2/sports/basketball/{L}/summary?event={{}}'
RK = f'https://site.api.espn.com/apis/site/v2/sports/basketball/{L}/rankings'
OD = f'https://sports.core.api.espn.com/v2/sports/basketball/leagues/{L}/events/{{0}}/competitions/{{0}}/odds'


def get(u, tries=3):
    if OFFLINE: return None
    for i in range(tries):
        try: return json.load(urllib.request.urlopen(urllib.request.Request(u, headers={'User-Agent': 'Mozilla/5.0'}), timeout=30))
        except Exception as e:
            if getattr(e, 'code', 0) in (400, 404): return None
            time.sleep(1.5 * (i + 1))


def num(x):
    try:
        v = float(str(x).replace('+', '')); return None if math.isnan(v) else v
    except Exception: return None


def am(d, *p):
    for k in p: d = (d or {}).get(k) if isinstance(d, dict) else None
    return num(d.get('american') if isinstance(d, dict) else d)


def odds(eid):
    """{'open','now','close','oo','uo','book'} for a game's total: DraftKings first, else the first book ESPN lists"""
    it = (get(OD.format(eid)) or {}).get('items') or []
    it = [i for i in it if 'live' not in ((i.get('provider') or {}).get('name') or '').lower()]
    if not it: return None
    o = next((i for i in it if (i.get('provider') or {}).get('name') == 'DraftKings'), it[0])
    return dict(book=(o.get('provider') or {}).get('name', ''), open=am(o, 'open', 'total'), close=am(o, 'close', 'total'), now=num(o.get('overUnder')))


def iso(x): return pd.Timestamp(x).tz_convert('UTC').strftime('%Y-%m-%dT%H:%MZ')


# ---------- games: schedule + team box scores ----------
BOX = dict(fgm='field_goals_made', fga='field_goals_attempted', tpm='three_point_field_goals_made', tpa='three_point_field_goals_attempted', ftm='free_throws_made', fta='free_throws_attempted')


def sched(p):
    s = pd.read_parquet(p); s = s[s.season_type.isin([2, 3])].drop_duplicates('id').copy()
    s['utc'] = pd.to_datetime(s.date, utc=True); s['et'] = s.utc.dt.tz_convert(ET); s['day'] = s.et.dt.strftime('%Y-%m-%d')
    for k in ('home', 'away'): s[k] = s[f'{k}_id'].astype(float).astype(int).astype(str)
    s['id'] = s.id.astype(str); s['neu'] = s.neutral_site.fillna(False).astype(bool)
    s['done'] = s.status_type_completed.fillna(False).astype(bool) & s.status_type_name.fillna('').str.startswith('STATUS_FINAL') & s.home_score.notna()
    return s


S0, S1 = sched(f'{SRC}/sch0.parquet'), sched(f'{SRC}/sch.parquet')
TB0, TB = pd.read_parquet(f'{SRC}/tb0.parquet'), pd.read_parquet(f'{SRC}/tb.parquet')
for t in (TB0, TB): t['gid'] = t.game_id.astype(str); t['tid'] = t.team_id.astype(int).astype(str)


def rows(s, tb, season):
    B = {(r['gid'], r['tid']): r for r in tb.to_dict('records')}; out = []
    for x in s[s.done].itertuples():
        g = dict(id=x.id, season=season, day=x.day, utc=iso(x.utc), neutral=x.neu, conf=bool(x.conference_competition) if pd.notna(x.conference_competition) else False,
                 periods=(int(x.status_period) if pd.notna(x.status_period) else 4) - 2, odds=None)        # the engine counts overtime past 2 periods
        for k in ('home', 'away'):
            b = B.get((x.id, getattr(x, k))) or {}; v = {a: num(b.get(c)) for a, c in BOX.items()}
            g[k] = dict(id=getattr(x, k), name=getattr(x, k + '_location'), pts=num(getattr(x, k + '_score')), conf=None, x=dict(offensiveRebounds=num(b.get('offensive_rebounds')), totalTurnovers=num(b.get('total_turnovers'))), **v)
        out.append(g)
    return out


G0, G1 = rows(S0, TB0, SEA - 1), rows(S1, TB, SEA)
have = {g['id']: g for g in G1 if g['home']['fga'] is not None and g['away']['fga'] is not None}


def board(d):
    out = []
    for e in (get(SB.format(d.strftime('%Y%m%d'))) or {}).get('events') or []:
        if (e.get('season') or {}).get('type') not in (2, 3, None): continue
        c = e['competitions'][0]; st = e['status']; T = {t['homeAway']: t for t in c['competitors']}
        if len(T) == 2: out.append(dict(id=str(e['id']), utc=iso(e['date']), day=d.isoformat(), neutral=bool(c.get('neutralSite')), conf=bool(c.get('conferenceCompetition')), state=st['type'].get('state'), name=st['type'].get('name') or '',
                                       done=bool(st['type'].get('completed')) and str(st['type'].get('name')).startswith('STATUS_FINAL'), periods=(st.get('period') or 4) - 2, T=T, note=((c.get('notes') or [{}])[0] or {}).get('headline') or ''))
    return out


BD = [] if OFFLINE else [g for r in map(board, [TODAY + timedelta(days=k) for k in range(-4, 4)]) for g in r]


def fill(g):
    """a finished game the dataset doesn't have yet, from ESPN's box score"""
    out = dict(id=g['id'], season=SEA, day=g['day'], utc=g['utc'], neutral=g['neutral'], conf=g['conf'], periods=g['periods'], odds=None)
    st = {t['team']['id']: {x['name']: x.get('displayValue') for x in t.get('statistics') or []} for t in ((get(SM.format(g['id'])) or {}).get('boxscore') or {}).get('teams') or []}
    part = lambda s, k, i: num((s.get(k) or '-').split('-')[i]) if s.get(k) else None
    for k in ('home', 'away'):
        t = g['T'][k]; s = st.get(t['team']['id']) or {}; f, h, q = 'fieldGoalsMade-fieldGoalsAttempted', 'threePointFieldGoalsMade-threePointFieldGoalsAttempted', 'freeThrowsMade-freeThrowsAttempted'
        out[k] = dict(id=str(t['team']['id']), name=t['team'].get('location'), pts=num(t.get('score')), conf=None, fgm=part(s, f, 0), fga=part(s, f, 1), tpm=part(s, h, 0), tpa=part(s, h, 1), ftm=part(s, q, 0), fta=part(s, q, 1),
                      x=dict(offensiveRebounds=num(s.get('offensiveRebounds')), totalTurnovers=num(s.get('totalTurnovers') or s.get('turnovers'))))
    return out


need = [g for g in BD if g['done'] and g['id'] not in have]
with ThreadPoolExecutor(8) as ex: new = list(ex.map(fill, need))
byid = {g['id']: g for g in G1}; byid.update({g['id']: g for g in new}); G1 = sorted(byid.values(), key=lambda g: (g['day'], g['id']))

# ---------- closing totals (recent totals vs the close are a model input) ----------
LP = os.path.join(OUT, 'lines.json'); LN = json.load(open(LP)) if os.path.exists(LP) else {}
CL = LN.setdefault('close', {}); SEEN = set(LN.get('none') or [])
ask = [g['id'] for g in G1 if g['id'] not in CL and g['id'] not in SEEN]
if ask and not OFFLINE:
    with ThreadPoolExecutor(16) as ex: R = list(ex.map(odds, ask))
    for i, r in zip(ask, R):
        c = r and (r['close'] if r['close'] is not None else r['now'])
        if c: CL[i] = c
    old = (TODAY - timedelta(days=3)).isoformat(); SEEN |= {g['id'] for g in G1 if g['id'] in set(ask) and g['id'] not in CL and g['day'] < old}   # no line was ever posted: stop asking
LN['none'] = sorted(SEEN); json.dump(LN, open(LP, 'w'), separators=(',', ':'))
for g in G0 + G1: g['odds'] = [{'ou': CL[g['id']]}] if g['id'] in CL else None

# ---------- upcoming games (next 3 days, live schedule; the dataset's schedule if ESPN didn't answer) ----------
UP = [dict(id=g['id'], season=SEA, day=g['day'], utc=g['utc'], neutral=g['neutral'], note=g['note'], **{k: dict(id=str(g['T'][k]['team']['id']), name=g['T'][k]['team'].get('location')) for k in ('home', 'away')}) for g in BD if g['state'] == 'pre' and 'POSTPONED' not in g['name'] and 'CANCEL' not in g['name']]
if not UP:
    f = S1[(S1.status_type_state == 'pre') & (S1.et >= pd.Timestamp(now)) & (S1.day <= (TODAY + timedelta(days=3)).isoformat())]
    UP = [dict(id=x.id, season=SEA, day=x.day, utc=iso(x.utc), neutral=x.neu, note=x.notes_headline or '', home=dict(id=x.home, name=x.home_location), away=dict(id=x.away, name=x.away_location)) for x in f.itertuples()]
for n, o in (('espn_games', G0 + G1), ('an_games', []), ('upcoming', UP)): json.dump(o, gzip.open(f'{WORK}/{n}.json.gz', 'wt'))

# ---------- the men's engine, on women's games ----------
os.environ['TOTALS_OUT'] = f'{WORK}/model_totals.json'
argv, sys.argv = sys.argv, ['model.py', WORK, f'{WORK}/out.json']
E = runpy.run_path(os.path.join(HERE, '..', 'totals', 'model.py')); sys.argv = argv
K = E['last']; ix, n = K['ix'], len(K['ix'])
H = np.array(E['hist']); t0 = pd.Timestamp(K['first'])


HCA = .036     # home court per possession, about 2.5 points a game. The engine fits its own, which early-season mismatches push up to 4+ points;
# that cancels out of a total but not out of a grade or a spread. .036 left no home bias in 2023-24 to 2025-26 conference games.


def solve(day, fixed=True):
    """ratings from games before <day>: the engine's equations, with home court held at HCA"""
    dn = (day - K['first']).days; X = H[H[:, 6] < dn]
    if len(X) < 30: return E['o0'], E['d0'], E['t0'], K['mu_e'], K['mu_t'], HCA
    hi, ai = X[:, 0].astype(int), X[:, 1].astype(int); m = len(X); w = .5 ** ((dn - 1 - X[:, 6]) / E['HALF'])
    me = float(np.average(np.r_[X[:, 2], X[:, 3]], weights=np.r_[w, w])); mt = float(np.average(X[:, 4], weights=w)); hm = X[:, 5] == 1
    hf = max(0., min(.06, float(np.average((X[:, 2] - X[:, 3])[hm], weights=w[hm])))) if hm.sum() > 50 else .028
    if fixed: hf = HCA
    A = np.zeros((2 * m, 2 * n)); y = np.empty(2 * m); r = np.arange(m); ww = np.r_[w, w]
    A[r, hi] = 1; A[r, n + ai] = 1; y[:m] = X[:, 2] - me - X[:, 5] * hf / 2; A[m + r, ai] = 1; A[m + r, n + hi] = 1; y[m:] = X[:, 3] - me + X[:, 5] * hf / 2
    AW = A.T * ww; b = np.linalg.solve(AW @ A + E['LAM_E'] * np.eye(2 * n), AW @ y + E['LAM_E'] * np.r_[E['o0'], E['d0']])
    T = np.zeros((m, n)); T[r, hi] = 1; T[r, ai] += 1; TW = T.T * w
    return b[:n], b[n:], np.linalg.solve(TW @ T + E['LAM_T'] * np.eye(n), TW @ (X[:, 4] - mt) + E['LAM_T'] * E['t0']), me, mt, hf


# names, logos and conferences
INFO, CF = {}, {}
for x in S1[S1.groups_is_conference.fillna(False).astype(bool)].itertuples(): CF.setdefault(str(int(x.groups_id)), x.groups_short_name)
for k in ('away', 'home'):
    for r in S1[[k, f'{k}_display_name', f'{k}_short_display_name', f'{k}_location', f'{k}_logo', f'{k}_conference_id']].drop_duplicates(k).itertuples(index=False):
        INFO[r[0]] = dict(n=r[3], full=r[1], sn=r[2], lg=r[4] if isinstance(r[4], str) else '', c=CF.get(str(int(r[5])) if pd.notna(r[5]) else '', ''))
TEAMS = [t for t in ix if t != 'nonD1' and INFO.get(t, {}).get('c')]; SET = set(TEAMS); I = np.array([ix[t] for t in TEAMS])


def grade(r):
    """50 + points better than an average Division I team on a neutral floor"""
    net = (r[0] - r[1])[I]; return 50 + r[4] * (net - net.mean())


_d = date.fromisoformat(G1[-1]['day']) + timedelta(days=1); cur = solve(_d); assert np.abs(solve(_d, False)[0] - K['o']).max() < 1e-6, 'ratings do not match the engine'
GR = dict(zip(TEAMS, grade(cur)))
m1 = TODAY - timedelta(days=TODAY.weekday()); m1 -= timedelta(days=7 if now.weekday() == 0 and now.hour < 12 else 0); m0 = m1 - timedelta(days=7)   # Monday to Monday, when the AP poll comes out
W1, W0 = dict(zip(TEAMS, grade(solve(m1)))), dict(zip(TEAMS, grade(solve(m0))))
rk = lambda d, hi=True: {t: i + 1 for i, t in enumerate(sorted(d, key=lambda t: -d[t] if hi else d[t]))}
o100 = {t: 100 * (cur[3] + cur[0][ix[t]]) for t in TEAMS}; d100 = {t: 100 * (cur[3] + cur[1][ix[t]]) for t in TEAMS}; pace = {t: cur[4] + cur[2][ix[t]] for t in TEAMS}
R, Ro, Rd, Rp, R1, R0 = rk(GR), rk(o100), rk(d100, False), rk(pace), rk(W1), rk(W0)
BT = json.load(open(os.path.join(HERE, 'backtest.json'))); SIG, BIAS = BT['sig'], json.load(open(f'{WORK}/model_totals.json'))['bias']
Phi = lambda x: .5 * (1 + math.erf(x / math.sqrt(2)))


def line(h, a, neu, cur=cur):
    hf = 0 if neu else cur[5]; p = cur[4] + cur[2][ix[h]] + cur[2][ix[a]]
    eh, ea = cur[3] + cur[0][ix[h]] + cur[1][ix[a]] + hf / 2, cur[3] + cur[0][ix[a]] + cur[1][ix[h]] - hf / 2
    return float(p * (eh - ea)), float(p * (eh + ea) + BIAS)


# AP Top 25
try:
    P = next(p for p in (get(RK) or {}).get('rankings', []) if p.get('type') == 'ap' or p.get('name', '').startswith('AP'))
    AP = dict(week=(P.get('occurrence') or {}).get('displayValue', ''), d={str(r['team']['id']): r['current'] for r in P['ranks'] if 1 <= r.get('current', 0) <= 25})
    assert len(AP['d']) >= 20
except Exception:
    try: AP = json.load(open(f'{OUT}/grades.json'))['m']['ap']
    except Exception: AP = dict(week='', d={})

# ---------- records ----------
LOG = {t: [] for t in TEAMS}; PRE = {d: solve(date.fromisoformat(d)) for d in sorted({g['day'] for g in G1})}     # ratings as they stood each morning
ts = {g['id']: g for g in G1}; NOTE = dict(zip(S1.id, S1.notes_headline.fillna(''))); NOTE.update({g['id']: g['note'] for g in BD if g['note']})
for g in G1:
    for k, q in (('home', 'away'), ('away', 'home')):
        t, u = g[k]['id'], g[q]['id']
        if t not in LOG or g[k]['pts'] is None or g[q]['pts'] is None: continue
        ml = line(g['home']['id'], g['away']['id'], g['neutral'], PRE[g['day']])[0] * (1 if k == 'home' else -1) if u in SET else None
        LOG[t].append(dict(d=g['day'], o=u if u in SET else g[q]['name'], h=k == 'home', neu=g['neutral'], s=f"{int(g[k]['pts'])}-{int(g[q]['pts'])}", mg=int(g[k]['pts'] - g[q]['pts']), r='W' if g[k]['pts'] > g[q]['pts'] else 'L',
                           ml=None if ml is None else round(ml, 1), note=NOTE.get(g['id'], '')[:60], c=u in SET and INFO[u]['c'] == INFO[t]['c'] and g['conf']))
wl = lambda X: f"{sum(x['r'] == 'W' for x in X)}-{sum(x['r'] == 'L' for x in X)}"


def streak(X):
    k = 0
    for x in reversed(X):
        if x['r'] != X[-1]['r']: break
        k += 1
    return f"{X[-1]['r']}{k}" if X else ''


teams = []
for t in sorted(TEAMS, key=lambda t: R[t]):
    X = LOG[t]; i = INFO[t]
    teams.append(dict(r=R[t], t=t, n=i['n'], sn=i['n'], c=i['c'], lg=i['lg'], w=sum(x['r'] == 'W' for x in X), l=sum(x['r'] == 'L' for x in X), hr=wl([x for x in X if x['h'] and not x['neu']]), ar=wl([x for x in X if not x['h'] and not x['neu']]), nr=wl([x for x in X if x['neu']]),
                      cr=wl([x for x in X if x['c']]), l10=wl(X[-10:]), st=streak(X), g=round(float(GR[t]), 1), o=round(float(o100[t]), 1), d=round(float(d100[t]), 1), p=round(float(pace[t]), 1), orank=Ro[t], drank=Rd[t], prank=Rp[t],
                      pd=round(float(np.mean([x['mg'] for x in X])), 1) if X else 0, wk=round(float(W1[t] - W0[t]), 1), wkr=R0[t] - R1[t]))
stamp = now.strftime('%a %b %-d, %-I:%M %p ET')
nxt = next((u for u in sorted(UP, key=lambda u: u['utc']) if u['home']['id'] in SET and u['away']['id'] in SET and min(R[u['home']['id']], R[u['away']['id']]) <= 25), None)
meta = dict(asof=TODAY.isoformat(), updated=stamp, season=f'{SEA - 1}-{SEA % 100:02d}', games=len(G1), through=G1[-1]['day'], hca=round(cur[5] * cur[4], 2), lg=round(100 * cur[3], 2), lgp=round(cur[4], 2), bias=round(BIAS, 2), sig=SIG, wk_from=m0.isoformat(), wk_to=m1.isoformat(), ap=AP, bt=BT,
            nx=[nxt['away']['id'], nxt['home']['id'], nxt['neutral']] if nxt else None)
assert len(teams) > 340 and all(math.isfinite(t['g']) for t in teams), f'only {len(teams)} teams'
json.dump(dict(m=meta, g=teams), open(f'{OUT}/grades.json', 'w'), separators=(',', ':'))

# ---------- inputs for the totals paper tracker ----------
MT = json.load(open(f'{WORK}/model_totals.json')); key = {(u['day'], u['home']['name'], u['away']['name']): u for u in UP}; first = {}
for u in sorted(UP, key=lambda u: u['utc']):
    for k in ('home', 'away'): first.setdefault(u[k]['id'], u['id'])
live = {t['team']['id'] for g in BD if g['state'] == 'in' for t in g['T'].values()}
rowsout = []
for r in MT['games']:
    u = key.get((r['date'], r['home'], r['away']))
    if not u: continue
    h, a = u['home']['id'], u['away']['id']
    rowsout.append(dict(id=u['id'], t=u['utc'], h=h, a=a, hn=r['home'], an=r['away'], neu=u['neutral'], ok=r['ok'], fresh=first[h] == first[a] == u['id'] and h not in live and a not in live, v2=r['v2']))
json.dump(dict(built=now.isoformat(timespec='seconds'), updated=stamp, games=rowsout), open(f'{OUT}/model.json', 'w'), separators=(',', ':'))

# ---------- team profiles ----------
tb = TB[TB.season_type.isin([2, 3]) & TB.tid.isin(SET)].copy()
C = ['field_goals_made', 'field_goals_attempted', 'three_point_field_goals_made', 'three_point_field_goals_attempted', 'free_throws_made', 'free_throws_attempted', 'offensive_rebounds', 'defensive_rebounds', 'total_rebounds', 'assists', 'steals', 'blocks', 'total_turnovers', 'points_in_paint', 'fast_break_points']
ob = TB[['gid', 'tid'] + C].rename(columns={c: 'o_' + c for c in C + ['tid']})
for c in C: tb[c] = pd.to_numeric(tb[c], errors='coerce').fillna(0); ob['o_' + c] = pd.to_numeric(ob['o_' + c], errors='coerce').fillna(0)
for c in ('team_score', 'opponent_team_score'): tb[c] = pd.to_numeric(tb[c], errors='coerce').fillna(0)
tb = tb[tb.field_goals_attempted > 0].merge(ob, on='gid'); tb = tb[tb.tid != tb.o_tid]; A = tb.groupby('tid').sum(numeric_only=True); gp = tb.groupby('tid').size(); v = lambda c: A[c]
ST = pd.DataFrame(dict(ppg=v('team_score') / gp, opp=v('opponent_team_score') / gp, fg=100 * v('field_goals_made') / v('field_goals_attempted'), efg=100 * (v('field_goals_made') + .5 * v('three_point_field_goals_made')) / v('field_goals_attempted'),
    tp=100 * v('three_point_field_goals_made') / v('three_point_field_goals_attempted'), tpa=v('three_point_field_goals_attempted') / gp, ft=100 * v('free_throws_made') / v('free_throws_attempted'), fta=v('free_throws_attempted') / gp, reb=v('total_rebounds') / gp,
    orb=100 * v('offensive_rebounds') / (v('offensive_rebounds') + v('o_defensive_rebounds')), ast=v('assists') / gp, tov=v('total_turnovers') / gp, stl=v('steals') / gp, blk=v('blocks') / gp, pip=v('points_in_paint') / gp, fbp=v('fast_break_points') / gp,
    ofg=100 * v('o_field_goals_made') / v('o_field_goals_attempted'), oefg=100 * (v('o_field_goals_made') + .5 * v('o_three_point_field_goals_made')) / v('o_field_goals_attempted'), otp=100 * v('o_three_point_field_goals_made') / v('o_three_point_field_goals_attempted'),
    oreb=v('o_total_rebounds') / gp, otov=v('o_total_turnovers') / gp, opip=v('o_points_in_paint') / gp)).replace([np.inf, -np.inf], np.nan)
LOW = {'opp', 'tov', 'ofg', 'oefg', 'otp', 'oreb', 'opip'}; SR = {c: ST[c].rank(ascending=c in LOW, method='min') for c in ST}

pb = pd.read_parquet(f'{SRC}/pb.parquet'); pb['tid'] = pb.team_id.astype(int).astype(str); pb = pb[pb.season_type.isin([2, 3]) & pb.tid.isin(SET)].copy()
N = ['minutes', 'points', 'rebounds', 'assists', 'steals', 'blocks', 'turnovers', 'field_goals_made', 'field_goals_attempted', 'three_point_field_goals_made', 'three_point_field_goals_attempted', 'free_throws_made', 'free_throws_attempted', 'offensive_rebounds', 'defensive_rebounds', 'fouls']
for c in N: pb[c] = pd.to_numeric(pb[c], errors='coerce').fillna(0)
pb['starter'] = pb.starter.fillna(False).astype(bool); pb = pb.sort_values(['game_date_time', 'game_id'])
pb['gs'] = pb.points + .4 * pb.field_goals_made - .7 * pb.field_goals_attempted - .4 * (pb.free_throws_attempted - pb.free_throws_made) + .7 * pb.offensive_rebounds + .3 * pb.defensive_rebounds + pb.steals + .7 * pb.assists + .7 * pb.blocks - .4 * pb.fouls - pb.turnovers
txt = lambda x: '' if x is None or (isinstance(x, float) and math.isnan(x)) else str(x)


def rotation(x):
    ng = x.game_id.nunique(); lg = x.game_id.iloc[-1]; out = []
    for aid, p in x[x.minutes > 0].groupby('athlete_id', sort=False):
        k = len(p); q = p.iloc[-1]; s = p[N].sum()
        out.append(dict(id=str(int(aid)), n=txt(q.athlete_display_name), pos=txt(q.athlete_position_abbreviation), hs=txt(q.athlete_headshot_href), gp=k, gs=int(p.starter.sum()), _l5=int(p.tail(5).starter.sum()), mpg=round(s.minutes / k, 1), ppg=round(s.points / k, 1), rpg=round(s.rebounds / k, 1), apg=round(s.assists / k, 1),
                        fg=round(100 * s.field_goals_made / max(1, s.field_goals_attempted), 1), tp=round(100 * s.three_point_field_goals_made / max(1, s.three_point_field_goals_attempted), 1), gsc=round(float(p.gs.mean()), 1), last=bool((p.game_id == lg).any())))
    out = [r for r in out if (r['mpg'] >= 8 and r['gp'] >= 2) or r['mpg'] >= 15]; st = {r['id'] for r in sorted(out, key=lambda r: (-r['_l5'], -r['gs'], -r['mpg']))[:5]}
    for r in out: r['st'] = r['id'] in st; del r['_l5']
    out.sort(key=lambda r: (not r['st'], -r['mpg'])); out = out[:11]; reg = [r for r in out if r['gp'] >= ng / 2] or out
    return dict(players=out, best=max(reg, key=lambda r: r['gsc'])['id'] if reg else None)


ROT = {t: rotation(x) for t, x in pb.groupby('tid')}
FUT = S1[(S1.status_type_state == 'pre') & (S1.et >= pd.Timestamp(now))].sort_values('et'); nextg = {t: [] for t in TEAMS}; left = {t: [] for t in TEAMS}
for x in FUT.itertuples():
    for t, u, hm in ((x.home, x.away, True), (x.away, x.home, False)):
        if t not in SET: continue
        if u in SET: left[t].append(GR[u])
        if len(nextg[t]) >= 8: continue
        e = dict(t=x.et.isoformat(), o=u if u in SET else (x.away_location if hm else x.home_location), h=hm, neu=x.neu, note=txt(x.notes_headline)[:60])
        if u in SET:
            m, tot = line(x.home, x.away, x.neu); m = m if hm else -m; e.update(sp=round(m, 1), tot=round(tot, 1), p=round(Phi(m / SIG), 3))
        nextg[t].append(e)
avg = lambda v: round(float(np.mean(v)), 1) if len(v) else None
prof = {}
for t in TEAMS:
    X = LOG[t]; M = [x for x in X if x['ml'] is not None]
    for x in X: x.pop('c', None)
    prof[t] = dict(stats={c: [round(float(ST.loc[t, c]), 1), int(SR[c][t])] for c in ST if t in ST.index and pd.notna(ST.loc[t, c])}, res=X, next=nextg[t], rot=ROT.get(t, dict(players=[], best=None)), sos=[avg([GR[x['o']] for x in X if x['o'] in SET]), avg(left[t])],
                   vs_model=[sum(1 for x in M if x['mg'] > x['ml']), sum(1 for x in M if x['mg'] < x['ml'])])
json.dump(dict(updated=stamp, prof=prof), open(f'{OUT}/profiles.json', 'w'), separators=(',', ':'), default=lambda v: v.item())
print(f"WCBB: {len(teams)} teams, {len(G1)} games through {G1[-1]['day']} ({len(new)} filled from ESPN), {len(UP)} upcoming, {len(rowsout)} with model totals ({sum(r['ok'] and r['fresh'] for r in rowsout)} ready), top {[(t['n'], t['g']) for t in teams[:5]]}, bottom {teams[-1]['n']} {teams[-1]['g']}, closes {len(CL)}")
