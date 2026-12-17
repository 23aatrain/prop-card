"""NHL prices at Aidan's sportsbooks only (Dec 17 2026: "only use my sportsbooks" on NHL Potential bets).

  python3 tools/nhl_shop.py SCHEDULE.parquet OUTDIR     # games in the next 4 days -> OUTDIR/shop.json
  python3 tools/nhl_shop.py --test                      # offline checks

His books = arb_scan.MINE: FanDuel, BetMGM, Caesars, Fanatics, Novig and Kalshi (exchange prices include the taker fee). Uses the
Arb Finder's readers and bad-price checks; the other books on the feed only help spot a wrong price and are dropped before anything
is saved. BetMGM's NHL moneylines are left out (the feed sometimes swaps its two teams' prices; arb_scan.SKIP).
Per game: best moneyline each way and who has it, q = home no-vig chance (middle of his books), the main total, the best over and
under at it, and qo = the over's no-vig chance there. nb / nbt = how many of his sportsbooks (not exchanges) post the moneyline / total:
nothing is graded at 0, because days ahead Kalshi or Novig alone is too thin to call a market. tools/nhl_build.py grades and logs bets from these.
"""
import json, os, statistics as st, sys
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import arb_scan as A


def american(c): return int(round(-100 * c / (1 - c))) if c > .5 else int(round(100 * (1 - c) / c))


def low(of, sd, ln=None):
    X = [o for o in of if o['sd'] == sd and (ln is None or abs(o['ln'] - ln) < 1e-9)]
    return min(X, key=lambda o: o['c']) if X else None


def fair(of, ln=None):
    """No-vig chance of side 'b' (home / under): the middle of the books that post both sides."""
    v = []
    for bk in {o['bk'] for o in of}:
        own = [o for o in of if o['bk'] == bk]; a, b = low(own, 'a', ln), low(own, 'b', ln)
        if a and b: v.append(b['c'] / (a['c'] + b['c']))
    return round(st.median(v), 4) if v else None


def books(of, ln=None):
    """How many of his sportsbooks (not the exchanges) post both sides."""
    return sum(1 for bk in {o['bk'] for o in of} - set(A.FEE) if low([o for o in of if o['bk'] == bk], 'a', ln) and low([o for o in of if o['bk'] == bk], 'b', ln))


def main_total(of):
    """The total most of his books hang; each book's own main line is the one priced closest to even."""
    mains = []
    for bk in sorted({o['bk'] for o in of}):
        X = {}
        for o in of:
            if o['bk'] == bk: X.setdefault(o['ln'], {})[o['sd']] = o['c']
        X = {l: abs(z['a'] - z['b']) for l, z in X.items() if len(z) == 2}
        if X: mains.append(min(X, key=X.get))
    if not mains: return None
    n = Counter(mains); top = max(n.values())
    return min((l for l in n if n[l] == top), key=lambda l: abs(l - st.median(mains)))


def row(offers):
    of = [o for o in offers if o['bk'] in A.MINE]; out = {}
    ml = [o for o in of if o['mk'] == 'ml']; a, h, q = low(ml, 'a'), low(ml, 'b'), fair(ml)
    if a and h and q is not None:
        out.update(ml_a=american(a['c']), ml_a_bk=a['bk'], ml_h=american(h['c']), ml_h_bk=h['bk'], q=q, nb=books(ml))
    tt = [o for o in of if o['mk'] == 'tot']; ln = main_total(tt)
    if ln is not None:
        o, u = low(tt, 'a', ln), low(tt, 'b', ln)
        out.update(tot=ln, over=american(o['c']), over_bk=o['bk'], under=american(u['c']), under_bk=u['bk'], qo=round(1 - fair(tt, ln), 4), nbt=books(tt, ln))
    return out


def read(now):
    """Every upcoming NHL game with offers from all sources, bad prices removed."""
    G, errs = A.load_an('nhl', now)
    try:
        ids = A.match_novig(G, A.novig_list('nhl'))
        def one(i):
            try: return i, A.novig_offers(G[i], A.novig_book(ids[i]))
            except Exception as e: errs.append(f'Novig {i}: {e!r}'); return i, []
        with ThreadPoolExecutor(6) as ex:
            for i, o in ex.map(one, ids): G[i]['offers'] += o
    except Exception as e: errs.append(f'Novig: {e!r}')
    try:
        acc = {}
        for k in ('GAME', 'TOTAL'): A.kalshi_rows(A.kalshi_series('nhl', k), k, acc)
        for g in G.values():
            m = A.match_kalshi(g, acc)
            if m: g['offers'] += A.kalshi_offers(g, acc[m])
    except Exception as e: errs.append(f'Kalshi: {e!r}')
    held, _ = A.hold_swapped(G, {}, now)
    for g in G.values(): A.apply_hold(g, held); A.drop_outliers(g)
    return G, errs


def code(t):
    import nhl_espn as E
    n = A.norm(t.get('full_name'))
    return next((c for k, c in E.NAME.items() if A.norm(k) == n), None) or E.ab(str(t.get('abbr') or '').upper())


def main(sched, out):
    import nhl_espn as E
    now = A.now_utc(); _, ids = E.nhl_ids(sched); G, errs = read(now); rows = []
    for e in errs[:6]: print('missing:', str(e)[:200])
    for g in G.values():
        gid = ids.get((g['st'].astimezone(A.ET).strftime('%Y%m%d'), code(g['tb']), code(g['ta']))); r = row(g['offers'])
        if not gid: print('no schedule match:', code(g['ta']), '@', code(g['tb'])); continue
        if r: rows.append(dict(gid=gid, **r))
    if not rows: sys.exit('no NHL prices at his books (kept the last file)')
    t = now.astimezone(A.ET)
    json.dump(dict(at=A.iso(now), updated=t.strftime('%a %b %-d, %-I:%M %p ET'), books=[b for b in ('FanDuel', 'BetMGM', 'Caesars', 'Fanatics', 'Novig', 'Kalshi') if b in A.MINE], rows=rows),
              open(f'{out}/shop.json', 'w'), separators=(',', ':'))
    print(f"NHL prices at his books: {len(rows)} of {len(G)} games; best moneyline from", dict(Counter(x for r in rows for x in (r.get('ml_h_bk'), r.get('ml_a_bk')) if x)))


def test():
    U, X = A.offer_us, A.offer_ex
    of = [U('DraftKings', 'ml', 'a', None, 400), U('FanDuel', 'ml', 'a', None, 150), U('FanDuel', 'ml', 'b', None, -180), U('Caesars', 'ml', 'a', None, 155), U('Caesars', 'ml', 'b', None, -190),
          U('DraftKings', 'tot', 'a', 5.5, 300), U('DraftKings', 'tot', 'b', 5.5, 300), U('FanDuel', 'tot', 'a', 6.5, -105), U('FanDuel', 'tot', 'b', 6.5, -115), U('BetMGM', 'tot', 'a', 6.5, 100), U('BetMGM', 'tot', 'b', 6.5, -120),
          X('Kalshi', 'tot', 'a', 5.5, .68), X('Kalshi', 'tot', 'b', 5.5, .34), X('Kalshi', 'tot', 'a', 6.5, .50), X('Kalshi', 'tot', 'b', 6.5, .52)]
    r = row(of)
    assert (r['ml_a'], r['ml_a_bk'], r['ml_h'], r['ml_h_bk']) == (155, 'Caesars', -180, 'FanDuel'), r
    assert .615 < r['q'] < .63 and r['tot'] == 6.5 and r['over_bk'] == 'BetMGM' and .48 < r['qo'] < .50, r
    assert r['nb'] == 2 and r['nbt'] == 2 and row([X('Kalshi', 'ml', 'a', None, .45), X('Kalshi', 'ml', 'b', None, .6)])['nb'] == 0
    assert 'DraftKings' not in json.dumps(r) and row([of[0]]) == {}
    assert code({'full_name': 'Montreal Canadiens'}) == 'MTL' and code({'full_name': 'St. Louis Blues'}) == 'STL' and code({'full_name': 'x', 'abbr': 'TB'}) == 'TBL'
    print('ok', r)


if __name__ == '__main__':
    test() if '--test' in sys.argv else main(sys.argv[1], sys.argv[2])
