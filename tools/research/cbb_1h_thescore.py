"""theScore Bet in the CBB 1H Under rules (Aidan, Dec 23 2026: "Look into ScoreBet as well"). One-off.
  python3 tools/research/cbb_1h_thescore.py an.json.gz thescore.json.gz      (cbb-halves-hist and thescore-halves-hist branches)"""
import sys, io, json, gzip, contextlib, statistics as st
TS = json.load(gzip.open(sys.argv[2])); sys.argv = sys.argv[:2]
with contextlib.redirect_stdout(io.StringIO()): exec(open('tools/research/cbb_1h_how_to_bet.py').read())
B = {r['id']: r for r in A}; X = []
for r in TS:
    a = B.get(r['id']); L = r['L'].get('4620') or r['L'].get('4616') or {}
    L = L if (L.get('firsthalf') or {}).get('u') else (r['L'].get('4616') or {})
    if not a or None in (a['h1h'], a['h1a']) or a['status'] != 'complete': continue
    e, f = L.get('event') or {}, L.get('firsthalf') or {}; fg, u = e.get('o') or e.get('u'), f.get('u'); sp = e.get('sh') or next(([x['sp']] for x in G.get(a['id'], {}).values()), None)
    if not fg or not u or not u[1] or not sp or not 100 <= fg[0] <= 200 or not 40 <= u[0] <= 110: continue
    sh = u[0]/fg[0]; o = [x['l'] for x in G.get(a['id'], {}).values()]
    X.append(dict(g=a['id'], day=r['day'], y=sea(r['day']), b='4620', l=u[0], o=u[1], p=a['h1h']+a['h1a'], sp=abs(sp[0]), sh=sh, ex=sh-.4652-.000492*min(abs(sp[0]), 30), off=u[0]-st.median(o) if o else None))
N['4620'] = 'theScore'
line('theScore moving cutoff', [x for x in X if x['ex'] >= .012-1e-9 and ok(x, -130)]); line('theScore flat 48%', [x for x in X if x['sh'] >= .48-1e-9 and ok(x, -130)]); line('theScore every Under', X)
for n, bs in (('FD/MGM/CZR', ('69', '75', '49')), ('+ Fanatics', MINE)):
    base = [x for x in Q if x['b'] in bs and ok(x, -130)]; q = [x for x in X if x['ex'] >= .012-1e-9 and ok(x, -130)]; g = {x['g'] for x in base}
    line(n, best(base)); line(n + ' + theScore as trigger', best(base + q)); line('   only theScore triggers', [x for x in q if x['g'] not in g])
print('\n=== is theScore real? its moving-cutoff plays by how far its 1H line sits from the middle of the other books ===')
q = [x for x in X if x['ex'] >= .012-1e-9 and ok(x, -130)]
for a, b in ((-99, -.9), (-.9, -.1), (-.1, .1), (.1, .6), (.6, 1.1), (1.1, 2.1), (2.1, 99)): line(f'  {a} to {b}', [x for x in q if x['off'] is not None and a <= x['off'] < b])
line('  same or lower than others', [x for x in q if x['off'] is not None and x['off'] <= .01]); line('  no other book', [x for x in q if x['off'] is None])
for c in (.009, .012, .015, .018): line(f'  cutoff +{100*c:.1f}', [x for x in X if x['ex'] >= c-1e-9 and ok(x, -130)])
for a, b in ((0, 7), (7, 15), (15, 99)): line(f'  spread {a}-{b}', [x for x in q if a <= x['sp'] < b])
print('same plays at the middle of the other books, -115:', rec([dict(x, l=x['l']-x['off']) for x in q if x['off'] is not None], 0, -115)); print('one point worse:', rec(q, 1), '| half worse:', rec(q, .5))
fo = [x['fg'] if 'fg' in x else x['l']/x['sh'] for x in q]; M2 = {g: st.median([x['l']/x['sh'] for x in D_.values()]) for g, D_ in G.items()}
print('its full-game total vs others on plays:', round(st.mean(x['l']/x['sh'] - M2[x['g']] for x in q if x['g'] in M2), 2), 'all games', round(st.mean(x['l']/x['sh'] - M2[x['g']] for x in X if x['g'] in M2), 2))
line('  trigger survives using others full total', [x for x in q if x['g'] in M2 and x['l']/M2[x['g']] - .4652 - .000492*min(x['sp'], 30) >= .012-1e-9])
