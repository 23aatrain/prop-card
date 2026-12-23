"""CBB first-half Unders: PAPER tracker, no alerts (Aidan, Dec 17 2026). Nothing here is a bet.

Rule (backtest Dec 17 2026, tools/cbb_halves_hist.py data on the cbb-halves-hist branch): at one book, divide its first-half total by
its own full-game total. At 0.48 or more the book has the first half priced too high; take the 1H Under there.
  FanDuel, DraftKings, bet365 and BetRivers, each on its own closing lines: 1017-784 (56.5%), about +4% at the posted prices
  (median -116), from 2024-25 to Dec 16 2026; positive each season (2025-26 only just). FanDuel alone 546-401 (57.7%).
  Under 0.47 the Under loses; 0.475-0.48 is break-even. Tested and dropped: 1H spreads (the edge was only in the consensus line),
  halftime 2H lines after a big first half, 1H totals by pace, 1H spreads by favorite size, and the NBA basket idea (college teams
  always attack their own bench end in the second half, so nothing changes game to game).
Closing number (Dec 22 2026, for CLV on Potential bets): 'cl' = the middle of the closing 1H totals at FanDuel, BetMGM, Caesars, Fanatics,
DraftKings, bet365 and BetRivers, read from the finished game's board. None = no book had one.
Full-game spread (Dec 23 2026, for the records by spread size on Potential bets): 'sp' = the home team's last pregame full-game spread at the
paper bet's book, else the middle of the books. Tracking only: by game, spreads under 7 went 194-132, 7-14.5 165-148, 15+ 339-281
(tools/research/cbb_1h_by_spread.py), and a gap that big comes up by luck about 9% of the time, so no game is cut for it.
Only his books (FanDuel, BetMGM, Caesars, Fanatics) count; the last playable pregame number at the best of them is the paper bet.

  python3 tools/cbb_halves.py run STATE.json     one pass. Last output line = seconds to wait (0 = stop; the next hourly run picks it up)
  python3 tools/cbb_halves.py --test             offline checks
"""
import sys, json, os, statistics, time, urllib.request
from datetime import datetime, timezone, timedelta
from zoneinfo import ZoneInfo

ET = ZoneInfo('America/New_York')
AN = 'https://api.actionnetwork.com/web/v2/scoreboard/ncaab?bookIds={b}&division=D1&periods=event,firsthalf,secondhalf&date={d}'
BOOKS = {'69': 'FanDuel', '75': 'BetMGM', '49': 'Caesars', '2988': 'Fanatics', '4620': 'theScore'}   # theScore: Aidan, Dec 23 2026 ("Yes"); tools/research/cbb_1h_thescore.py
CLOSERS = tuple(BOOKS) + ('68', '79', '71')          # + DraftKings, bet365, BetRivers: only for the closing number, never a bet
SHARE, MAXP = .48, -130          # 1H total / full-game total at the same book; skip prices worse than -130

now_utc = lambda: datetime.now(timezone.utc)
parse_t = lambda s: datetime.fromisoformat(str(s).replace('Z', '+00:00')).astimezone(timezone.utc)
iso = lambda d: d.strftime('%Y-%m-%dT%H:%M:%SZ')


def get(url, tries=3):
    for k in range(tries):
        try:
            h = {'User-Agent': 'Mozilla/5.0', 'Accept': 'application/json'}
            with urllib.request.urlopen(urllib.request.Request(url, headers=h), timeout=30) as r: return json.load(r)
        except Exception:
            if k == tries - 1: raise
            time.sleep(3)


def pre(mk, b, p, side):
    for m in (((mk or {}).get(b) or {}).get(p) or {}).get('total') or []:
        if not m.get('is_live') and m.get('side') == side and m.get('value') is not None and m.get('odds'): return float(m['value']), int(m['odds'])
    return None


def spread(mk, book=None):
    """Home team's pregame full-game spread at the named book, else the middle of the books. None = no line."""
    v = {}
    for b in CLOSERS:
        for m in (((mk or {}).get(b) or {}).get('event') or {}).get('spread') or []:
            if not m.get('is_live') and m.get('side') == 'home' and m.get('value') is not None: v[BOOKS.get(b, b)] = float(m['value']); break
    return v[book] if book in v else statistics.median_low(v.values()) if v else None


def cost(o): return -o / (100 - o) if o < 0 else 100 / (100 + o)


def best_under(mk):
    """Books whose own 1H/full-game share is SHARE+; the best Under among them (higher line first, then price)."""
    q = []
    for b in BOOKS:
        fg, u = pre(mk, b, 'event', 'over') or pre(mk, b, 'event', 'under'), pre(mk, b, 'firsthalf', 'under')
        if not fg or not u or not 100 <= fg[0] <= 200 or not 40 <= u[0] <= 110: continue
        sh = u[0] / fg[0]
        if sh >= SHARE - 1e-9: q.append(dict(l=u[0], od=u[1], bk=BOOKS[b], fg=fg[0], sh=round(sh, 4), ok=cost(u[1]) <= cost(MAXP) + 1e-9))
    if not q: return None
    ok = [x for x in q if x['ok']] or q
    import cbb_novig                                                  # his four books start the play; Novig can only improve the number
    return cbb_novig.better(max(ok, key=lambda x: (x['l'], -cost(x['od']))), mk)


def closing(mk):
    """Middle of the books' last pregame first-half totals."""
    v = [x[0] for x in (pre(mk, b, 'firsthalf', 'under') or pre(mk, b, 'firsthalf', 'over') for b in CLOSERS) if x and 40 <= x[0] <= 110]
    return statistics.median(v) if v else None


def units(r, odds):
    """Sized to win 1 unit (Aidan, Dec 22 2026): win +1, loss minus the risk."""
    return 1.0 if r == 'W' else 0.0 if r == 'P' else -round(100 / odds if odds > 0 else -odds / 100, 3)


def pl(line, pts, odds):
    r = 'P' if pts == line else 'L' if pts > line else 'W'
    return r, units(r, odds)


LIVE = ('inprogress', 'in_progress', 'halftime')


def half_points(st, b):
    """First-half points once the first half is over (Aidan, Dec 19 2026: grade halftime bets at halftime, not at the final).
    Over = final, halftime, 2nd half or OT under way, or the 1st-half clock at 0:00. Uses Action Network's first-half score, or at the
    break the game score (which is the first half then)."""
    try: per = int(b.get('period') or 0)
    except (TypeError, ValueError): per = 0
    brk = st == 'halftime' or (st in LIVE and per == 1 and str(b.get('clock') or '').strip() in ('0:00', '00:00', '0.0'))
    if not (st == 'complete' or brk or (st in LIVE and per >= 2)): return None
    hh, ha = b.get('total_home_firsthalf_points'), b.get('total_away_firsthalf_points')
    if hh is not None and ha is not None: return int(hh) + int(ha)
    if brk and b.get('total_home_points') is not None and b.get('total_away_points') is not None: return int(b['total_home_points']) + int(b['total_away_points'])
    return None


def read(j):
    out = []
    for g in (j or {}).get('games') or []:
        T = {t['id']: t for t in g.get('teams') or []}; b = g.get('boxscore') or {}
        h, a = (T.get(g.get(k)) or {} for k in ('home_team_id', 'away_team_id'))
        x = dict(id=str(g['id']), t=parse_t(g['start_time']), status=g.get('status'), h=h.get('full_name') or h.get('location'), a=a.get('full_name') or a.get('location'), mk=g.get('markets') or {}, th=h, ta=a)
        h1 = half_points(g.get('status'), b)
        if h1 is not None: x['h1'] = h1
        if g.get('status') == 'complete' and b.get('total_home_points') is not None and b.get('total_away_points') is not None: x['fin'] = int(b['total_home_points']) + int(b['total_away_points'])
        out.append(x)
    return out


def summary(S):
    x = [g for g in S['games'].values() if g.get('r')]
    for g in x: g['pl'] = units(g['r'], g['od'])                                                   # older plays follow the same sizing
    c = lambda r: sum(y['r'] == r for y in x)
    S['rec'] = dict(w=c('W'), l=c('L'), p=c('P'), u=round(sum(y['pl'] for y in x), 2))


def step(S, games, now):
    S.setdefault('games', {})
    for g in games:
        i = g['id']; x = S['games'].get(i)
        if g['status'] in ('postponed', 'cancelled'): S['games'].pop(i, None); continue
        if g['status'] in ('scheduled', 'time-tbd') and now < g['t']:
            q = best_under(g['mk'])
            if not q: S['games'].pop(i, None); continue                                           # fell below the cut before tip (the backtest used closing lines)
            x = S['games'].setdefault(i, dict(h=g['h'], a=g['a'])); x.update(t=iso(g['t']), day=g['t'].astimezone(ET).date().isoformat(), now=q)
            sp = spread(g['mk'], q['bk'])
            if sp is not None: x['sp'] = sp
            if q['ok']: x.update(l=q['l'], od=q['od'], bk=q['bk'], fg=q['fg'], sh=q['sh'])        # last playable pregame number
        elif x and 'l' not in x: del S['games'][i]                                                 # tipped with no playable number
        elif x and g.get('h1') is not None and 'r' not in x: x['h1'] = g['h1']; x['r'], x['pl'] = pl(x['l'], g['h1'], x['od'])
        if x and 'r' in x and 'cl' not in x and g['status'] == 'complete': x['cl'] = closing(g['mk'])
        if x and 'r' in x and 'sp' not in x and g['status'] == 'complete': x['sp'] = spread(g['mk'], x.get('bk'))       # plays from before Dec 23 2026
    summary(S); S['updated'] = iso(now)
    soon = [g['t'] for g in games if g['status'] in ('scheduled', 'time-tbd') and g['t'] > now]
    nxt = min(soon, default=None)
    # a paper play that has tipped but isn't graded yet: check every 5 minutes so it grades at halftime (first halves end ~1 hour in)
    live = [x for x in S['games'].values() if 'l' in x and 'r' not in x and timedelta(0) <= now - parse_t(x['t']) < timedelta(hours=3)]
    if live: return 300
    return 600 if nxt and nxt - now < timedelta(minutes=90) else 0


def test():
    def gm(i='1', st='scheduled', tip='2026-12-18T00:00:00Z', fg=150.5, h1=72.5, od=-110, bk='69', half=None, extra=None):
        mk = {bk: {'event': {'total': [dict(side='over', value=fg, odds=-110, is_live=False)]}, 'firsthalf': {'total': [dict(side='under', value=h1, odds=od, is_live=False), dict(side='under', value=60, odds=-110, is_live=True)]}}}
        mk |= extra or {}
        b = {} if half is None else dict(total_home_firsthalf_points=half[0], total_away_firsthalf_points=half[1])
        return dict(id=i, start_time=tip, status=st, home_team_id=1, away_team_id=2, teams=[dict(id=1, full_name='Duke'), dict(id=2, full_name='UNC')], boxscore=b, markets=mk)
    R = lambda *g: read(dict(games=list(g)))
    assert best_under(R(gm(h1=72))[0]['mk']) is None and best_under(R(gm(h1=72.5))[0]['mk'])['sh'] == .4817           # 72/150.5 = .478
    two = gm(h1=73, extra={'49': {'event': {'total': [dict(side='under', value=150.5, odds=-110, is_live=False)]}, 'firsthalf': {'total': [dict(side='under', value=73.5, odds=-140, is_live=False)]}}})
    q = best_under(R(two)[0]['mk']); assert (q['bk'], q['l']) == ('FanDuel', 73)                                          # -140 is too expensive
    assert best_under(R(gm(bk='68'))[0]['mk']) is None                                                                     # not his book
    assert pl(72.5, 70, -115) == ('W', 1.0) and pl(72, 72, -110)[0] == 'P' and pl(72.5, 80, -110) == ('L', -1.1) and pl(72.5, 80, 125) == ('L', -.8)
    tip = datetime(2026, 12, 18, 0, 0, tzinfo=timezone.utc)
    S = {}; assert step(S, R(gm()), tip - timedelta(minutes=60)) == 600; x = S['games']['1']; assert x['l'] == 72.5 and x['bk'] == 'FanDuel'
    step(S, R(gm(h1=73.5, od=-150)), tip - timedelta(minutes=5)); assert x['l'] == 72.5 and x['now']['l'] == 73.5            # keeps the last playable number
    assert step(S, R(gm(st='inprogress')), tip + timedelta(minutes=30)) == 300 and 'r' not in x                        # 1st half: keep checking
    half = lambda st, **b: dict(gm(st=st), boxscore=b)
    assert read(dict(games=[half('inprogress', period=1, clock='4:12', total_home_points=30, total_away_points=28)]))[0].get('h1') is None
    step(S, R(half('halftime', period=1, total_home_points=35, total_away_points=33)), tip + timedelta(minutes=50)); assert x['r'] == 'W' and x['h1'] == 68
    assert read(dict(games=[half('inprogress', period=1, clock='0:00', total_home_points=40, total_away_points=35)]))[0]['h1'] == 75
    assert read(dict(games=[half('inprogress', period=2, clock='18:40', total_home_points=44, total_away_points=37, total_home_firsthalf_points=40, total_away_firsthalf_points=35)]))[0]['h1'] == 75
    assert read(dict(games=[half('inprogress', period=2, clock='18:40', total_home_points=44, total_away_points=37)]))[0].get('h1') is None   # 2nd half needs the 1H score
    step(S, R(gm(st='complete', half=(35, 33))), tip + timedelta(hours=2)); assert x['r'] == 'W' and S['rec']['w'] == 1
    n = json.dumps(S); step(S, R(gm(st='complete', half=(35, 33))), tip + timedelta(hours=3)); assert json.dumps(S['games']) == json.dumps(json.loads(n)['games'])
    S2 = {}; step(S2, R(gm(od=-150)), tip - timedelta(minutes=60)); assert 'l' not in S2['games']['1']; step(S2, R(gm(st='in_progress')), tip); assert not S2['games']
    S3 = {}; step(S3, R(gm()), tip - timedelta(hours=5)); step(S3, R(gm(h1=70)), tip - timedelta(hours=1)); assert not S3['games']   # dropped below the cut before tip
    assert x['cl'] == 72.5 and closing(R(two)[0]['mk']) == 73.25 and closing({}) is None                                  # live 60 is ignored
    sm = lambda b, v, live=False: {b: {'event': {'spread': [dict(side='home', value=v, is_live=live), dict(side='away', value=-v, is_live=live)]}}}
    assert spread(sm('69', -7.5) | sm('75', -6.5), 'BetMGM') == -6.5 and spread(sm('69', -7.5) | sm('75', -6.5), 'Caesars') == -7.5 and spread(sm('69', 3, True)) is None and spread({}) is None
    withsp = lambda st, v, **k: (lambda g: (g['markets']['69']['event'].update(sm('69', v)['69']['event']), g)[1])(gm(st=st, **k))
    S5 = {}; step(S5, R(withsp('scheduled', -7.5)), tip - timedelta(minutes=30)); assert S5['games']['1']['sp'] == -7.5
    S6 = {'games': {'1': dict(h='Duke', a='UNC', t='2026-12-18T00:00:00Z', day='2026-12-17', l=72.5, od=-110, bk='FanDuel', h1=68, r='W', pl=1.0, cl=72.5)}}
    step(S6, R(withsp('complete', 16.5, half=(35, 33))), tip + timedelta(days=5)); assert S6['games']['1']['sp'] == 16.5 and S6['games']['1']['l'] == 72.5   # older plays get filled in
    print('cbb_halves: all checks passed'); import cbb_halves_more; cbb_halves_more.test(); import cbb_novig; cbb_novig.test(); import cbb_1h_alerts; cbb_1h_alerts.test()


if __name__ == '__main__':
    if sys.argv[1] == '--test': test(); sys.exit()
    path = sys.argv[2]; S = json.load(open(path)) if os.path.exists(path) else {}
    now = now_utc(); d0 = now.astimezone(ET).date()
    open_days = {x['day'] for x in (S.get('games') or {}).values() if ('r' not in x or 'cl' not in x or 'sp' not in x) and x.get('day')}
    import cbb_halves_more as M                                       # moving-cutoff 1H Unders and 2H Overs, saved alongside
    open_days |= M.open_days(S); days = sorted({d0.isoformat(), (d0 + timedelta(days=1)).isoformat()} | open_days)
    games = []
    try:
        for d in days: games += read(get(AN.format(b=','.join(CLOSERS + (M.OPENER,)), d=d.replace('-', ''))))
        S.pop('err', None)
    except Exception as e:
        S['err'] = f'{type(e).__name__}: {e}'[:160]; json.dump(S, open(path, 'w'), separators=(',', ':')); print(S['err']); print(0); sys.exit()
    games = list({g['id']: g for g in games}.values())
    try:
        import cbb_novig
        fn = (S.get('fn') or {}).get('games') or {}
        print('novig first-half prices on', cbb_novig.attach(sys.modules[__name__], games, lambda g: g['id'] in fn or best_under(g['mk']) or M.pick(sys.modules[__name__], 'mv', g['mk']), now), 'plays'); S.pop('err_nv', None)
    except Exception as e: S['err_nv'] = f'{type(e).__name__}: {e}'[:160]; print('novig', S['err_nv'])
    wait = step(S, games, now)
    try:
        w = M.track(sys.modules[__name__], S, games, now); S.pop('err_more', None); print('moving cutoff', S['mv']['rec'], '2H overs', S['so']['rec'], 'first number', S['fn']['rec'])
        wait = min(x for x in (wait, w) if x) if wait or w else 0
        import cbb_1h_alerts
        print('discord', cbb_1h_alerts.run(sys.modules[__name__], S, games, now), 'sent')
        # look every 10 minutes from five hours before a tip, so early looks go out while the number is still there (Dec 23 2026)
        if not wait and any(g['status'] in ('scheduled', 'time-tbd') and timedelta(0) < g['t'] - now <= timedelta(hours=5) for g in games): wait = 600
        print('model totals tagged', M.tag(sys.modules[__name__], S, games, M.model_rows(sys.modules[__name__], now), now))
    except Exception as e: S['err_more'] = f'{type(e).__name__}: {e}'[:160]; print(S['err_more'])
    json.dump(S, open(path, 'w'), separators=(',', ':'))
    print(f"CBB 1H unders: {len(S['games'])} tracked, record {S['rec']}"); print(wait)
