"""CBB: does late fouling point to a better spread range for 1H Unders, and is there anything in second-half totals? (Aidan, Dec 23 2026)
  python3 tools/research/cbb_late_fouls.py an.json.gz      (cbb-halves-hist branch)"""
import sys, json, gzip, statistics as st
A = json.load(gzip.open(sys.argv[1])); sea = lambda d: int(d[:4]) + (d[5:7] >= '09'); BK = ('69', '68', '79', '71')
m_ = lambda X: sum(X) / max(1, len(X))
def corr(a, b):
    x, y = m_(a), m_(b); return sum((p-x)*(q-y) for p, q in zip(a, b)) / (sum((p-x)**2 for p in a) * sum((q-y)**2 for q in b)) ** .5
G, one, H = [], [], []
for r in A:
    if None in (r['h1h'], r['h1a'], r['hp'], r['ap']) or r['status'] != 'complete': continue
    h1, fin = r['h1h'] + r['h1a'], r['hp'] + r['ap']; reg2 = (r['h2h'] or 0) + (r['h2a'] or 0)
    g = dict(id=r['id'], y=sea(r['day']), h1=h1, h2=fin - h1, reg2=reg2, ot=fin - h1 - reg2, mar=abs(r['hp'] - r['ap']), hm=abs(r['h1h'] - r['h1a']))
    c = (r['L'].get('15') or r['L'].get('69') or {}).get('event') or {}
    if c.get('sh') and (c.get('o') or c.get('u')): G.append(g | dict(sp=abs(c['sh'][0]), fg=(c.get('o') or c['u'])[0]))
    done = False
    for b in BK:
        L = r['L'].get(b) or {}; e, f, s = L.get('event') or {}, L.get('firsthalf') or {}, L.get('secondhalf') or {}
        fg, u, sp = e.get('o') or e.get('u'), f.get('u'), e.get('sh')
        if not fg or not sp or not 100 <= fg[0] <= 200: continue
        if not done and u and u[1] and 40 <= u[0] <= 110 and u[0] / fg[0] >= .48 - 1e-9: done = True; one.append(g | dict(sp=abs(sp[0]), d=u[0] - h1, o=u[1]))
        if s.get('o') and s.get('u') and s['o'][1] and s['u'][1] and 45 <= s['o'][0] <= 120: H.append(g | dict(b=b, sp=abs(sp[0]), fg=fg[0], l1=(u or [None])[0], l2=s['o'][0], oo=s['o'][1], uo=s['u'][1]))
k = lambda o: 100 / o if o > 0 else -o / 100
def rec(X):                                    # X: (margin in the pick's favour, odds)
    w = sum(d > 0 for d, _ in X); l = sum(d < 0 for d, _ in X); t = sum(k(o) for d, o in X if d)
    return f"{w}-{l} {100*w/max(1,w+l):.1f}% {100*(w-sum(k(o) for d, o in X if d < 0))/t if t else 0:+.1f}%"
print('--- where late scoring happens: 2nd-half share of regulation points, by FINAL margin'); 
for a, b in ((0, 4), (4, 7), (7, 11), (11, 16), (16, 25), (25, 99)):
    X = [g for g in G if a <= g['mar'] < b and g['reg2']]; print(a, b - 1, len(X), f"2H-1H {m_([g['reg2']-g['h1'] for g in X]):+.2f}", f"2H share {sum(g['reg2'] for g in X)/sum(g['reg2']+g['h1'] for g in X):.4f}")
print('--- same by pregame SPREAD (all games); close final = within 10')
for a, b in ((0, 2.5), (2.5, 4.5), (4.5, 7), (7, 9.5), (9.5, 12.5), (12.5, 16), (16, 21), (21, 99)):
    X = [g for g in G if a <= g['sp'] < b and g['reg2']]; print(f'{a}-{b}', len(X), f"2H-1H {m_([g['reg2']-g['h1'] for g in X]):+.2f}", f"1H share of final {sum(g['h1'] for g in X)/sum(g['h1']+g['h2'] for g in X):.4f}", f"1H pts minus .47*line {m_([g['h1']-.47*g['fg'] for g in X]):+.2f}", f"final within 10: {100*m_([g['mar']<=10 for g in X]):.0f}%", f"OT {100*m_([g['ot']>0 for g in X]):.0f}%")
print('--- 1H Unders at 48%+, one per game, by finer spread')
for a, b in ((0, 2.5), (2.5, 4.5), (4.5, 7), (7, 8.5), (8.5, 10.5), (10.5, 12.5), (12.5, 15), (15, 20), (20, 25), (25, 99), (0, 8.5), (0, 9), (0, 10), (0, 10.5), (0, 11), (8.5, 99), (10.5, 99)):
    X = [x for x in one if a <= x['sp'] < b]; print(f'{a}-{b}', rec([(x['d'], x['o']) for x in X]), f"margin {m_([x['d'] for x in X]):+.2f}", '|', ' '.join(f"{y}:{rec([(x['d'], x['o']) for x in X if x['y']==y])}" for y in (2025, 2026, 2027)))
print('--- are 2nd-half lines pregame or halftime?')
for b in BK:
    X = [x for x in H if x['b'] == b and x['l1']]
    if len(X) > 50: print(b, len(X), 'line minus (full-1H line) avg', round(m_([x['l2'] - (x['fg'] - x['l1']) for x in X]), 2), 'sd', round(st.pstdev([x['l2'] - (x['fg'] - x['l1']) for x in X]), 2), 'corr with 1H surprise', round(corr([x['l2'] - (x['fg'] - x['l1']) for x in X], [x['h1'] - x['l1'] for x in X]), 3), 'corr with halftime margin', round(corr([x['l2'] - (x['fg'] - x['l1']) for x in X], [x['hm'] for x in X]), 3))
one2 = list({x['id']: x for x in reversed(H)}.values()); print('--- 2nd-half totals, one book a game (overtime counts)', len(one2))
def ou(n, X): print(n, len(X), 'Over', rec([(x['h2'] - x['l2'], x['oo']) for x in X]), '| Under', rec([(x['l2'] - x['h2'], x['uo']) for x in X]), f"pts-line {m_([x['h2']-x['l2'] for x in X]):+.2f}", '| Over by season', ' '.join(f"{y}:{rec([(x['h2']-x['l2'], x['oo']) for x in X if x['y']==y])}" for y in (2025, 2026, 2027)))
ou('all', one2)
for a, b in ((0, 2.5), (2.5, 4.5), (4.5, 7), (7, 10.5), (10.5, 15), (15, 20), (20, 99), (0, 7)): ou(f'spread {a}-{b}', [x for x in one2 if a <= x['sp'] < b])
for a, b in ((0, .515), (.515, .52), (.52, .525), (.525, .53), (.53, .54), (.54, 1)): ou(f'2H line share {a}-{b}', [x for x in one2 if a <= x['l2'] / x['fg'] < b])
for a, b in ((0, 4), (4, 8), (8, 13), (13, 19), (19, 99)): ou(f'halftime margin {a}-{b-1}', [x for x in one2 if a <= x['hm'] < b])
Q = [x for x in one2 if x['l1'] and x['l1'] / x['fg'] >= .48 - 1e-9]; ou('1H share 48%+', Q); ou('  and spread <7', [x for x in Q if x['sp'] < 7]); ou('  and spread 7+', [x for x in Q if x['sp'] >= 7])
print('\n=== CLEANED ===')
P = {r['id']: r.get('per') for r in A}
print('--- by final margin, overtime games left out')
for a, b in ((0, 4), (4, 7), (7, 11), (11, 16), (16, 25), (25, 99)):
    X = [g for g in G if a <= g['mar'] < b and P[g['id']] == 2]; print(a, b - 1, len(X), f"2H-1H {m_([g['h2']-g['h1'] for g in X]):+.2f}")
# FanDuel's 2nd-half rows include in-game numbers marked as pregame, and bet365's are mostly halftime lines. A pregame 2H line sits close to full game minus 1H.
C = {n: [x for x in H if x['b'] == b and x['l1'] and abs(x['l2'] - (x['fg'] - x['l1'])) <= t] for n, b, t in (('BetRivers', '71', 1.5), ('FanDuel', '69', 1.5), ('DraftKings', '68', 1.5))}
C['any, one a game'] = list({x['id']: x for n in ('DraftKings', 'BetRivers', 'FanDuel') if n in C for x in C[n]}.values())
for n, X in C.items():
    if len(X) < 50: continue
    ou(f'PREGAME 2H {n}', X)
    if n == 'DraftKings': continue
    for a, b in ((0, 4.5), (4.5, 8.5), (8.5, 15), (15, 99)): ou(f'   spread {a}-{b}', [x for x in X if a <= x['sp'] < b])
    for a, b in ((0, .52), (.52, .525), (.525, .53), (.53, .535), (.535, 1)): ou(f'   2H share {a}-{b}', [x for x in X if a <= x['l2'] / x['fg'] < b])
    Q = [x for x in X if x['l1'] / x['fg'] >= .48 - 1e-9]; ou('   1H share 48%+', Q)
    for a, b in ((0, 8.5), (8.5, 99)): ou(f'      spread {a}-{b}', [x for x in Q if a <= x['sp'] < b])
T = [x for x in H if x['b'] == '79' and x['l1'] and abs(x['l2'] - (x['fg'] - x['l1'])) <= 8]; ou('HALFTIME 2H bet365', T)
for a, b in ((0, 4), (4, 8), (8, 13), (13, 19), (19, 99)): ou(f'   halftime margin {a}-{b-1}', [x for x in T if a <= x['hm'] < b])
print('--- 1H Under cutoff that moves with the spread: line share minus the normal 1H share for that spread (fit on the OTHER seasons)')
def fit(Z):
    X = [min(g['sp'], 30) for g in Z]; Y = [g['h1'] / (g['h1'] + g['h2']) for g in Z]; mx, my = m_(X), m_(Y)
    s = sum((a-mx)*(b-my) for a, b in zip(X, Y)) / sum((a-mx)**2 for a in X); return my - s*mx, s
F = {y: fit([g for g in G if g['y'] != y]) for y in (2025, 2026, 2027)}; print('normal share at spread 0 / 10 / 25:', [[round(F[y][0] + F[y][1]*s, 4) for s in (0, 10, 25)] for y in F])
ALL = []
for r in A:
    if None in (r['h1h'], r['h1a']) or r['status'] != 'complete' or sea(r['day']) not in F: continue
    best = None
    for b in BK:
        L = r['L'].get(b) or {}; e, f = L.get('event') or {}, L.get('firsthalf') or {}; fg, u, sp = e.get('o') or e.get('u'), f.get('u'), e.get('sh')
        if not fg or not u or not u[1] or not sp or not 100 <= fg[0] <= 200 or not 40 <= u[0] <= 110: continue
        y = sea(r['day']); x = dict(y=y, sh=u[0]/fg[0], ex=u[0]/fg[0] - F[y][0] - F[y][1]*min(abs(sp[0]), 30), d=u[0]-r['h1h']-r['h1a'], o=u[1], sp=abs(sp[0]))
        if best is None or x['sh'] > best['sh']: best = x
    if best: ALL.append(best)
sh = lambda X: rec([(x['d'], x['o']) for x in X]) + ' | ' + ' '.join(f"{y}:{rec([(x['d'], x['o']) for x in X if x['y']==y])}" for y in F)
print('flat 48%', sh([x for x in ALL if x['sh'] >= .48-1e-9]))
for c in (.006, .008, .010, .012, .014, .016): print(f'normal +{100*c:.1f} pts', sh([x for x in ALL if x['ex'] >= c]))
for lo, hi in ((.475, .4775), (.4775, .48), (.48, .485), (.485, 1)): print(f'spread <8.5, share {lo}-{hi}', sh([x for x in ALL if x['sp'] < 8.5 and lo-1e-9 <= x['sh'] < hi-1e-9]))
