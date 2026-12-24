"""Two more CBB half PAPER tests, saved in the same halves.json as tools/cbb_halves.py (Aidan, Dec 23 2026: "Yes"). No alerts, not bets.
tools/cbb_halves.py runs track() after its own pass and keeps the plain 48% rule unchanged, so the three can be compared.

  mv   1H Under, cutoff that moves with the spread. Late fouling adds second-half points in close games, so the normal first-half share
       of the final score is NORM[0] + NORM[1] * spread (46.5% at pick'em, 47.0% at 10, 47.7% at 25; 13,200 games). The play is the
       1H Under at a book whose own 1H share is OVER or more above that. Backtest, one a game, normal share fitted on the other seasons:
       415-281 (59.6%), +10.1%; +10.6%, +10.7%, +8.0% by season. The 1.2 was picked after seeing the results.
  so   2H Over at the pregame line when that book's 1H total is 48%+ of its full-game total (the same mispricing from the other side, not a
       separate edge). 181-129 (58.4%), +9.7%; spreads of 8.5+ 143-97. Graded on everything after halftime, overtime included.
       The feed marks some in-game 2H numbers as pregame, so a 2H line must sit within NEAR points of full game minus 1H at the same book.
  fn   First number (Dec 23 2026, from "What about at opening because the lines unders tend to move in our favor"): the moving-cutoff play
       at the number and price where the tracker first saw it pass at a playable price, up to a day ahead. It is kept even if the game stops
       passing before tip (mv drops those). m0 = the middle of the books then, cl = the middle at the last look before tip, so m0 - cl is
       how far the line really moved. No backtest: the saved history only has openers and closers. At the openers the rule lost 4.1%.
AT HIS BOOKS ONLY (FanDuel, BetMGM, Caesars, Fanatics; tools/research/cbb_1h_how_to_bet.py), the numbers the page shows: mv 249-182 (57.8%,
+7.6%; -0.7%, +20.7%, +2.9% by season), flat 48% 442-356 (55.4%, +3.2%), so 291-237 (55.1%, +3.4%). The higher figures above also used
DraftKings, bet365 and BetRivers, where he can't bet. theScore added Dec 23 2026 (saved lines start in 2025-26): mv with it 344-235 (59.4%, +10.4%), flat 48% 551-431 (56.1%, +4.3%).
"Another book agrees" was tested and turned down (Dec 23 2026).
"Model agrees" (Dec 23 2026: "Yes track it"): tag() saves the totals model v2 projection (mt) on both 1H Under rules' plays, with
ag = 1 when it is under the full-game total of the play, 0 when it is over. The model starts from the opener, as in tools/totals/paper.py.
Backtest on 2024-25 and 2025-26, each graded by a model fitted on the other season: moving cutoff 113-57 (66.5%) when it agreed, 201-142
(58.6%) when not; flat 48% 186-136 and 287-248. A gap that size comes up by luck about 11% (moving) and 25% (flat) of the time, so it
only splits the records and drops no play. Plays that tipped before the tag existed have none.
Research: tools/research/cbb_late_fouls.py, cbb_1h_model_agree.py.       python3 tools/cbb_halves_more.py --test
"""
import sys, os, statistics
from datetime import datetime, timezone, timedelta
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

NORM, CAP, OVER, SHARE, NEAR, MAXP = (.4652, .000492), 30, .012, .48, 1.5, -130
KEYS = ('mv', 'so', 'fn')
MODEL = 'https://raw.githubusercontent.com/23aatrain/prop-card/main/cbb-data/model_totals.json?t={}'
OPENER = '30'                                                   # Action Network's opening line, which the model starts from


def normal(sp): return NORM[0] + NORM[1] * min(abs(sp), CAP)


def book_lines(C, mk, b):
    """This book's pregame full-game total, 1H total and spread, or None."""
    fg = C.pre(mk, b, 'event', 'over') or C.pre(mk, b, 'event', 'under'); u = C.pre(mk, b, 'firsthalf', 'under')
    if not fg or not u or not 100 <= fg[0] <= 200 or not 40 <= u[0] <= 110: return None
    sp = next((float(m['value']) for m in (((mk.get(b) or {}).get('event') or {}).get('spread') or []) if not m.get('is_live') and m.get('side') == 'home' and m.get('value') is not None), None)
    return dict(fg=fg[0], u=u, sp=sp, sh=u[0] / fg[0])


AGREE = {'68': 'DraftKings', '79': 'bet365', '71': 'BetRivers'}       # count toward how many books pass, never a bet or a trigger


def passing(C, mk):
    """Every book, his or not, whose own lines pass the moving cutoff (Aidan, Dec 23 2026). Backtest of the Discord plays: one book 149-109
    (57.8%), two or more 110-54 (67.1%); tools/research/cbb_1h_best_indicator.py."""
    return [n for b, n in {**C.BOOKS, **AGREE}.items() for L in [book_lines(C, mk or {}, b)] if L and L['sp'] is not None and L['sh'] - normal(L['sp']) >= OVER - 1e-9]


def pick(C, k, mk):
    q = []
    for b, name in C.BOOKS.items():
        L = book_lines(C, mk or {}, b)
        if not L: continue
        if k == 'mv':
            if L['sp'] is None or L['sh'] - normal(L['sp']) < OVER - 1e-9: continue
            p = L['u']
        else:
            p = C.pre(mk, b, 'secondhalf', 'over')
            if L['sh'] < SHARE - 1e-9 or not p or abs(p[0] - (L['fg'] - L['u'][0])) > NEAR: continue
        q.append(dict(l=p[0], od=p[1], bk=name, fg=L['fg'], sh=round(L['sh'], 4), sp=L['sp'], ok=C.cost(p[1]) <= C.cost(MAXP) + 1e-9) | (dict(nm=round(normal(L['sp']), 4)) if k == 'mv' else {}))
    if not q: return None
    s = 1 if k == 'mv' else -1                                  # Unders want the higher line, Overs the lower one, then the better price
    p = max([x for x in q if x['ok']] or q, key=lambda x: (s * x['l'], -C.cost(x['od'])))
    if k == 'so': return p
    p = p | dict(trig=[x['bk'] for x in q], ps=passing(C, mk))                      # every book whose own lines pass
    import cbb_novig as V
    # The percentage says whether to bet; the bet itself goes on the best number at any of his books, passing or not (Aidan, Dec 23 2026: "why bet
    # an under at one book that's 79.5 instead of 80.5"). Within NEAR points of the play, so one bad line in the feed can't take over.
    v = lambda l, o: l * V.PT - V.be(o)
    O = [(*L['u'], n) for b, n in C.BOOKS.items() for L in [book_lines(C, mk or {}, b)] if L and abs(L['u'][0] - p['l']) <= V.NEAR and C.cost(L['u'][1]) <= C.cost(MAXP) + 1e-9]
    p['by'] = p['bk']                                             # the book whose percentage is shown
    if O and p['ok']:
        l, o, n = max(O, key=lambda x: v(x[0], x[1]))
        if v(l, o) > v(p['l'], p['od']) + 1e-9: p = p | dict(l=l, od=o, bk=n)
    return V.better(p, mk)


def best_now(C, mk):
    """Best 1H Under at his books right now, whether or not the game still passes."""
    q = [(L['u'], name) for b, name in C.BOOKS.items() for L in [book_lines(C, mk or {}, b)] if L]
    if not q: return None
    u, name = max(q, key=lambda x: (x[0][0], -C.cost(x[0][1])))
    import cbb_novig
    return cbb_novig.better(dict(l=u[0], od=u[1], bk=name), mk)


def middle(C, k, mk):
    """Middle of the books' pregame lines. Kept from the last pass before tip, because the feed later mixes in halftime numbers."""
    v = []
    for b in C.CLOSERS:
        L = book_lines(C, mk or {}, b)
        if not L: continue
        p = L['u'] if k != 'so' else C.pre(mk, b, 'secondhalf', 'over')
        if p and (k != 'so' or abs(p[0] - (L['fg'] - L['u'][0])) <= NEAR): v.append(p[0])
    return statistics.median(v) if v else None


def track(C, S, games, now):
    """One pass over both tests. Returns seconds to wait (0 = nothing pending)."""
    wait = 0
    for k in KEYS:
        G = S.setdefault(k, {}).setdefault('games', {})
        for g in games:
            i = g['id']; x = G.get(i)
            if g['status'] in ('postponed', 'cancelled'): G.pop(i, None); continue
            if g['status'] in ('scheduled', 'time-tbd') and now < g['t']:
                if k == 'fn':
                    m = middle(C, k, g['mk'])
                    if not x:
                        q = pick(C, 'mv', g['mk'])
                        if not q or not q['ok']: continue
                        x = G[i] = dict(h=g['h'], a=g['a'], t0=C.iso(now), m0=m) | {n: v for n, v in q.items() if n != 'ok' and v is not None}
                    x.update(t=C.iso(g['t']), day=g['t'].astimezone(C.ET).date().isoformat(), still=int(bool(pick(C, 'mv', g['mk']))))
                    if m is not None: x['cl'] = m
                    b = best_now(C, g['mk'])
                    if b: x['now'] = b
                    continue
                q = pick(C, k, g['mk'])
                if not q: G.pop(i, None); continue
                x = G.setdefault(i, dict(h=g['h'], a=g['a'])); x.update(t=C.iso(g['t']), day=g['t'].astimezone(C.ET).date().isoformat(), now=q, hs=(g.get('th') or {}).get('location') or g['h'], **{'as': (g.get('ta') or {}).get('location') or g['a']})
                m = middle(C, k, g['mk'])
                if m is not None: x['cl'] = m
                if q['ok']: x.pop('via', None); x.update({n: v for n, v in q.items() if n != 'ok' and v is not None})
            elif x and 'l' not in x: del G[i]
            elif x and 'r' not in x:
                h1, fin = g.get('h1'), g.get('fin'); pts = h1 if k != 'so' else None if h1 is None or fin is None else fin - h1
                if pts is None: continue
                r, _ = C.pl(x['l'], pts, x['od'])
                if k == 'so': r = {'W': 'L', 'L': 'W'}.get(r, r)
                x.update(pts=pts, r=r, pl=C.units(r, x['od']))
        D = [x for x in G.values() if x.get('r')]; c = lambda r: sum(x['r'] == r for x in D)
        S[k]['rec'] = dict(w=c('W'), l=c('L'), p=c('P'), u=round(sum(x['pl'] for x in D), 2))
        if k != 'so' and any('l' in x and 'r' not in x and timedelta(0) <= now - C.parse_t(x['t']) < timedelta(hours=3) for x in G.values()): wait = 300
    return wait


def model_rows(C, now):
    """Upcoming games' totals-model inputs, written by the daily totals job."""
    return C.get(MODEL.format(int(now.timestamp()) // 600)).get('games') or []


def tag(C, S, games, rows, now):
    """Save the model's full-game total on each upcoming 1H Under play, and whether it is under that play's full-game total."""
    from cbb_bet_alerts import team_is
    from totals.paper import v2_pred
    n = 0
    for g in games:
        if not (g['status'] in ('scheduled', 'time-tbd') and now < g['t']): continue
        X = [x for x in (S.get('games', {}).get(g['id']), S.get('mv', {}).get('games', {}).get(g['id'])) if x]
        if not X: continue
        day = g['t'].astimezone(C.ET).date().isoformat(); h, a = g['th'], g['ta']
        m = next((m for m in rows if m.get('date') == day and ((team_is(h, m['home']) and team_is(a, m['away'])) or (team_is(h, m['away']) and team_is(a, m['home'])))), None)
        op = C.pre(g['mk'], OPENER, 'event', 'over') or C.pre(g['mk'], OPENER, 'event', 'under')
        mt = round(op[0] + v2_pred(m, op[0]), 1) if m and op else None
        for x in X:
            if mt is not None: x['mt'] = mt; n += 1
            fg = x.get('fg') or (x.get('now') or {}).get('fg')
            if x.get('mt') is None or not fg or x['mt'] == fg: x.pop('ag', None)
            else: x['ag'] = int(x['mt'] < fg)
    return n


def open_days(S): return {x['day'] for k in KEYS for x in ((S.get(k) or {}).get('games') or {}).values() if 'r' not in x and x.get('day')}


def test():
    import cbb_halves as C
    def bk(fg, h1, h2, sp, u=-110, o=-110):
        T = lambda v, a, b: [dict(side='over', value=v, odds=a, is_live=False), dict(side='under', value=v, odds=b, is_live=False)]
        return {'event': dict(total=T(fg, -110, -110), spread=[dict(side='home', value=sp, is_live=False)]), 'firsthalf': dict(total=T(h1, -110, u)), 'secondhalf': dict(total=T(h2, o, -110))}
    gm = lambda mk, st='scheduled', **b: C.read(dict(games=[dict(id=1, start_time='2026-12-24T00:00:00Z', status=st, home_team_id=1, away_team_id=2, teams=[dict(id=1, full_name='Duke'), dict(id=2, full_name='UNC')], boxscore=b, markets=mk)]))
    assert round(normal(0), 4) == .4652 and round(normal(-10), 4) == .4701 and normal(45) == normal(30)
    a = {'69': bk(150, 71.7, 78.5, -1)}; assert pick(C, 'mv', a)['l'] == 71.7 and pick(C, 'so', a) is None              # 47.8% clears a pick'em, not the flat 48%
    b = {'69': bk(150, 72.5, 77.5, -25)}; assert pick(C, 'mv', b) is None and pick(C, 'so', b)['l'] == 77.5             # 48.3% isn't enough at 25
    assert pick(C, 'so', {'69': bk(150, 72.5, 84.5, -25)}) is None and pick(C, 'mv', {'68': bk(150, 74, 76, -1)}) is None  # in-game 2H number; not his book
    c = {'69': bk(150, 73, 77, -3, o=-140), '75': bk(150, 73.5, 77.5, -3)}
    assert pick(C, 'mv', c)['bk'] == 'BetMGM' and pick(C, 'so', c)['bk'] == 'BetMGM' and middle(C, 'so', c) == 77.25       # -140 is too expensive
    tip = datetime(2026, 12, 24, tzinfo=timezone.utc); S = {}; track(C, S, gm(c), tip - timedelta(minutes=30)); assert set(S['mv']['games']) == set(S['so']['games']) == {'1'}
    assert open_days(S) == {'2026-12-23'}
    half = dict(period=2, clock='15:00', total_home_firsthalf_points=35, total_away_firsthalf_points=33, total_home_points=40, total_away_points=35)
    assert track(C, S, gm(c, 'inprogress', **half), tip + timedelta(hours=1)) == 0 and S['mv']['games']['1']['r'] == 'W' and 'r' not in S['so']['games']['1']
    track(C, S, gm(c, 'complete', **(half | dict(total_home_points=80, total_away_points=70))), tip + timedelta(hours=3)); x = S['so']['games']['1']
    assert x['pts'] == 82 and x['r'] == 'W' and x['cl'] == 77.25 and S['so']['rec']['w'] == 1 and not open_days(S)
    S = {}; track(C, S, gm(c), tip - timedelta(minutes=30)); track(C, S, gm({'69': bk(150, 70, 80, -3)}), tip - timedelta(minutes=5)); assert not S['mv']['games'] and not S['so']['games']
    c['30'] = bk(151, 72, 79, -3); rows = [dict(home='Duke', away='UNC', date='2026-12-23', total=150.0, v2={}), dict(home='Duke', away='UNC', date='2026-12-30', total=1.0)]
    S = {}; now = tip - timedelta(minutes=30); G = gm(c); C.step(S, G, now); track(C, S, G, now); assert tag(C, S, G, rows, now) == 2
    x = S['mv']['games']['1']; assert abs(x['mt'] - 151) < 8 and x['ag'] == int(x['mt'] < x['fg']) and S['games']['1']['mt'] == x['mt'] and 'mt' not in S['so']['games']['1']
    v = x['mt']; assert tag(C, S, G, [], now) == 0 and x['mt'] == v                                                          # model file missing: keeps the last one
    x['fg'] = v - 1; tag(C, S, G, [], now); assert x['ag'] == 0; tag(C, S, gm(c, 'inprogress'), rows, tip + timedelta(minutes=5)); assert x['ag'] == 0   # frozen at tip
    f = {'69': bk(150, 73, 77, -3)}; S = {}; track(C, S, gm(f), tip - timedelta(hours=20)); F = S['fn']['games']; assert (F['1']['l'], F['1']['m0'], F['1']['still']) == (73, 73, 1)
    track(C, S, gm({'69': bk(150, 71, 79, -3)}), tip - timedelta(minutes=9)); assert not S['mv']['games'] and (F['1']['l'], F['1']['cl'], F['1']['still'], F['1']['now']['l']) == (73, 71, 0, 71)
    track(C, S, gm(f, 'inprogress', **(half | dict(total_home_firsthalf_points=37))), tip + timedelta(hours=1)) ; assert F['1']['pts'] == 70 and F['1']['r'] == 'W' and F['1']['cl'] == 71 and S['fn']['rec']['w'] == 1
    S = {}; track(C, S, gm({'69': bk(150, 73, 77, -3, u=-140)}), tip - timedelta(hours=20)); assert not S['fn']['games']           # first pass counts only at a playable price
    z = {'69': bk(150, 73, 77, -3), '68': bk(150, 73, 77, -3), '79': bk(150, 70, 80, -3)}; assert pick(C, 'mv', z)['ps'] == ['FanDuel', 'DraftKings'] and pick(C, 'mv', z)['trig'] == ['FanDuel']
    assert pick(C, 'mv', {'68': bk(150, 73, 77, -3)}) is None                                                             # an outside book never starts a play
    z = pick(C, 'mv', {'4620': bk(163, 79.5, 84, -3), '69': bk(171, 80.5, 90, -3)}); assert (z['l'], z['bk'], z['by'], z['trig'], z['fg']) == (80.5, 'FanDuel', 'theScore', ['theScore'], 163), z
    print('cbb_halves_more: all checks passed')


if __name__ == '__main__': test()
