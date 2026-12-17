"""NBA first-half / second-half totals: PAPER tracker (Aidan, Dec 16 2026: "paper-only with no alerts"). Nothing here is a bet.

Idea: the visitor picks which basket it attacks first, and the benches sit at opposite ends. "Normal" = the visitor attacks its own
bench end in the first half (so the home team does too): more first-half points, fewer after halftime. "Flipped" is the reverse.
Fit on 3,688 games (2023-24 to 2025-26) with closing totals and the real basket from NBA.com shot locations:
  first half            = total/2 - 2.27 + 4.71 x normal     (each season: 4.5, 4.7, 4.8)
  second half, with OT  = total/2 + 3.92 - 6.74 x normal     (each season: -6.9, -5.4, -7.9)

NBA.com refuses GitHub's servers, so the live tracker ESTIMATES each visitor's habit: last season's final habit, updated after every
road game by its first-half minus second-half points (normal games run +6.7, flipped -4.8, spread 16.4). Settings picked on 2021-22 to
2023-24, then tested: right 88.5% of the time in 2024-25 and 88.8% in 2025-26 (91.7% / 92.3% after 12 road games).

  python3 tools/nba_halves.py run STATE.json     one pass: scores, lines, live games, grading. Last output line = seconds to wait
                                                 before the next pass (0 = nothing on soon, stop)
  python3 tools/nba_halves.py --test             offline checks

Backtest on real lines, 2024-25 to Dec 15 2026 (tools/nba_halves_hist.py): books move 1H lines 5.6 pts for the basket, results 4.6 +/-0.9;
pregame 2H lines 5.3, results 6.6 +/-1.0. The feed's plain 'secondhalf' number is a pregame line: it never reacts to the first half.

Lines: Action Network's public feed (same one Line Shop reads). Scores by quarter: ESPN's scoreboard.
Paper tests, fixed before any result came in (Dec 16 2026), 1 unit each at the logged odds (-110 when the feed has none):
  h1   first half, model EDGE+ points from the last pregame line         h2  second half, same, at the last PREGAME second-half line
  b1   first half, basket side in every game (normal Over, flipped Under)   b2  second half, the other way round
  f2   second-half Over, pregame line, in an expected-flipped game: 53.9% +/-2.3 over five seasons (989-845), break-even at -115
  fr   f2 with neither team on a back-to-back: 476-379 since 2024-25 (55.7%, +3.7%), 236-195 in 2020-22          <- top spot
  fs   fr at projected pace under league average + SLOW: 313-235 (57.1%), but 2020-22 showed no pace difference
  nr   second-half Under, pregame line, expected-normal game, neither on a back-to-back: 540-487 (52.6%, -1.7%)
       A CBB-v2-style ridge (tempo, shooting, rest; with and without injuries) did not beat these simple rules (Dec 16 2026).
  spot at the halftime line (live number only): second-half Under in an expected-normal game with a halftime margin of 3 or less, or a first half 10+ points under half the total
"""
import sys, json, os, math, statistics as st, urllib.request, time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone, timedelta
from zoneinfo import ZoneInfo

ET = ZoneInfo('America/New_York')
AN = 'https://api.actionnetwork.com/web/v2/scoreboard/nba?bookIds={b}&periods=event,firsthalf,secondhalf&date={d}'
ESPN = 'https://site.api.espn.com/apis/site/v2/sports/basketball/nba/scoreboard?dates={}&limit=40'
BOOKS = {'69': 'FanDuel', '68': 'DraftKings', '75': 'BetMGM', '49': 'Caesars', '2988': 'Fanatics', '79': 'bet365', '71': 'BetRivers'}
FIT = dict(h1=(-2.27, 4.71), h2=(3.92, -6.74))
EDGE = 1.5
SLOW = 1.0                      # possessions over league average
KEYS = ('h1', 'h2', 'b1', 'b2', 'f2', 'fr', 'fs', 'nr', 'spot')
GAP, SD, STAY, KEEP, SURE = (6.69, -4.84), 16.35, .85, .995, .95     # habit estimate (see above)
ALIAS = {'PHO': 'PHX', 'BRK': 'BKN', 'CHO': 'CHA', 'NOR': 'NO', 'GSW': 'GS', 'NOP': 'NO', 'NYK': 'NY', 'SAS': 'SA', 'UTA': 'UTAH', 'UTH': 'UTAH', 'WAS': 'WSH'}
TEAMS = set('ATL BKN BOS CHA CHI CLE DAL DEN DET GS HOU IND LAC LAL MEM MIA MIL MIN NO NY OKC ORL PHI PHX POR SA SAC TOR UTAH WSH'.split())
# habit at the end of 2025-26, from NBA.com shot locations. UPDATE each summer.
SEASON = 2027
FLIP = set('CHA CHI CLE DEN GS HOU IND LAC MIN OKC TOR UTAH'.split())

now_utc = lambda: datetime.now(timezone.utc)
parse_t = lambda s: datetime.fromisoformat(str(s).replace('Z', '+00:00')).astimezone(timezone.utc)
iso = lambda d: d.strftime('%Y-%m-%dT%H:%M:%SZ')


def get(url, tries=2):
    for k in range(tries):
        try:
            h = {'User-Agent': 'Mozilla/5.0', 'Accept': 'application/json'}
            with urllib.request.urlopen(urllib.request.Request(url, headers=h), timeout=25) as r: return json.load(r)
        except Exception:
            if k == tries - 1: raise
            time.sleep(2)


# ---------- scores ----------
def read_board(j):
    out = []
    for e in j.get('events') or []:
        c = (e.get('competitions') or [{}])[0]; T = {x.get('homeAway'): x for x in c.get('competitors') or []}
        if (e.get('season') or {}).get('type') not in (2, 3) or set(T) != {'home', 'away'}: continue
        h, a = ((T[s].get('team') or {}).get('abbreviation') for s in ('home', 'away'))
        if h not in TEAMS or a not in TEAMS: continue
        S = c.get('status') or e.get('status') or {}; ty = S.get('type') or {}
        q = [[float(x.get('value') or 0) for x in T[s].get('linescores') or []] for s in ('home', 'away')]
        g = dict(id=str(e['id']), t=parse_t(e['date']), h=h, a=a, neutral=bool(c.get('neutralSite')), state=ty.get('state'), per=int(S.get('period') or 0),
                 done=bool(ty.get('completed')), off=ty.get('name') in ('STATUS_POSTPONED', 'STATUS_CANCELED'))
        g['half'] = ty.get('name') == 'STATUS_HALFTIME'
        if min(map(len, q)) >= 2 and (g['half'] or g['per'] > 2 or g['done']):
            x, y = sum(q[0][:2]), sum(q[1][:2]); g['h1'], g['margin'] = int(x + y), int(abs(x - y))
        if g['done'] and min(map(len, q)) >= 4:
            g['fs'] = (int(sum(q[0])), int(sum(q[1])))
            g['h2'] = int(sum(q[0][2:]) + sum(q[1][2:])); g['reg2'] = int(sum(q[0][2:4]) + sum(q[1][2:4]))
        out.append(g)
    return out


# ---------- basket habit ----------
def habit(team, done, before=None):
    """Chance the visitor makes the normal choice, from games finished before `before`."""
    p = 1 - STAY if team in FLIP else STAY
    f = lambda gap, m: math.exp(-(gap - m) ** 2 / 2 / SD ** 2)
    for d in done:
        if d['a'] != team or (before and d['t'] >= before): continue
        a, b = f(d['g'], GAP[0]), f(d['g'], GAP[1])
        n, l = p * (SURE * a + (1 - SURE) * b), (1 - p) * (SURE * b + (1 - SURE) * a)
        p = n / (n + l); p = p * KEEP + (1 - p) * (1 - KEEP)
    return round(min(.96, max(.04, p * .92 + .04)), 3)          # teams break habit a few percent of the time


def project(tot, k, p):
    b0, b1 = FIT[k]
    return tot / 2 + b0 + b1 * p


# ---------- lines ----------
def total_at(markets, period, live=False):
    """Median line over the books, with the median odds and book count at that line."""
    rows = {}
    for b in BOOKS:
        d = {}
        for m in (((markets or {}).get(b) or {}).get(period) or {}).get('total') or []:
            if bool(m.get('is_live')) == live and m.get('value') is not None and m.get('side') in ('over', 'under'):
                d[m['side']] = (float(m['value']), m.get('odds'))
        if d: rows[b] = d
    v = [next(iter(d.values()))[0] for d in rows.values()]
    if not v: return None
    L = st.median_low(v)
    od = lambda s: [d[s][1] for d in rows.values() if s in d and d[s][0] == L and d[s][1]]
    mid = lambda x: st.median_low(x) if x else None
    return dict(l=L, o=mid(od('over')), u=mid(od('under')), n=len(v), lo=min(v), hi=max(v))


def board(days):
    out = {}
    for d in days:
        for g in get(AN.format(b=','.join(BOOKS), d=d.strftime('%Y%m%d'))).get('games') or []:
            T = {t['id']: ALIAS.get(str(t.get('abbr')).upper(), str(t.get('abbr')).upper()) for t in g.get('teams') or []}
            out[(T.get(g.get('away_team_id')), T.get(g.get('home_team_id')))] = (parse_t(g['start_time']), g.get('markets') or {})
    return out


# ---------- paper bets ----------
def pl(side, line, pts, odds):
    if pts == line: return 'P', 0.0
    if (pts > line) != (side == 'over'): return 'L', -1.0
    o = odds or -110
    return 'W', round(o / 100 if o > 0 else 100 / -o, 3)


def bets(g):
    """The paper bets this game earns from what's logged so far."""
    b, t = {}, g.get('tot')
    odds = lambda x, s: x.get('o' if s == 'over' else 'u')
    L = g.get('l1')
    if L and t and g.get('p') is not None:
        s = 'over' if g['p'] > .5 else 'under'
        b['b1'] = dict(s=s, l=L['l'], od=odds(L, s))
        e = g['m1'] - L['l']
        if abs(e) >= EDGE: s = 'over' if e > 0 else 'under'; b['h1'] = dict(s=s, l=L['l'], od=odds(L, s), e=round(e, 1))
    L = g.get('l2')
    if L and t and g.get('p') is not None:
        s = 'under' if g['p'] > .5 else 'over'
        b['b2'] = dict(s=s, l=L['l'], od=odds(L, s))
        e = g['m2'] - L['l']
        if abs(e) >= EDGE: s = 'over' if e > 0 else 'under'; b['h2'] = dict(s=s, l=L['l'], od=odds(L, s), e=round(e, 1))
        if g['p'] < .5: b['f2'] = dict(s='over', l=L['l'], od=L.get('o'))
        if g.get('b2b') == 0:                                     # unknown rest (None) never counts
            if g['p'] < .5:
                b['fr'] = dict(b['f2'])
                if g.get('pace') is not None and g['pace'] < SLOW: b['fs'] = dict(b['f2'])
            else: b['nr'] = dict(s='under', l=L['l'], od=L.get('u'))
    L = g.get('lh')
    if L and t and g.get('p', 0) > .5 and g.get('h1') is not None and (g['margin'] <= 3 or g['h1'] < t / 2 - 10):
        b['spot'] = dict(s='under', l=L['l'], od=L.get('u'))
    for k, x in b.items():
        pts = g.get('h1') if k in ('b1', 'h1') else g.get('h2')
        if pts is not None: x['r'], x['pl'] = pl(x['s'], x['l'], pts, x['od'])
    return b


def summary(S):
    G = list(S['games'].values()); rec = {}
    for k in KEYS:
        x = [g['b'][k] for g in G if (g.get('b') or {}).get(k, {}).get('r')]
        c = lambda r: sum(y['r'] == r for y in x)
        rec[k] = dict(w=c('W'), l=c('L'), p=c('P'), u=round(sum(y['pl'] for y in x), 2))
    # share of the basket effect already in the books' lines: their normal-minus-flipped gap over the model's
    priced = {}
    for k, ln in (('h1', 'l1'), ('h2', 'l2')):
        a, b = ([g for g in G if g.get(ln) and g.get('tot') and g.get('p') is not None and (g['p'] > .5) == w] for w in (True, False))
        priced[k] = dict(pct=None, n=len(a) + len(b))
        if len(a) >= 15 and len(b) >= 15:
            off = lambda x: st.mean(g[ln]['l'] - g['tot'] / 2 for g in x)
            priced[k]['pct'] = round(100 * (off(a) - off(b)) / (FIT[k][1] * (st.mean(g['p'] for g in a) - st.mean(g['p'] for g in b))))
    D = S['done']; av = lambda k, w: round(st.mean(d[k] for d in D if (d['p'] > .5) == w), 1) if any((d['p'] > .5) == w for d in D) else None
    S['season'] = dict(n=len(D), h1=[av('h1', True), av('h1', False)], h2=[av('h2', True), av('h2', False)])
    S['habits'] = {t: habit(t, D) for t in sorted(TEAMS)}
    S['rec'], S['priced'] = rec, priced


def paces(path=None):
    """Team pace minus league pace, from the daily NBA grades run. {} if it can't be read."""
    try:
        j = json.load(open(path or os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'nba-data', 'grades.json')))
        return {x['t']: x['p'] - j['m']['lgp'] for x in j['g']}
    except Exception as e: print('no pace:', e); return {}


def step(S, games, brd, now, pace=None):
    """One pass. games: ESPN games (last four days on, so yesterday's are always there); brd(days) reads the sportsbook lines."""
    pace = pace or {}; day = lambda g: g['t'].astimezone(ET).date()
    played = {(x, day(g)) for g in games if not g['off'] for x in (g['h'], g['a'])}          # neutral-court games count for rest
    S.setdefault('games', {}); S.setdefault('done', []); have = {d['id'] for d in S['done']}
    reg = [g for g in games if not g['neutral'] and not g['off']]
    for g in sorted(reg, key=lambda g: (g['t'], g['id'])):
        if g['done'] and g.get('h2') is not None and g['id'] not in have:
            S['done'].append(dict(id=g['id'], t=iso(g['t']), h=g['h'], a=g['a'], p=habit(g['a'], S['done'], iso(g['t'])), g=g['h1'] - g['reg2'], h1=g['h1'], h2=g['h2']))
    S['done'].sort(key=lambda d: (d['t'], d['id']))
    soon = [g for g in reg if now - timedelta(hours=5) < g['t'] < now + timedelta(hours=30)]
    lines = {}
    if soon:
        try: lines = brd(sorted({g['t'].astimezone(ET).date() for g in soon})); S['lines_at'] = iso(now); S.pop('err_lines', None)
        except Exception as e: S['err_lines'] = f'{type(e).__name__}: {e}'[:160]
    for g in reg:
        if g in soon: x = S['games'].setdefault(g['id'], dict(h=g['h'], a=g['a'], t=iso(g['t'])))
        else: x = S['games'].get(g['id'])
        if x is None: continue
        x['t'] = iso(g['t'])
        bt, mk = lines.get((g['a'], g['h']), (None, None))
        if bt and abs(bt - g['t']) > timedelta(hours=12): mk = None
        if g['state'] == 'pre' and now < g['t']:
            x['p'] = habit(g['a'], S['done'], iso(g['t']))
            x['b2b'] = sum((s, day(g) - timedelta(days=1)) in played for s in (g['h'], g['a']))
            if g['h'] in pace and g['a'] in pace: x['pace'] = round(pace[g['h']] + pace[g['a']], 1)
            full, h1 = total_at(mk, 'event'), total_at(mk, 'firsthalf')
            if full: x['tot'] = full['l']
            if h1: x.setdefault('open1', h1['l']); x['l1'] = h1
            h2 = total_at(mk, 'secondhalf')
            if h2: x['l2'] = h2
        else:
            for k in ('h1', 'margin', 'h2'):
                if g.get(k) is not None: x[k] = g[k]
            if g['done']: x['fin'] = 1; x.pop('per', None)
            else: x['per'] = g['per']
            if g['half']:                                         # halftime: live second-half line, else the live total minus the first half
                L = total_at(mk, 'secondhalf', live=True)
                if L: L['src'] = '2H line'
                elif x.get('h1'):
                    L = total_at(mk, 'event', live=True)
                    if L: L = dict(L, l=L['l'] - x['h1'], lo=L['lo'] - x['h1'], hi=L['hi'] - x['h1'], src='live total')
                if L and 70 <= L['l'] <= 160: x.setdefault('lh', L); x['lhc'] = L['l']
        if x.get('tot') and x.get('p') is not None:
            x['m1'], x['m2'] = round(project(x['tot'], 'h1', x['p']), 1), round(project(x['tot'], 'h2', x['p']), 1)
    for gid, x in list(S['games'].items()):
        if parse_t(x['t']) < now - timedelta(days=2) and not x.get('l1') and not x.get('l2'): del S['games'][gid]; continue     # never had a line
        x['b'] = bets(x)
    summary(S); S['updated'] = iso(now)
    live = [g for g in soon if not g['done'] and (g['state'] == 'in' or g['t'] <= now < g['t'] + timedelta(minutes=45))]
    if live: return 45 if any(g['half'] or g['per'] == 2 for g in live) else 180
    nxt = min((g['t'] for g in soon if g['t'] > now and g['state'] == 'pre'), default=None)
    return 300 if nxt and nxt - now < timedelta(minutes=75) else 0


def test():
    def ev(state='pre', per=0, name='STATUS_SCHEDULED', q=((), ()), tip='2026-12-18T00:30Z', a='CHA', h='BOS', i='1', **k):
        return dict(id=i, date=tip, season=dict(type=2), competitions=[dict(neutralSite=k.get('ns', False), status=dict(period=per, type=dict(name=name, state=state, completed=state == 'post')),
                    competitors=[dict(homeAway=s, team=dict(abbreviation=t), linescores=[dict(value=float(v)) for v in z]) for s, t, z in (('home', h, q[0]), ('away', a, q[1]))])])
    rb = lambda *e: read_board(dict(events=list(e)))
    g = rb(ev('post', 5, 'STATUS_FINAL', ((20, 20, 20, 20, 10), (22, 22, 18, 20, 9))))[0]
    assert g['h1'] == 84 and g['h2'] == 97 and g['reg2'] == 78 and g['margin'] == 4                 # overtime counts in the second half only
    assert not rb(ev(h='EAST')) and rb(ev('in', 2, 'STATUS_IN_PROGRESS', ((20, 9), (22, 8))))[0].get('h1') is None
    assert pl('over', 110.5, 111, -105) == ('W', .952) and pl('under', 111, 111, None)[0] == 'P' and pl('under', 100, 111, 120)[1] == -1
    mk = lambda v, per, live=False: {per: dict(total=[dict(side='over', value=v, odds=-112, is_live=live), dict(side='under', value=v, odds=-108, is_live=live)])}
    M = {'69': {**mk(230.5, 'event'), **mk(116.5, 'firsthalf')}, '68': {**mk(231.5, 'event'), **mk(117.5, 'firsthalf')}, '75': {**mk(231.5, 'event'), **mk(112.5, 'secondhalf')}}
    assert total_at(M, 'event')['l'] == 231.5 and total_at(M, 'firsthalf')['n'] == 2 and total_at(M, 'secondhalf', True) is None
    up, dn = ([dict(a=t, t=f'2026-11-{i + 10}', g=x) for i in range(12) for t in ('CHA', 'SAC')] for x in (15, -10))
    assert habit('CHA', []) < .25 and habit('CHA', up) > .85 and habit('SAC', dn) < .15 and habit('SAC', dn, '2026-11-01') > .75
    tip = datetime(2026, 12, 18, 0, 30, tzinfo=timezone.utc); S = {}
    run = lambda mins, m, e: step(S, rb(e), lambda d: {('CHA', 'BOS'): (tip, m)}, tip + timedelta(minutes=mins))
    assert run(-60, M, ev()) == 300; x = S['games']['1']; assert x['m1'] == round(project(231.5, 'h1', habit('CHA', [])), 1) and x['b']['h1']['s'] == 'under' and x['l2']['l'] == 112.5 and x['b']['f2']['s'] == x['b']['h2']['s'] == 'over'
    assert run(30, {}, ev('in', 2, 'STATUS_IN_PROGRESS', ((20, 9), (22, 8)))) == 45 and 'lh' not in x and x['l1']['l'] == 116.5
    H = ev('in', 2, 'STATUS_HALFTIME', ((20, 20), (22, 22)))
    assert run(65, {'69': mk(112.5, 'secondhalf')}, H) == 45 and 'lh' not in x      # the pregame number is not a halftime line
    run(65, {'69': mk(113.5, 'secondhalf', True)}, H); assert x['lh']['l'] == 113.5 and x['l2']['l'] == 112.5 and 'spot' not in x['b']
    run(66, {'69': mk(114.5, 'secondhalf', True)}, H); assert x['lh']['l'] == 113.5 and x['lhc'] == 114.5
    F = ev('post', 4, 'STATUS_FINAL', ((20, 20, 20, 20), (22, 22, 22, 22)))
    assert run(150, {}, F) == 0 and x['fin'] and x['b']['h1']['r'] == 'W' and x['b']['h2']['r'] == 'L' and S['rec']['h1']['w'] == 1
    n = json.dumps(S['games']); run(153, {}, F); assert json.dumps(S['games']) == n and len(S['done']) == 1        # running again changes nothing
    S2 = {}; step(S2, rb(H), lambda d: {('CHA', 'BOS'): (tip, {'69': mk(200.5, 'event', True)})}, tip + timedelta(minutes=65)); assert S2['games']['1']['lh']['l'] == 116.5      # live-total fallback
    S3 = {}; step(S3, rb(ev()), lambda d: 1 / 0, tip - timedelta(minutes=60)); assert 'err_lines' in S3
    S4 = {}; step(S4, rb(ev(ns=True)), lambda d: {}, tip - timedelta(minutes=60)); assert not S4['games']              # neutral court: no bench edge, skipped
    ml = lambda d: {('CHA', 'BOS'): (tip, {'69': {**mk(230.5, 'event'), **mk(116.5, 'secondhalf')}})}; t0 = tip - timedelta(minutes=60)
    yday = ev('post', 4, 'STATUS_FINAL', ((20,) * 4, (22,) * 4), tip='2026-12-17T00:30Z', a='BOS', h='NY', i='9', ns=True)
    for evs, pc, want in (((ev(),), dict(CHA=0, BOS=-1), {'f2', 'fr', 'fs'}), ((ev(),), dict(CHA=2, BOS=0), {'f2', 'fr'}), ((ev(),), {}, {'f2', 'fr'}), ((ev(), yday), dict(CHA=0, BOS=-1), {'f2'})):
        S5 = {}; step(S5, rb(*evs), ml, t0, pc); assert set(S5['games']['1']['b']) & {'f2', 'fr', 'fs', 'nr'} == want, (want, S5['games']['1'])
    S6 = {}; step(S6, rb(ev(a='SAC')), lambda d: {('SAC', 'BOS'): ml(0)[('CHA', 'BOS')]}, t0); assert S6['games']['1']['b']['nr']['s'] == 'under'
    print('nba_halves: all checks passed')


if __name__ == '__main__':
    if sys.argv[1] == '--test': test(); sys.exit()
    path = sys.argv[2]; S = json.load(open(path)) if os.path.exists(path) else {}
    now = now_utc(); d0 = now.astimezone(ET).date(); games = []
    try:
        # first run reads the season so far, a day at a time; after that, the last four days through tomorrow
        a = d0 - timedelta(days=4) if S.get('done') else datetime(SEASON - 1, 10, 15).date()
        days = [a + timedelta(days=i) for i in range((d0 - a).days + 2)]
        with ThreadPoolExecutor(6) as ex: games = list({g['id']: g for j in ex.map(lambda d: get(ESPN.format(d.strftime('%Y%m%d'))), days) for g in read_board(j)}.values())
        S.pop('err_sched', None); S.pop('err_pbp', None)
    except Exception as e:
        S['err_sched'] = f'{type(e).__name__}: {e}'[:160]; json.dump(S, open(path, 'w'), separators=(',', ':')); print(S['err_sched']); print(0); sys.exit()
    wait = step(S, games, board, now, paces())
    try:                                                          # full-game totals v2 + Injury watch, saved alongside (tools/nba_v2.py)
        import nba_v2
        nba_v2.track(S.setdefault('v2', {}), games, now); S.pop('err_v2', None); print('NBA v2:', S['v2']['rec'])
    except Exception as e: S['err_v2'] = f'{type(e).__name__}: {e}'[:160]
    json.dump(S, open(path, 'w'), separators=(',', ':'))
    print(f"NBA halves: {len(S['done'])} finished games, {len(S['games'])} tracked, records {S['rec']}", {k: v for k, v in S.items() if k.startswith('err')})
    print(wait)
