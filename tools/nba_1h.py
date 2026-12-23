"""NBA first-half Unders: PAPER tracker, no alerts (Aidan, Dec 23 2026: "Yes paper test"). Nothing here is a bet.

Rule (backtest Dec 23 2026, tools/research/nba_1h_share.py): the middle first-half total across the books divided by the middle
full-game total. At 0.515 or more take the 1H Under: 239-192 (55.5%), +4.6% at the posted prices, 2024-25 to Dec 15 2026
(+12.2%, +2.6%, +1.8% by season). CBB's 0.48 does NOT carry over: 99.9% of NBA games clear it and those Unders lost 5.0%.
The 0.515 cut was picked after seeing the results (0.512+ lost 1.2%, 0.514+ made 1.5%, 0.517+ made 7.2%), so it may be luck.
Unlike CBB, the share is the middle of the books (what was backtested), not one book's own. The paper price is the best of his books
(FanDuel, BetMGM, Caesars, Fanatics), -120 or better and no more than half a point under the middle line.

Same engine as tools/cbb_halves.py: last playable pregame number, graded at halftime, sized to win 1 unit.
  python3 tools/nba_1h.py run STATE.json     one pass. Last output line = seconds to wait (0 = stop)
  python3 tools/nba_1h.py --test             offline checks
"""
import sys, json, os, statistics
from datetime import datetime, timezone, timedelta
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import cbb_halves as C
C.BOOKS = {'69': 'FanDuel', '75': 'BetMGM', '49': 'Caesars', '2988': 'Fanatics'}; C.CLOSERS = tuple(C.BOOKS) + ('68', '79', '71')   # theScore was added for CBB only (Dec 23 2026)

AN = 'https://api.actionnetwork.com/web/v2/scoreboard/nba?bookIds={b}&periods=event,firsthalf&date={d}'
SHARE, MAXP = .515, -120


def middle(mk, period, lo, hi):
    """Middle of the books' pregame totals (the lower one when even), as in the backtest."""
    v = [x[0] for x in (C.pre(mk, b, period, 'over') or C.pre(mk, b, period, 'under') for b in C.CLOSERS) if x and lo <= x[0] <= hi]
    return statistics.median_low(v) if v else None


def best_under(mk):
    fg, h = middle(mk, 'event', 170, 290), middle(mk, 'firsthalf', 85, 150)
    if not fg or not h or h / fg < SHARE - 1e-9: return None
    q = [(b, C.pre(mk, b, 'firsthalf', 'under')) for b in C.BOOKS]
    q = [dict(l=u[0], od=u[1], bk=C.BOOKS[b], fg=fg, mid=h, sh=round(h / fg, 4), ok=C.cost(u[1]) <= C.cost(MAXP) + 1e-9) for b, u in q if u and h - .5 <= u[0] <= h + 4]
    if not q: return None
    return max([x for x in q if x['ok']] or q, key=lambda x: (x['l'], -C.cost(x['od'])))


def closing(mk): return middle(mk, 'firsthalf', 85, 150)


def half_points(st, b):
    """First-half points once the second quarter is over (NBA periods are quarters)."""
    try: per = int(b.get('period') or 0)
    except (TypeError, ValueError): per = 0
    brk = st == 'halftime' or (st in C.LIVE and per == 2 and str(b.get('clock') or '').strip() in ('0:00', '00:00', '0.0'))
    if not (st == 'complete' or brk or (st in C.LIVE and per >= 3)): return None
    q = {x.get('id'): x for x in b.get('linescore') or []}
    try: return sum(int(q[i][s]) for i in (1, 2) for s in ('away_points', 'home_points'))
    except (KeyError, TypeError, ValueError): pass
    hh, ha = b.get('total_home_firsthalf_points'), b.get('total_away_firsthalf_points')
    return int(hh) + int(ha) if hh is not None and ha is not None else None


C.best_under, C.closing, C.half_points = best_under, closing, half_points          # the shared step() and read() use these


def read(j): return C.read(dict(games=[g for g in (j or {}).get('games') or [] if g.get('type') in (None, 'reg')]))


def test():
    def tot(fg, h, od=-110): return {'event': {'total': [dict(side='over', value=fg, odds=-110, is_live=False)]}, 'firsthalf': {'total': [dict(side='under', value=h, odds=od, is_live=False), dict(side='under', value=99, odds=-110, is_live=True)]}}
    def gm(mk, st='scheduled', typ='reg', **b): return dict(id='1', type=typ, start_time='2026-12-24T00:00:00Z', status=st, home_team_id=1, away_team_id=2, teams=[dict(id=1, full_name='Boston Celtics'), dict(id=2, full_name='New York Knicks')], boxscore=b, markets=mk)
    ls = lambda *q: [dict(id=i + 1, away_points=a, home_points=h) for i, (a, h) in enumerate(q)]
    R = lambda *g: read(dict(games=list(g)))
    good = {'69': tot(230, 118.5), '68': tot(230, 118.5), '75': tot(230.5, 119, -118), '49': tot(230, 119.5, -135)}
    q = best_under(good); assert (q['bk'], q['l'], q['mid'], q['sh'], q['ok']) == ('BetMGM', 119, 118.5, .5152, True)       # -135 is too expensive
    assert best_under({'69': tot(230, 118)}) is None and best_under({'68': tot(230, 119)}) is None and best_under({}) is None  # .513; not his book
    assert best_under({'69': tot(230, 117.5), '68': tot(230, 119), '79': tot(230, 119)}) is None                              # his number is well under the middle
    assert half_points('inprogress', dict(period=2, clock='5:00', linescore=ls((30, 30), (10, 10)))) is None
    assert half_points('inprogress', dict(period=2, clock='0:00', linescore=ls((30, 30), (25, 25)))) == 110 and half_points('halftime', {}) is None
    assert half_points('inprogress', dict(period=3, clock='9:00', linescore=ls((30, 30), (25, 25), (5, 5)))) == 110
    assert half_points('complete', dict(period=4, total_home_firsthalf_points=63, total_away_firsthalf_points=54)) == 117
    tip = datetime(2026, 12, 24, tzinfo=timezone.utc); S = {}
    assert C.step(S, R(gm(good)), tip - timedelta(minutes=60)) == 600; x = S['games']['1']; assert x['l'] == 119 and x['bk'] == 'BetMGM'
    assert C.step(S, R(gm(good, 'inprogress', period=2, clock='3:00', linescore=ls((30, 30), (20, 20)))), tip + timedelta(minutes=40)) == 300 and 'r' not in x
    C.step(S, R(gm(good, 'halftime', period=2, linescore=ls((30, 30), (27, 28)))), tip + timedelta(minutes=65)); assert x['r'] == 'W' and x['h1'] == 115 and 'cl' not in x
    C.step(S, R(gm(good, 'complete', period=4, linescore=ls((30, 30), (27, 28), (20, 20), (20, 20)))), tip + timedelta(hours=3)); assert x['cl'] == 118.5 and S['rec']['w'] == 1
    S2 = {}; C.step(S2, R(gm(good)), tip - timedelta(hours=3)); C.step(S2, R(gm({'69': tot(230, 117)})), tip - timedelta(hours=1)); assert not S2['games']
    assert not R(gm(good, typ='pre'))
    print('nba_1h: all checks passed')


if __name__ == '__main__':
    if sys.argv[1] == '--test': test(); sys.exit()
    path = sys.argv[2]; S = json.load(open(path)) if os.path.exists(path) else {}
    now = C.now_utc(); d0 = now.astimezone(C.ET).date(); games = []
    days = sorted({d0.isoformat(), (d0 + timedelta(days=1)).isoformat()} | {x['day'] for x in (S.get('games') or {}).values() if ('r' not in x or 'cl' not in x) and x.get('day')})
    try:
        for d in days: games += read(C.get(AN.format(b=','.join(C.CLOSERS), d=d.replace('-', ''))))
        S.pop('err', None)
    except Exception as e:
        S['err'] = f'{type(e).__name__}: {e}'[:160]; json.dump(S, open(path, 'w'), separators=(',', ':')); print(S['err']); print(0); sys.exit()
    wait = C.step(S, list({g['id']: g for g in games}.values()), now); S['seen'] = len(games)
    json.dump(S, open(path, 'w'), separators=(',', ':'))
    print(f"NBA 1H unders: {len(games)} games read, {len(S['games'])} tracked, record {S['rec']}"); print(wait)
