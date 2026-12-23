"""CBB 1H Unders, moving cutoff: results by book, price, worse number and pace of plays (Aidan, Dec 23 2026). One-off.
  python3 tools/research/cbb_1h_how_to_bet.py an.json.gz"""
import sys, json, gzip, collections
A = json.load(gzip.open(sys.argv[1])); N = {'69': 'FanDuel', '75': 'BetMGM', '49': 'Caesars', '2988': 'Fanatics', '68': 'DraftKings', '79': 'bet365', '71': 'BetRivers'}; MINE = ('69', '75', '49', '2988')
sea = lambda d: int(d[:4]) + (d[5:7] >= '09'); k = lambda o: 100/o if o > 0 else -o/100
R = []
for r in A:
    if None in (r['h1h'], r['h1a']) or r['status'] != 'complete': continue
    for b in N:
        L = r['L'].get(b) or {}; e, f = L.get('event') or {}, L.get('firsthalf') or {}; fg, u, sp = e.get('o') or e.get('u'), f.get('u'), e.get('sh')
        if not fg or not u or not u[1] or not sp or not 100 <= fg[0] <= 200 or not 40 <= u[0] <= 110: continue
        sh = u[0]/fg[0]; R.append(dict(g=r['id'], day=r['day'], y=sea(r['day']), b=b, l=u[0], o=u[1], p=r['h1h']+r['h1a'], sp=abs(sp[0]), sh=sh, ex=sh-.4652-.000492*min(abs(sp[0]), 30)))
def rec(X, sh=0, od=None):
    w = l = 0; r = t = 0
    for x in X:
        d = x['l'] - sh - x['p']; c = k(od or x['o'])
        if not d: continue
        t += c
        if d > 0: w += 1; r += 1
        else: l += 1; r -= c
    return f"{w}-{l} {100*w/max(1,w+l):.1f}% {100*r/t if t else 0:+.1f}%"
def best(X):
    D = {}
    for x in X:
        if x['g'] not in D or (x['l'], -k(x['o'])) > (D[x['g']]['l'], -k(D[x['g']]['o'])): D[x['g']] = x
    return list(D.values())
def line(n, X): print(f'{n:28}', rec(X), '|', ' '.join(f"{y}: {rec([x for x in X if x['y']==y])}" for y in (2024, 2025, 2026, 2027) if any(x['y'] == y for x in X)))
Q = [x for x in R if x['ex'] >= .012-1e-9]
print('all lines by book:', collections.Counter((N[x['b']], x['y']) for x in R))
for b in N: line(N[b] + ' own lines', [x for x in Q if x['b'] == b])
ok = lambda x, c: x['o'] > 0 or x['o'] >= c
M = best([x for x in Q if x['b'] in MINE and ok(x, -130)]); line('HIS BOOKS best, -130+', M); line('  -120 or better', best([x for x in Q if x['b'] in MINE and ok(x, -120)])); line('  only -121 to -130', [x for x in M if not ok(x, -120)]); line('  flat 48% at his books', best([x for x in R if x['b'] in MINE and x['sh'] >= .48-1e-9 and ok(x, -130)]))
AL = best([x for x in Q if x['b'] in ('69', '68', '79', '71')])
print('avg price', sorted(x['o'] for x in M)[len(M)//2])
for s in (0, .5, 1, 1.5): print('worse by', s, 'his books', rec(M, s), '| all four backtest books', rec(AL, s))
for c in (.012, .015, .018, .022): line(f'his books, cutoff +{100*c:.1f}', best([x for x in R if x['b'] in MINE and x['ex'] >= c-1e-9 and ok(x, -130)]))
for y in (2025, 2026, 2027): X = [x for x in M if x['y'] == y]; d = collections.Counter(x['day'] for x in X); print(y, 'plays', len(X), 'days with a play', len(d), 'most in a day', max(d.values(), default=0), collections.Counter(x['day'][:7] for x in X))
u = p = dd = 0; S = L_ = 0
for x in sorted(M, key=lambda x: x['day']):
    d = x['l'] - x['p']; u += 0 if not d else 1 if d > 0 else -k(x['o']); S = S + 1 if d < 0 else 0 if d > 0 else S; L_ = max(L_, S); p = max(p, u); dd = max(dd, p - u)
print('units', round(u, 1), 'worst drop', round(dd, 1), 'longest losing run', L_)
print('\n=== signal from other books, bet at his ===')
G = collections.defaultdict(dict)
for x in R: G[x['g']][x['b']] = x
SG = ('68', '79', '71')
def sig(D, need):
    return sum(b in D and D[b]['ex'] >= .012-1e-9 for b in SG) >= need
def his(D, f=lambda x: True, books=MINE): 
    X = [D[b] for b in books if b in D and ok(D[b], -130) and f(D[b])]
    return max(X, key=lambda x: (x['l'], -k(x['o']))) if X else None
def run(n, need, f=lambda D, x: True, books=MINE):
    X = []
    for D in G.values():
        if sig(D, need):
            x = his(D, books=books)
            if x and f(D, x): X.append(x)
    line(n, X); return X
mid = lambda D: sorted(D[b]['l'] for b in SG if b in D)[(sum(b in D for b in SG)-1)//2]
for need in (1, 2, 3): run(f'{need}+ of DK/365/BR flag', need)
for need in (1, 2): run(f'{need}+ flag, his line >= theirs', need, lambda D, x: x['l'] >= max(D[b]['l'] for b in SG if b in D and D[b]['ex'] >= .012-1e-9))
for need in (1, 2): run(f'{need}+ flag, his line >= mid', need, lambda D, x: x['l'] >= mid(D))
run('1+ flag, not Fanatics', 1, books=('69', '75', '49')); run('1+ flag and his book flags', 1, lambda D, x: x['ex'] >= .012-1e-9)
print('his book flags, others do NOT:'); line('  any his book', [x for D in G.values() if any(b in D for b in SG) and not sig(D, 1) for x in [his(D, lambda x: x['ex'] >= .012-1e-9)] if x])
line('  Fanatics only', [D['2988'] for D in G.values() if '2988' in D and D['2988']['ex'] >= .012-1e-9 and any(b in D for b in SG) and not sig(D, 1)])
line('  Fanatics + others flag', [D['2988'] for D in G.values() if '2988' in D and D['2988']['ex'] >= .012-1e-9 and sig(D, 1)])
line('his books minus Fanatics', best([x for x in Q if x['b'] in ('69', '75', '49') and ok(x, -130)]))
F = [x['ex'] for x in R if x['b'] == '2988']; print('avg share over normal, Fanatics', sum(F)/len(F), {N[b]: round(sum(x['ex'] for x in R if x['b'] == b and x['y'] == 2027)/max(1, sum(x['b'] == b and x['y'] == 2027 for x in R)), 5) for b in N})
