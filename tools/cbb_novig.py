"""Novig's first-half totals for the CBB 1H Under paper rules (Aidan, Dec 23 2026: "Yes just add NoVig"). Reads public prices only, places nothing.

Novig never starts a play: one of his four books has to pass the rule on its own lines first (there is no Novig history to test it as a trigger).
Then Novig's Unders within NEAR points of that line are compared with the book's, and the better one is taken. Half points cost price, so
"better" is line * PT minus the break-even win rate: PT = 3.5% of wins a point, about what a worse number cost in the backtest
(tools/research/cbb_1h_how_to_bet.py). Prices are Novig's current asks. How much is available at that ask isn't read.
  python3 tools/cbb_novig.py --test"""
import sys, os, re
from datetime import timedelta
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

URL, KEY = 'https://api.novig.us/nbx/v1', 'novig1h'          # KEY = where a game's Novig Unders sit beside the books' markets
PT, NEAR, MAXP = .035, 2.0, -130


def be(o): return 100 / (o + 100) if o > 0 else -o / (100 - o)


def parse(m, st):
    """[(line, american odds)] for first-half Unders with a live ask. Novig lists prices in the same order as its outcomes."""
    from cbb_bet_alerts import american
    F = [(k.get('type'), o.get('description')) for k in (m or {}).get('markets') or [] for o in k.get('outcomes') or []]; av = ((st or {}).get('outcomes') or {}).get('available') or []
    if len(F) != len(av) or (((st or {}).get('event') or {}).get('status') or 'OPEN_PREGAME') != 'OPEN_PREGAME': return []
    out = []
    for (t, d), a in zip(F, av):
        x = re.match(r'^\s*under\s+(\d+(?:\.\d+)?)\s*$', d or '', re.I)
        if t == 'TOTAL_1H' and x and a is not None and 0 < float(a) < 1: out.append((float(x.group(1)), american(float(a))))
    return out


def find(L, g):
    from cbb_bet_alerts import team_for
    from cbb_halves import parse_t
    G = dict(teams=[g['th'], g['ta']])
    for e in L:
        try:
            if abs(parse_t(str(e.get('scheduledStart'))) - g['t']) > timedelta(hours=3): continue
        except Exception: continue
        T = [team_for(G, (e.get(k) or {}).get('displayName'), (e.get(k) or {}).get('symbol')) for k in ('awayTeam', 'homeTeam')]
        if None not in T and T[0] is not T[1]: return e
    return None


def attach(C, games, want, now):
    """Put Novig's Unders on each upcoming game that want(g) says is a play. Any failure leaves the books' numbers as they were."""
    W = [g for g in games if g['status'] in ('scheduled', 'time-tbd') and now < g['t'] and want(g)]
    if not W: return 0
    j = C.get(f'{URL}/events/league-list?league=NCAAB'); L = j if isinstance(j, list) else (j or {}).get('events') or []; n = 0
    for g in W:
        e = find(L, g)
        if not e: continue
        try: o = parse(C.get(f"{URL}/event-details/{e['eventId']}/markets"), C.get(f"{URL}/event-details/{e['eventId']}/markets/state"))
        except Exception as x: print('novig', g['h'], x); continue
        if o: g['mk'][KEY] = o; n += 1
    return n


def better(q, mk):
    """The book pick q, moved to Novig when Novig's number and price together are better."""
    if not q: return q
    O = [(l, o) for l, o in (mk or {}).get(KEY) or [] if abs(l - q['l']) <= NEAR and be(o) <= be(MAXP) + 1e-9]
    if not O: return q
    v = lambda l, o: l * PT - be(o); l, o = max(O, key=lambda x: v(*x))
    if q.get('ok', True) and v(l, o) <= v(q['l'], q['od']) + 1e-9: return q
    return q | dict(l=l, od=o, bk='Novig', via=q['bk']) | (dict(ok=True) if 'ok' in q else {})


def test():
    import cbb_halves as C
    from datetime import datetime, timezone
    mk = lambda *d: dict(markets=[dict(type='TOTAL_1H', outcomes=[dict(description=x) for x in d])])
    assert parse(mk('Over 71.5', 'Under 71.5', 'Under 72.5'), dict(outcomes=dict(available=['0.5', '0.525', None]))) == [(71.5, -111)]
    assert parse(mk('Under 71.5'), dict(outcomes=dict(available=['0.5', '0.5']))) == [] and parse(mk('Under 71.5'), dict(event=dict(status='LIVE'), outcomes=dict(available=['0.5']))) == []
    q = dict(l=71.5, od=-120, bk='Fanatics', ok=True, sh=.48)
    assert better(q, {}) is q and better(q, {KEY: [(71.5, -125)]}) is q and better(None, {KEY: [(71.5, 100)]}) is None
    r = better(q, {KEY: [(71.5, -104), (73.5, -160), (80.5, -110)]}); assert (r['bk'], r['l'], r['od'], r['via'], r['sh']) == ('Novig', 71.5, -104, 'Fanatics', .48)
    assert better(q, {KEY: [(70.5, -102)]})['l'] == 70.5 and better(q | dict(od=-110), {KEY: [(70.5, -105)]})['bk'] == 'Fanatics'   # .042 of price for a .035 point; not for .012
    assert better(q | dict(od=-140, ok=False), {KEY: [(71.5, -128)]})['ok'] is True
    tip = datetime(2026, 12, 23, 20, tzinfo=timezone.utc); g = dict(t=tip, th=dict(full_name='Connecticut Huskies', display_name='Huskies', location='Connecticut', abbr='CONN'), ta=dict(full_name='Georgetown Hoyas', display_name='Hoyas', location='Georgetown', abbr='GTWN'))
    e = dict(scheduledStart='2026-12-23T20:00:00.000Z', awayTeam=dict(displayName='Georgetown'), homeTeam=dict(displayName='Connecticut'))
    assert find([e | dict(homeTeam=dict(displayName='Wagner')), e], g) is e and find([e | dict(scheduledStart='2026-12-25T20:00:00.000Z')], g) is None
    print('cbb_novig: all checks passed')


if __name__ == '__main__': test()
