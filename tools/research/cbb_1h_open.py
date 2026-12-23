"""CBB 1H Unders bet at the opener instead of near tip, and which way those lines move (Aidan, Dec 23 2026). One-off.
Opener = Action Network's book 30 (first posted line, book unknown). Close = middle of the books' last pregame 1H totals.
  python3 tools/research/cbb_1h_open.py an.json.gz"""
import sys, json, gzip, statistics as st, random
A = json.load(gzip.open(sys.argv[1])); BK = ('69', '68', '79', '71', '75', '49', '2988'); T3 = ('68', '79', '71')
sea = lambda d: int(d[:4]) + (d[5:7] >= '09'); k = lambda o: 100/o if o > 0 else -o/100; nrm = lambda sp: .4652 + .000492*min(abs(sp), 30)
P = []
def tot(m, p): x = (m or {}).get(p) or {}; return x.get('o') or x.get('u')
def spr(m): x = (m or {}).get('event') or {}; return (x.get('sh') or [None])[0] if x.get('sh') else -x['sa'][0] if x.get('sa') else None
for r in A:
    if None in (r['h1h'], r['h1a']) or r['status'] != 'complete': continue
    O = r['L'].get('30'); of, oh, sp = tot(O, 'event'), tot(O, 'firsthalf'), spr(O)
    cl = [tot(r['L'].get(b), 'firsthalf')[0] for b in BK if tot(r['L'].get(b), 'firsthalf')]; cf = [tot(r['L'].get(b), 'event')[0] for b in BK if tot(r['L'].get(b), 'event')]
    if not of or not oh or sp is None or not cl or not cf or not 100 <= of[0] <= 200 or not 40 <= oh[0] <= 110: continue
    c, f = st.median(cl), st.median(cf); u = ((O['firsthalf'].get('u') or [0, None])[1]) or -115
    if abs(oh[0]-c) > 12 or not -200 <= u <= 150: continue
    csp = next((spr(r['L'].get(b)) for b in BK if spr(r['L'].get(b)) is not None), sp)
    P.append(dict(y=sea(r['day']), mo=r['day'][5:7], o=oh[0], of=of[0], c=c, f=f, p=r['h1h']+r['h1a'], u=u, real=bool(O['firsthalf'].get('u')), sp=abs(sp), exo=oh[0]/of[0]-nrm(sp), exc=c/f-nrm(csp), sho=oh[0]/of[0], shc=c/f))
def rec(X, l='o', od=None, sh=0):
    w = z = 0; r = t = 0
    for x in X:
        d = x[l]-sh-x['p']; q = k(od or x['u'])
        if not d: continue
        t += q
        if d > 0: w += 1; r += 1
        else: z += 1; r -= q
    return f"{w}-{z} {100*w/max(1,w+z):.1f}% {100*r/t if t else 0:+.1f}%"
def line(n, X):
    if not X: print(n, 'none'); return
    m = [x['o']-x['c'] for x in X]
    print(f"{n:34} n={len(X)} AT OPEN {rec(X)} | SAME PLAYS AT CLOSE (-115) {rec(X, 'c', -115)} | line drops {st.mean(m):+.2f}: fell {100*sum(v>0 for v in m)/len(m):.0f}% same {100*sum(v==0 for v in m)/len(m):.0f}% rose {100*sum(v<0 for v in m)/len(m):.0f}% | full total drops {st.mean(x['of']-x['f'] for x in X):+.2f}")
    print('      by season at open', ' '.join(f"{y}: {rec([x for x in X if x['y']==y])}" for y in sorted({x['y'] for x in X})))
print('games', len(P), 'opening Under price known', sum(x['real'] for x in P), 'median', st.median(x['u'] for x in P if x['real']))
line('every game', P)
for c in (.006, .009, .012, .015, .02): line(f'moving cutoff +{100*c:.1f} AT THE OPENER', [x for x in P if x['exo'] >= c-1e-9])
F = [x for x in P if x['exo'] >= .012-1e-9]; line('flat 48% at the opener', [x for x in P if x['sho'] >= .48-1e-9])
line('+1.2 with a known price', [x for x in F if x['real']]); line('  price -130 or better, known', [x for x in F if x['real'] and (x['u'] > 0 or x['u'] >= -130)])
line('opener +1.2, still +1.2 at close', [x for x in F if x['exc'] >= .012-1e-9]); line('opener +1.2, gone by close', [x for x in F if x['exc'] < .012-1e-9])
line('not at open, +1.2 only at close', [x for x in P if x['exo'] < .012-1e-9 and x['exc'] >= .012-1e-9])
print('graded at the close number (-115), only at close:', rec([x for x in P if x['exo'] < .012-1e-9 and x['exc'] >= .012-1e-9], 'c', -115), '| both:', rec([x for x in F if x['exc'] >= .012-1e-9], 'c', -115))
for s in (.5, 1, 1.5, 2): print('opener plays if you get', s, 'worse than the opener:', rec(F, 'o', None, s))
for a, b in ((0, 7), (7, 15), (15, 99)): line(f'opener +1.2, spread {a}-{b}', [x for x in F if a <= x['sp'] < b])
