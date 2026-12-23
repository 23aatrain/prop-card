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
