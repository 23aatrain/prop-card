"""CBB 1H Unders (1H total 48%+ of the same book's full-game total) split by the full-game spread (Aidan, Dec 23 2026). One-off.
  python3 tools/research/cbb_1h_by_spread.py an.json.gz      (from the cbb-halves-hist branch)"""
import sys, json, gzip, random
A = json.load(gzip.open(sys.argv[1])); R = []
sea = lambda d: int(d[:4]) + (d[5:7] >= '09')
for r in A:
    if r['h1h'] is None or r['h1a'] is None or r['status'] != 'complete': continue
    for b in ('69', '68', '79', '71'):
        m = r['L'].get(b) or {}; e, h = m.get('event') or {}, m.get('firsthalf') or {}
        fg, u = e.get('o') or e.get('u'), h.get('u')
        if not fg or not u or not u[1] or not 100 <= fg[0] <= 200 or not 40 <= u[0] <= 110 or u[0] / fg[0] < .48 - 1e-9: continue
        sp = e.get('sh'); o = u[1]; p = r['h1h'] + r['h1a']
        R.append(dict(g=r['id'], b=b, y=sea(r['day']), sp=None if not sp else sp[0], fg=fg[0], d=u[0] - p, k=100 / o if o > 0 else -o / 100))
def rec(X):
    w = sum(x['d'] > 0 for x in X); l = sum(x['d'] < 0 for x in X); k = sum(x['k'] for x in X if x['d'])
    pl = w - sum(x['k'] for x in X if x['d'] < 0)
    return f"{w}-{l} {100*w/max(1,w+l):.1f}% ROI {100*pl/k if k else 0:+.1f}% games {len({x['g'] for x in X})} margin {sum(x['d'] for x in X)/max(1,len(X)):+.2f}"
print('all', rec(R), '| no spread', sum(x['sp'] is None for x in R)); R = [x for x in R if x['sp'] is not None]
B = [(0, 3.5), (3.5, 7), (7, 10.5), (10.5, 15), (15, 20.5), (20.5, 99)]
for a, b in B: print(f'{a}-{b}', rec([x for x in R if a <= abs(x['sp']) < b]))
print('by season')
for a, b in ((0, 7), (7, 15), (15, 99)):
    for y in (2025, 2026, 2027): print(f'{a}-{b}', y, rec([x for x in R if a <= abs(x['sp']) < b and x['y'] == y]))
print('home fav', rec([x for x in R if x['sp'] < 0]), '| road fav', rec([x for x in R if x['sp'] > 0]))
# one row a game (first book that qualifies): the books' rows on a game aren't independent
one = list({x['g']: x for x in reversed(R)}.values())
print('one per game', rec(one))
for a, b in ((0, 7), (7, 15), (15, 99)): print(f'{a}-{b}', rec([x for x in one if a <= abs(x['sp']) < b]))
random.seed(1); X = [(x['d'] > 0, abs(x['sp'])) for x in one if x['d']]
def gap(Z):
    f = lambda L: sum(L) / len(L); return f([w for w, s in Z if s < 7]) - f([w for w, s in Z if s >= 7])
g = gap(X); W = [w for w, _ in X]; S = [s for _, s in X]; n = 0
for _ in range(4000): random.shuffle(W); n += abs(gap(list(zip(W, S)))) >= abs(g)
print('under 7 vs 7+: gap', round(g, 3), 'chance of a gap this big by luck', n / 4000)
