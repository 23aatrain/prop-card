"""WCBB 1H Unders by first-half share of the same book's full-game total (Aidan, Dec 23 2026). One-off.
  python3 tools/research/wcbb_1h_share.py an.json.gz      (from the wcbb-halves-hist branch)"""
import sys, json, gzip
R = []
for r in json.load(gzip.open(sys.argv[1])):
    if r['h1h'] is None or r['h1a'] is None or r['status'] != 'complete': continue
    for b in ('69', '71', '68', '15'):
        m = r['L'].get(b) or {}; e, h = m.get('event') or {}, m.get('firsthalf') or {}; fg, u, o = e.get('o') or e.get('u'), h.get('u'), h.get('o')
        if fg and u and u[1] and 90 <= fg[0] <= 200 and 35 <= u[0] <= 110: R.append(dict(g=r['id'], b=b, day=r['day'], s=u[0] / fg[0], d=u[0] - r['h1h'] - r['h1a'], u=u[1], o=(o or [0, -110])[1] or -110))
def rec(X, side='u'):
    s = 1 if side == 'u' else -1; k = lambda x: 100 / x[side] if x[side] > 0 else -x[side] / 100
    w = sum(x['d'] * s > 0 for x in X); L = [x for x in X if x['d'] * s < 0]; t = sum(k(x) for x in X if x['d'])
    return f"{w}-{len(L)} {100*w/max(1,w+len(L)):.1f}% ROI {100*(w-sum(map(k,L)))/t if t else 0:+.1f}%"
for b, n in (('69', 'FanDuel'), ('71', 'BetRivers'), ('15', 'consensus')):
    X = [x for x in R if x['b'] == b]; print(n, len(X), min(x['day'] for x in X), max(x['day'] for x in X), 'avg share', round(sum(x['s'] for x in X) / len(X), 4))
    for lo, hi in ((0, .465), (.465, .47), (.47, .475), (.475, .48), (.48, .485), (.485, 1), (.48, 1)): 
        Y = [x for x in X if lo <= x['s'] < hi]; print(f'  {lo}-{hi} n={len(Y)} Under {rec(Y)} | Over {rec(Y, "o")}')
