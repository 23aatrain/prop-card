"""NBA second-half totals: PAPER tracker, no alerts (Aidan, Dec 16 2026). Nothing here is a bet.

Idea: the visitor picks which basket it attacks first, and the benches sit at opposite ends. "Normal" = the visitor attacks its own
bench end in the first half (so the home team does too): more first-half points, fewer after halftime. "Flipped" is the reverse:
about 111 points then 116 (regulation), against 116 then 109. Books raise the second half by ~1.7 when a flip is coming; scoring rises ~3.7.

Only the spot that backtested as profitable is tracked (Aidan, Dec 16 2026: "only track full game and half bets for situations that we've
found profitable"):
  fr   second-half Over at the last pregame line when a flip is expected and neither team played the night before:
       476-379 (55.7%, +3.7% at the posted odds) from 2024-25 to Dec 15 2026; 236-195 in 2020-21 and 2021-22 (halftime lines)
  fs   the same bet at projected pace under league average + SLOW: 313-235 (57.1%, +6.3%), but 2020-22 showed no pace difference
Price: the best one at his books (MINE), and only at MAXP or better, the usual price in the backtest. Overtime counts.
Tested and dropped Dec 16 2026: first halves either way, normal-game Unders, flipped games with a back-to-back, halftime Unders,
and a CBB-v2-style tempo/injury model for halves. Past half lines can be pulled again with tools/nba_halves_hist.py.

NBA.com refuses GitHub's servers, so each visitor's basket habit is ESTIMATED: last season's final habit, updated after every road game
by its first-half minus second-half points (normal games run +6.7, flipped -4.8, spread 16.4). Right 88.5% of the time in 2024-25 and
88.8% in 2025-26 (about 92% after 12 road games).

  python3 tools/nba_halves.py run STATE.json     one pass: scores, lines, grading, then tools/nba_v2.py. Last output line = seconds to
                                                 wait before the next pass (0 = stop, the next hourly run picks it up)
  python3 tools/nba_halves.py --test             offline checks
Lines: Action Network's public feed (same one Line Shop reads). Scores by quarter: ESPN's scoreboard.
"""
import sys, json, os, math, statistics as st, urllib.request, time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone, timedelta
from zoneinfo import ZoneInfo

ET = ZoneInfo('America/New_York')
AN = 'https://api.actionnetwork.com/web/v2/scoreboard/nba?bookIds={b}&periods=event,firsthalf,secondhalf&date={d}'
ESPN = 'https://site.api.espn.com/apis/site/v2/sports/basketball/nba/scoreboard?dates={}&limit=40'
BOOKS = {'69': 'FanDuel', '68': 'DraftKings', '75': 'BetMGM', '49': 'Caesars', '2988': 'Fanatics', '79': 'bet365', '71': 'BetRivers'}
MINE = ('69', '75', '49', '2988')          # his books with half lines in the feed; the rest only fill in when none of these has the line
MAXP = -115
SLOW = 1.0                      # possessions over league average
KEYS = ('fr', 'fs')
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


def best_over(markets): return best_half(markets, 'over')


def best_half(markets, side):
    """Best second-half Over or Under across the books: (line, odds, book), weighing half a point against the price (.030 win chance a point)."""
    X = []
    for b in BOOKS:
        for m in (((markets or {}).get(b) or {}).get('secondhalf') or {}).get('total') or []:
            if not m.get('is_live') and m.get('side') == side and m.get('value') is not None and 80 <= m['value'] <= 150 and abs(m.get('odds') or 0) >= 100: X.append((float(m['value']), int(m['odds']), b))
    if not X: return None
    mid = st.median(x[0] for x in X); X = [x for x in X if abs(x[0] - mid) <= 4]                  # a line nowhere near the others is a wrong one
    X = [x for x in X if x[2] in MINE] or X
    cost = lambda o: -o / (100 - o) if o < 0 else 100 / (100 + o)
    l, o, b = min(X, key=lambda x: x[0] * (.030 if side == 'over' else -.030) + cost(x[1]))
    return dict(l=l, od=o, bk=BOOKS[b], mid=mid, ok=cost(o) <= cost(MAXP) + 1e-9)


# ---------- paper bets ----------
def units(r, odds):
    """Sized to win 1 unit (Aidan, Dec 22 2026): win +1, loss minus the risk."""
    o = odds or -110
    return 1.0 if r == 'W' else 0.0 if r == 'P' else -round(100 / o if o > 0 else -o / 100, 3)


def pl(side, line, pts, odds):
    r = 'P' if pts == line else 'W' if (pts > line) == (side == 'over') else 'L'
    return r, units(r, odds)


def summary(S):
    rec = {}
    for g in S['games'].values():
        if g.get('r'): g['pl'] = units(g['r'], g.get('od'))                                   # older bets follow the same sizing
    for k in KEYS:
        x = [g for g in S['games'].values() if g.get('r') and (k == 'fr' or g.get('slow'))]; c = lambda r: sum(y['r'] == r for y in x)
        rec[k] = dict(w=c('W'), l=c('L'), p=c('P'), u=round(sum(y['pl'] for y in x), 2))
    S['rec'] = rec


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
        i = g['id']; x = S['games'].get(i)
        if g['state'] == 'pre' and now < g['t'] and g in soon:
            p = habit(g['a'], S['done'], iso(g['t'])); b2b = sum((s, day(g) - timedelta(days=1)) in played for s in (g['h'], g['a']))
            if p >= .5 or b2b: S['games'].pop(i, None); continue
            x = S['games'].setdefault(i, dict(h=g['h'], a=g['a'])); x.update(t=iso(g['t']), p=p)
            if g['h'] in pace and g['a'] in pace: x['slow'] = int(pace[g['h']] + pace[g['a']] < SLOW)
            bt, mk = lines.get((g['a'], g['h']), (None, None))
            q = best_over(mk) if bt and abs(bt - g['t']) < timedelta(hours=12) else None
            if q: x['now'] = q
            if q and q['ok']: x.update(l=q['l'], od=q['od'], bk=q['bk'])                  # the last playable pregame number is the paper bet
        elif x and 'l' not in x: del S['games'][i]                                        # tipped with no playable number: not tracked
        elif x and g.get('h2') is not None and 'r' not in x: x['h2'] = g['h2']; x['r'], x['pl'] = pl('over', x['l'], g['h2'], x['od'])
    gone = {g['id'] for g in games if g['off']}
    for i in [i for i, x in S['games'].items() if i in gone or 'p' not in x or 'b' in x]: del S['games'][i]
    for k in ('priced', 'season', 'habits'): S.pop(k, None)
    summary(S); S['updated'] = iso(now)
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
    assert pl('over', 110.5, 111, -105) == ('W', 1.0) and pl('under', 111, 111, None)[0] == 'P' and pl('under', 100, 111, 125)[1] == -.8 and pl('under', 100, 111, None)[1] == -1.1
    up, dn = ([dict(a=t, t=f'2026-11-{i + 10}', g=x) for i in range(12) for t in ('CHA', 'SAC')] for x in (15, -10))
    assert habit('CHA', []) < .25 and habit('CHA', up) > .85 and habit('SAC', dn) < .15 and habit('SAC', dn, '2026-11-01') > .75
    bk = lambda **L: {b: {'secondhalf': dict(total=[dict(side='over', value=v, odds=o, is_live=False), dict(side='under', value=v, odds=-110, is_live=False)])} for b, (v, o) in ((k[1:], x) for k, x in L.items())}
    q = best_over(bk(_69=(112.5, -115), _75=(112.5, -108), _68=(110.5, -110), _49=(99.5, -110))); assert (q['l'], q['od'], q['bk'], q['ok']) == (112.5, -108, 'BetMGM', True)
    assert best_over(bk(_68=(110.5, -125)))['ok'] is False and best_over({}) is None and best_over(bk(_69=(112.5, -110), _75=(111.5, -115)))['l'] == 111.5
    tip = datetime(2026, 12, 18, 0, 30, tzinfo=timezone.utc); ml = bk(_69=(112.5, -110)); slow = dict(CHA=0, BOS=-1)
    run = lambda S, mins, m, *e, a='CHA', pc=slow: step(S, rb(*e), lambda d: {(a, 'BOS'): (tip, m)}, tip + timedelta(minutes=mins), pc)
    S = {'priced': 1, 'games': {'old': dict(b={})}}; assert run(S, -60, ml, ev()) == 300; x = S['games']['1']; assert set(S['games']) == {'1'} and x['l'] == 112.5 and x['slow'] == 1 and 'priced' not in S
    run(S, -20, bk(_69=(113.5, -130)), ev()); assert x['l'] == 112.5 and x['now']['l'] == 113.5                        # too expensive: keeps the last playable number
    run(S, 65, {}, ev('in', 2, 'STATUS_HALFTIME', ((20, 20), (22, 22)))); assert 'r' not in x
    F = ev('post', 5, 'STATUS_FINAL', ((20, 20, 20, 20, 20), (22, 22, 22, 22, 9)))
    assert run(S, 150, {}, F) == 0 and x['r'] == 'W' and x['h2'] == 113 and S['rec']['fr']['w'] == S['rec']['fs']['w'] == 1
    n = json.dumps(S['games']); run(S, 153, {}, F); assert json.dumps(S['games']) == n and len(S['done']) == 1              # running again changes nothing
    yday = ev('post', 4, 'STATUS_FINAL', ((20,) * 4, (22,) * 4), tip='2026-12-17T00:30Z', a='BOS', h='NY', i='9', ns=True)
    for evs, a_ in (((ev(), yday), 'CHA'), ((ev(a='SAC'),), 'SAC'), ((ev(ns=True),), 'CHA')):                               # back-to-back, normal team, neutral court
        S2 = {}; run(S2, -60, ml, *evs, a=a_); assert not S2['games']
    S3 = {}; run(S3, -60, bk(_69=(112.5, -130)), ev()); assert 'l' not in S3['games']['1']; run(S3, 5, {}, ev('in', 1, 'STATUS_IN_PROGRESS')); assert not S3['games']
    S4 = {}; step(S4, rb(ev()), lambda d: 1 / 0, tip - timedelta(minutes=60)); assert 'err_lines' in S4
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
        V = S.setdefault('v2', {}); nba_v2.track(V, games, now); S.pop('err_v2', None); print('NBA v2:', V['rec'])
        if not wait and (V['board'] or any(now < parse_t(x['t']) for k in ('tot', 'inj', 'half') for x in V[k].values())): wait = 600     # keep shopping prices
    except Exception as e: S['err_v2'] = f'{type(e).__name__}: {e}'[:160]
    json.dump(S, open(path, 'w'), separators=(',', ':'))
    print(f"NBA halves: {len(S['done'])} finished games, {len(S['games'])} tracked, records {S['rec']}", {k: v for k, v in S.items() if k.startswith('err')})
    print(wait)
