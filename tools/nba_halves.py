"""NBA first-half / second-half totals: PAPER tracker (Aidan, Dec 16 2026: "paper-only with no alerts"). Nothing here is a bet.

Idea: the visitor picks which basket it attacks first, and the benches sit at opposite ends. "Normal" = the visitor attacks its own
bench end in the first half (so the home team does too): more first-half points, fewer after halftime. "Flipped" is the reverse.
Fit on 3,688 games (2023-24 to 2025-26) with closing totals:
  first half            = total/2 - 2.27 + 4.71 x normal     (each season: 4.5, 4.7, 4.8)
  second half, with OT  = total/2 + 3.92 - 6.74 x normal     (each season: -6.9, -5.4, -7.9)
A team's last three road choices called its next one 92% of the time.

  python3 tools/nba_halves.py run STATE.json     one pass: finished games, lines, live games, grading. Last output line = seconds to
                                                 wait before the next pass (0 = nothing on soon, stop)
  python3 tools/nba_halves.py --test             offline checks

Lines: Action Network's public feed (same one Line Shop reads). Baskets and scores: NBA.com play-by-play (shot x position).
Paper tests, fixed before any result came in (Dec 16 2026), 1 unit each at the logged odds (-110 when the feed has none):
  h1   first half, model EDGE+ points from the last pregame line         h2  second half, same, at the first line seen at halftime
  b1   first half, basket side in every game (normal Over, flipped Under)   b2  second half, the other way round
  spot second-half Under in a normal game with a halftime margin of 3 or less, or a first half 10+ points under half the total
"""
import sys, json, os, math, statistics as st, urllib.request, time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone, timedelta
from zoneinfo import ZoneInfo

ET = ZoneInfo('America/New_York')
AN = 'https://api.actionnetwork.com/web/v2/scoreboard/nba?bookIds={b}&periods=event,firsthalf,secondhalf&date={d}'
SCHED = 'https://cdn.nba.com/static/json/staticData/scheduleLeagueV2.json'
PBP = 'https://cdn.nba.com/static/json/liveData/playbyplay/playbyplay_{}.json'
BOOKS = {'69': 'FanDuel', '68': 'DraftKings', '75': 'BetMGM', '49': 'Caesars', '2988': 'Fanatics', '79': 'bet365', '71': 'BetRivers'}
FIT = dict(h1=(-2.27, 4.71), h2=(3.92, -6.74))
EDGE = 1.5
HIT = .92                       # how often the last-three-road-games call is right
ESPN = {'GSW': 'GS', 'NOP': 'NO', 'NYK': 'NY', 'SAS': 'SA', 'UTA': 'UTAH', 'WAS': 'WSH'}        # codes the page uses
ALIAS = {'PHO': 'PHX', 'BRK': 'BKN', 'CHO': 'CHA', 'NOR': 'NO', 'GSW': 'GS', 'NOP': 'NO', 'NYK': 'NY', 'SAS': 'SA', 'UTA': 'UTAH', 'WAS': 'WSH'}
# End the visitor's own bench is at, in NBA.com shot coordinates (R = x over 50), worked out from 2025-26. Rechecked every pass.
ARENA_R = {'CHI', 'MEM', 'MIA', 'MIL', 'MIN', 'OKC', 'ORL', 'PHI', 'SAC'}
# last season's final three road choices (1 = normal), used until a team has road games this season
LAST = {t: [1, 1, 1] for t in 'ATL BKN BOS DAL DET LAL MEM MIA MIL NY ORL PHI PHX POR SAC SA WSH'.split()}
LAST |= {t: [0, 0, 0] for t in 'CHA CHI CLE DEN GS HOU IND LAC TOR UTAH'.split()}
LAST |= {'MIN': [0, 1, 0], 'OKC': [0, 1, 0], 'NO': [1, 0, 1]}

code = lambda t: ESPN.get(t, t)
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


# ---------- play-by-play ----------
def read_pbp(j, home_id):
    """-> dict(right: visitor attacks the x>50 end in the first half (None until clear), h1, reg2, final, margin, period, half, over)"""
    acts = (j.get('game') or {}).get('actions') or []
    votes, sc, per, ended, over = [], {}, 0, set(), False
    for a in acts:
        p = int(a.get('period') or 0); per = max(per, p)
        try: sc[p] = (int(a['scoreHome']), int(a['scoreAway']))
        except (KeyError, TypeError, ValueError): pass
        typ, sub = a.get('actionType'), a.get('subType')
        if typ == 'period' and sub == 'end': ended.add(p)
        if typ == 'game' and sub == 'end': over = True
        if typ in ('2pt', '3pt') and a.get('x') is not None and 1 <= p <= 4 and abs(float(a['x']) - 50) > 5:
            r = float(a['x']) > 50
            if a.get('teamId') == home_id: r = not r          # the home team attacks the other end
            votes.append(r if p <= 2 else not r)
    n, r = len(votes), sum(votes)
    right = None if n < 4 or max(r, n - r) < .9 * n else r > n / 2
    last = lambda p: next((sc[q] for q in range(p, 0, -1) if q in sc), None)
    out = dict(right=right, period=per, half=2 in ended and per <= 2, over=over, h1=None, h2=None, margin=None, final=None)
    if 2 in ended or per > 2:
        s2 = last(2); out['h1'], out['margin'] = sum(s2), abs(s2[0] - s2[1])
    if over:
        f = last(per); out['final'] = list(f); out['h2'] = sum(f) - out['h1']
    return out


# ---------- baskets ----------
def arena_sides(done):
    """Start from last season's bench ends; flip an arena only if this season's visitors clearly say so."""
    side = {g['h']: g['h'] in ARENA_R for g in done}
    for _ in range(4):
        hab = {}
        for g in done: hab.setdefault(g['a'], []).append(g['r'] == side[g['h']])
        for h in side:
            ll = 10 if side[h] == (h in ARENA_R) else -10
            for g in done:
                if g['h'] != h: continue
                x = hab[g['a']]; me = g['r'] == side[h]
                p = min(.95, max(.05, (sum(x) - me + 1) / (len(x) + 1)))          # this visitor's habit in its other games
                ll += math.log(p / (1 - p)) * (1 if me else -1)
            if ll < 0: side[h] = not side[h]
    return side


def habit(team, done, before=None):
    x = [g['n'] for g in done if g['a'] == team and (before is None or g['t'] < before)]
    return (LAST.get(team, [1, 1, 1]) + x)[-3:]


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
    if L and t and g.get('n') is not None:
        s = 'under' if g['n'] else 'over'
        b['b2'] = dict(s=s, l=L['l'], od=odds(L, s))
        e = g['m2'] - L['l']
        if abs(e) >= EDGE: s = 'over' if e > 0 else 'under'; b['h2'] = dict(s=s, l=L['l'], od=odds(L, s), e=round(e, 1))
        if g['n'] and g.get('h1') is not None and (g['margin'] <= 3 or g['h1'] < t / 2 - 10):
            b['spot'] = dict(s='under', l=L['l'], od=L.get('u'))
    for k, x in b.items():
        pts = g.get('h1') if k in ('b1', 'h1') else g.get('h2')
        if pts is not None: x['r'], x['pl'] = pl(x['s'], x['l'], pts, x['od'])
    return b


def summary(S):
    G = list(S['games'].values()); rec = {}
    for k in ('h1', 'h2', 'b1', 'b2', 'spot'):
        x = [g['b'][k] for g in G if (g.get('b') or {}).get(k, {}).get('r')]
        c = lambda r: sum(y['r'] == r for y in x)
        rec[k] = dict(w=c('W'), l=c('L'), p=c('P'), u=round(sum(y['pl'] for y in x), 2))
    # share of the basket effect already in the books' lines: their normal-minus-flipped gap over the model's
    priced = {}
    for k, ln, f in (('h1', 'l1', 'p'), ('h2', 'l2', 'n')):
        a, b = ([g[ln]['l'] - g['tot'] / 2 for g in G if g.get(ln) and g.get('tot') and g.get(f) is not None and (g[f] > .5) == w] for w in (True, False))
        if len(a) >= 15 and len(b) >= 15: priced[k] = dict(pct=round(100 * (st.mean(a) - st.mean(b)) / (FIT[k][1] * (2 * HIT - 1 if k == 'h1' else 1))), n=len(a) + len(b))
        else: priced[k] = dict(pct=None, n=len(a) + len(b))
    D = S['done']; av = lambda k, w: round(st.mean(d[k] for d in D if d['n'] == w), 1) if any(d['n'] == w for d in D) else None
    S['season'] = dict(n=len(D), normal=sum(d['n'] for d in D), h1=[av('h1', 1), av('h1', 0)], h2=[av('h2', 1), av('h2', 0)],
                       called=[sum(d['c'] for d in D if 'c' in d), sum('c' in d for d in D)])
    S['rec'], S['priced'] = rec, priced


def relabel(S):
    """Normal / flipped for every finished game, and whether the last-three call made beforehand was right."""
    D = S['done'] = sorted(S['done'], key=lambda d: (d['t'], d['id'])); side = arena_sides(D); S['side'] = {h: 'R' if v else 'L' for h, v in side.items()}
    hist = {}
    for d in D:
        d['n'] = int(d['r'] == side[d['h']]); x = (LAST.get(d['a'], [1, 1, 1]) + hist.get(d['a'], []))[-3:]
        d['c'] = int((sum(x) >= 2) == bool(d['n'])); hist.setdefault(d['a'], []).append(d['n'])
    return side


def step(S, sched, pbp, brd, now):
    """One pass. sched: list of games; pbp(gid) and brd(days) read the feeds."""
    errs = []
    S.setdefault('games', {}); S.setdefault('done', []); have = {d['id'] for d in S['done']}
    reg = [g for g in sched if not g['neutral']]
    # finished games: read the basket and the half scores (first run reads the whole season)
    due = [g for g in reg if g['id'] not in have and g['t'] < now - timedelta(minutes=125 if g['status'] != 3 else 0)]
    def one(g):
        try: return g, read_pbp(pbp(g['id']), g['hid'])
        except Exception as e: return g, e
    with ThreadPoolExecutor(8) as ex: res = list(ex.map(one, due))
    live = {}
    for g, r in res:
        if isinstance(r, Exception): errs.append(r); continue
        live[g['id']] = r
        if r['over'] and r['right'] is not None:
            S['done'].append(dict(id=g['id'], t=iso(g['t']), h=g['h'], a=g['a'], r=int(r['right']), h1=r['h1'], h2=r['h2']))
    side = relabel(S); ended = {d['id']: d for d in S['done']}
    if due and len(errs) > len(due) / 2: S['err_pbp'] = f'{type(errs[0]).__name__}: {errs[0]}'[:160]
    else: S.pop('err_pbp', None)
    # games to price: today and tomorrow, plus anything still open
    soon = [g for g in reg if now - timedelta(hours=5) < g['t'] < now + timedelta(hours=30)]
    lines = {}
    if soon:
        d0 = now.astimezone(ET)
        days = sorted({g['t'].astimezone(ET).date() for g in soon})
        try: lines = brd(days); S['lines_at'] = iso(now); S.pop('err_lines', None)
        except Exception as e: S['err_lines'] = f'{type(e).__name__}: {e}'[:160]
    for g in soon:
        x = S['games'].setdefault(g['id'], dict(h=g['h'], a=g['a'], t=iso(g['t'])))
        x['t'] = iso(g['t'])
        bt, mk = lines.get((g['a'], g['h']), (None, None))
        if bt and abs(bt - g['t']) > timedelta(hours=12): mk = None
        if now < g['t']:
            hb = habit(g['a'], S['done']); x['call'], x['last3'] = int(sum(hb) >= 2), hb
            x['p'] = HIT if x['call'] else round(1 - HIT, 2)
            full, h1 = total_at(mk, 'event'), total_at(mk, 'firsthalf')
            if full: x['tot'] = full['l']
            if h1: x.setdefault('open1', h1['l']); x['l1'] = h1
        else:
            r = live.get(g['id'])
            if r is None and g['id'] not in ended:
                try: r = read_pbp(pbp(g['id']), g['hid'])
                except Exception as e: errs.append(e); r = None
            if r:
                if r['right'] is not None: x['n'] = int(r['right'] == side.get(g['h'], g['h'] in ARENA_R))
                x['per'] = r['period']
                for k in ('h1', 'margin'):
                    if r[k] is not None: x[k] = r[k]
                if r['half'] and not r['over']:                       # halftime: second-half line, else the live total minus the first half
                    L = total_at(mk, 'secondhalf') or total_at(mk, 'secondhalf', live=True)
                    if L: L['src'] = '2H line'
                    else:
                        L = total_at(mk, 'event', live=True)
                        if L: L = dict(L, l=L['l'] - x['h1'], lo=L['lo'] - x['h1'], hi=L['hi'] - x['h1'], src='live total')
                    if L and 70 <= L['l'] <= 160: x.setdefault('l2', L); x['l2c'] = L['l']
        if x.get('tot') and x.get('p') is not None: x['m1'] = round(project(x['tot'], 'h1', x['p']), 1)
        if x.get('tot') and x.get('n') is not None: x['m2'] = round(project(x['tot'], 'h2', x['n']), 1)
    for gid, x in list(S['games'].items()):
        d = ended.get(gid)
        if d: x.update(h1=d['h1'], h2=d['h2'], n=d['n'], fin=1); x.pop('per', None)
        x['b'] = bets(x)
        if parse_t(x['t']) < now - timedelta(days=2) and not x.get('l1') and not x.get('l2'): del S['games'][gid]     # never had a line
    summary(S); S['updated'] = iso(now)
    openg = [g for g in soon if g['id'] not in ended and g['t'] <= now and now - g['t'] < timedelta(hours=4)]
    if openg:
        return 45 if any(S['games'][g['id']].get('per') == 2 for g in openg) else 180
    nxt = min((g['t'] for g in soon if g['t'] > now), default=None)
    return 300 if nxt and nxt - now < timedelta(minutes=75) else 0


def load_sched(j):
    out = []
    for d in j['leagueSchedule']['gameDates']:
        for g in d['games']:
            if str(g['gameId'])[:3] not in ('002', '004', '005') or not (g.get('homeTeam') or {}).get('teamTricode'): continue
            out.append(dict(id=g['gameId'], t=parse_t(g['gameDateTimeUTC']), h=code(g['homeTeam']['teamTricode']), a=code(g['awayTeam']['teamTricode']),
                            hid=g['homeTeam']['teamId'], status=int(g.get('gameStatus') or 1), neutral=bool(g.get('isNeutral'))))
    return out


def test():
    def game(right, over=True, per=4):
        A = []
        for p in range(1, per + 1):
            for i in range(6):
                vis = i % 2; r = right if p <= 2 else not right
                A.append(dict(period=p, actionType='2pt', teamId=2 if vis else 1, x=90 if r == bool(vis) else 10, scoreHome=str(20 * p), scoreAway=str(22 * p)))
            if p < per or over: A.append(dict(period=p, actionType='period', subType='end', scoreHome=str(20 * p), scoreAway=str(22 * p)))
        if over: A.append(dict(period=per, actionType='game', subType='end', scoreHome=str(20 * per), scoreAway=str(22 * per)))
        return dict(game=dict(actions=A))
    r = read_pbp(game(True), 1); assert r['right'] is True and r['h1'] == 84 and r['h2'] == 84 and r['over'] and r['margin'] == 4
    assert read_pbp(game(False), 1)['right'] is False
    h = game(True, per=2); h['game']['actions'] = [a for a in h['game']['actions'] if a['actionType'] != 'game']
    r = read_pbp(h, 1); assert r['half'] and not r['over'] and r['h1'] == 84
    assert read_pbp(game(True, per=5), 1)['h2'] == 126                      # overtime counts in the second half
    assert pl('over', 110.5, 111, -105) == ('W', .952) and pl('under', 111, 111, None)[0] == 'P' and pl('under', 100, 111, 120)[1] == -1
    mk = lambda v, per, live=False: {per: dict(total=[dict(side='over', value=v, odds=-112, is_live=live), dict(side='under', value=v, odds=-108, is_live=live)])}
    M = {'69': {**mk(230.5, 'event'), **mk(115.5, 'firsthalf')}, '68': {**mk(231.5, 'event'), **mk(116.5, 'firsthalf')}, '75': mk(231.5, 'event')}
    assert total_at(M, 'event')['l'] == 231.5 and total_at(M, 'firsthalf')['n'] == 2 and total_at(M, 'secondhalf') is None
    # a full night: pregame, first half, halftime, final
    tip = datetime(2026, 12, 18, 0, 30, tzinfo=timezone.utc); g = dict(id='1', t=tip, h='BOS', a='CHA', hid=1, status=1, neutral=False); S = {}
    feed = {'p': None}; run = lambda mins, m, gg=g: step(S, [gg], lambda i: feed['p'], lambda d: {('CHA', 'BOS'): (tip, m)}, tip + timedelta(minutes=mins))
    assert run(-60, M) == 300; x = S['games']['1']; assert x['call'] == 0 and x['m1'] == round(231.5 / 2 - 2.27 + 4.71 * .08, 1) and x['b']['h1']['s'] == 'under'
    a = game(True, over=False, per=2); feed['p'] = a                       # BOS: visitor bench end is the low-x end, so x>50 = flipped
    assert run(30, {}) == 45 and x['n'] == 0 and 'l2' not in x and x['l1']['l'] == 115.5
    feed['p'] = h; run(65, {'69': mk(112.5, 'secondhalf')}); assert x['l2']['l'] == 112.5 and x['b']['h2']['s'] == 'over' and 'spot' not in x['b']
    run(66, {'69': mk(113.5, 'secondhalf')}); assert x['l2']['l'] == 112.5 and x['l2c'] == 113.5
    feed['p'] = game(True); run(150, {}); assert x['fin'] and x['b']['h1']['r'] == 'W' and x['b']['h2']['r'] == 'L' and S['rec']['h1']['w'] == 1
    n = json.dumps(S['games']); run(153, {}); assert json.dumps(S['games']) == n and len(S['done']) == 1        # running again changes nothing
    S2 = {}; step(S2, [g], lambda i: None, lambda d: 1 / 0, tip - timedelta(minutes=60)); assert 'err_lines' in S2
    print('nba_halves: all checks passed')


if __name__ == '__main__':
    if sys.argv[1] == '--test': test(); sys.exit()
    path = sys.argv[2]; S = json.load(open(path)) if os.path.exists(path) else {}
    try: sched = load_sched(get(SCHED)); S.pop('err_sched', None)
    except Exception as e:
        S['err_sched'] = f'{type(e).__name__}: {e}'[:160]; json.dump(S, open(path, 'w'), separators=(',', ':')); print(S['err_sched']); print(0); sys.exit()
    wait = step(S, sched, lambda i: get(PBP.format(i)), board, now_utc())
    json.dump(S, open(path, 'w'), separators=(',', ':'))
    print(f"NBA halves: {len(S['done'])} finished games, {len(S['games'])} tracked, records {S['rec']}", {k: v for k, v in S.items() if k.startswith('err')})
    print(wait)
