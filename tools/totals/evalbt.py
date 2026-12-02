import json, gzip, sys, numpy as np
from collections import defaultdict
J = json.load(open('games.json')); G = J['games']; an2e = J['an2e']
G = [g for g in G if not g['nonD1'] and not g['day'].startswith('2022-02')]
G.sort(key=lambda g: (g['day'], g['id']))
# walk-forward bias fix: model runs a bit low (no overtime, late fouling), so add the running average miss of the last 1500 lined games
miss = []
for g in G:
    b = float(np.mean(miss[-1500:])) if len(miss) >= 300 else 0.8
    g['m'] = g['p_tot'] + b
    if g['close'] is not None: miss.append(g['actual'] - g['p_tot'])
def rec(bets):
    """bets: list of (side, line, actual) -> W, L, P, pct, units at -110"""
    W = sum(1 for s, l, a in bets if (a > l) == (s == 'o') and a != l); P = sum(1 for s, l, a in bets if a == l); L = len(bets) - W - P
    return W, L, P, (100 * W / (W + L) if W + L else 0), W * 100 / 110 - L
def show(name, bets, extra=''):
    W, L, P, pct, u = rec(bets)
    print(f'  {name:<34} {W:>5}-{L:<5} {pct:5.1f}%  {u:+7.1f}u  roi {100 * u / max(1, W + L):+5.1f}% {extra}')
BK = [(2, 4), (4, 6), (6, 8), (8, 99)]
def edges(S, key, model='m', title=''):
    print(title)
    for lo, hi in BK:
        for side in ('o', 'u', 'both'):
            B = []
            for g in S:
                e = g[model] - g[key]
                if lo <= abs(e) < hi and (side == 'both' or (e > 0) == (side == 'o')): B.append(('o' if e > 0 else 'u', g[key], g['actual']))
            show(f'edge {lo}-{hi if hi < 99 else "+"} {side}', B)
C = [g for g in G if g['close'] is not None]
print('lined games', len(C))
edges(C, 'close', title='== A. model vs CLOSING total, all seasons (ex Feb 2022 bad lines)')
for s in sorted({g['season'] for g in C}):
    B = [('o' if g['m'] > g['close'] else 'u', g['close'], g['actual']) for g in C if g['season'] == s and abs(g['m'] - g['close']) >= 4]
    show(f'{s} edge 4+ vs close', B)
O = [g for g in G if g.get('open') is not None and g['close'] is not None]
print('games with opener', len(O), 'avg |close-open|', round(float(np.mean([abs(g['close'] - g['open']) for g in O])), 2))
edges(O, 'open', title='== B. model vs OPENING total (2024-25 on), graded at the opener')
for s in sorted({g['season'] for g in O}):
    for lo in (3, 5):
        B = [g for g in O if g['season'] == s and abs(g['m'] - g['open']) >= lo]
        clv = float(np.mean([(g['close'] - g['open']) * (1 if g['m'] > g['open'] else -1) for g in B])) if B else 0
        show(f'{s} edge {lo}+ vs open', [('o' if g['m'] > g['open'] else 'u', g['open'], g['actual']) for g in B], f'CLV {clv:+.2f}')
print('  by month, edge 4+ vs open:')
for mth in ('11', '12', '01', '02', '03'):
    B = [g for g in O if g['day'][5:7] == mth and abs(g['m'] - g['open']) >= 4]
    clv = float(np.mean([(g['close'] - g['open']) * (1 if g['m'] > g['open'] else -1) for g in B])) if B else 0
    show(f'month {mth}', [('o' if g['m'] > g['open'] else 'u', g['open'], g['actual']) for g in B], f'CLV {clv:+.2f}')
# does the opener move toward the model? and is following the move worth anything
print('== line move: opener -> close')
for lo, hi in ((1, 2), (2, 3), (3, 99)):
    B = [g for g in O if lo <= abs(g['close'] - g['open']) < hi]
    show(f'move {lo}-{hi} follow move at CLOSE', [('o' if g['close'] > g['open'] else 'u', g['close'], g['actual']) for g in B])
    show(f'move {lo}-{hi} follow move at OPEN', [('o' if g['close'] > g['open'] else 'u', g['open'], g['actual']) for g in B])
# blend model + opener to predict close / actual
x = np.array([[g['m'] - g['open']] for g in O]); yc = np.array([g['close'] - g['open'] for g in O]); ya = np.array([g['actual'] - g['open'] for g in O])
print('  slope of (close-open) on (model-open):', round(float(np.linalg.lstsq(x, yc, rcond=None)[0][0]), 3), '| slope of (actual-open) on (model-open):', round(float(np.linalg.lstsq(x, ya, rcond=None)[0][0]), 3))
x = np.array([[g['m'] - g['close']] for g in C]); ya = np.array([g['actual'] - g['close'] for g in C])
print('  slope of (actual-close) on (model-close):', round(float(np.linalg.lstsq(x, ya, rcond=None)[0][0]), 3))

print('== C. tips, tested against the CLOSE (all seasons) and the OPEN (2024-25 on)')
def tip(name, f, side):
    for lab, S, key in (('close', C, 'close'), ('open', O, 'open')):
        B = [(side, g[key], g['actual']) for g in S if f(g, key)]
        show(f'{name} [{lab}]', B)
tip('under when total >= 155', lambda g, k: g[k] >= 155, 'u')
tip('under when total >= 160', lambda g, k: g[k] >= 160, 'u')
tip('over when total <= 125', lambda g, k: g[k] <= 125, 'o')
tip('under, all games', lambda g, k: True, 'u')
tip('under, November', lambda g, k: g['day'][5:7] == '11', 'u')
tip('under, March+ (tourney time)', lambda g, k: g['day'][5:7] in ('03', '04'), 'u')
tip('under, neutral site', lambda g, k: g['neutral'], 'u')
def hot(g, th):
    v = [g.get('tp3_' + k) - g.get('tp_' + k) for k in 'ha' if g.get('tp3_' + k) is not None and g.get('tp_' + k) is not None and g['gp_' + k] >= 8]
    return len(v) == 2 and (sum(v) >= th if th > 0 else sum(v) <= th)
tip('under: both hot from 3 last 3 gms', lambda g, k: hot(g, 0.10), 'u')
tip('over: both cold from 3 last 3 gms', lambda g, k: hot(g, -0.10), 'o')
def res(g, n, th):
    v = [g.get(f'res{n}_' + k) for k in 'ha']
    return all(x is not None for x in v) and g['gp_h'] >= 5 and g['gp_a'] >= 5 and (sum(v) >= th if th > 0 else sum(v) <= th)
tip('under: both teams overs last 5 (+15)', lambda g, k: res(g, 5, 15), 'u')
tip('over: both teams unders last 5 (-15)', lambda g, k: res(g, 5, -15), 'o')
tip('over: both teams overs last 5 (+15)', lambda g, k: res(g, 5, 15), 'o')
def tchg(g, th, early=True):
    v = [g['cur_t_' + k] - 0.7 * g['prev_t_' + k] for k in 'ha' if g.get('prev_t_' + k) is not None]
    ok = len(v) == 2 and min(g['gp_h'], g['gp_a']) >= 2 and (g['dn'] <= 45 if early else True)
    return ok and (sum(v) <= th if th < 0 else sum(v) >= th)
tip('under: teams slower than last yr, early', lambda g, k: tchg(g, -3), 'u')
tip('over: teams faster than last yr, early', lambda g, k: tchg(g, 3), 'o')
def first_conf(g): return g['confgame'] and 55 <= g['dn'] <= 75
tip('under: early conference games', lambda g, k: first_conf(g), 'u')
tip('over: big spread 15+ & total<140', lambda g, k: g.get('sp_close') is not None and abs(g['sp_close']) >= 15 and g[k] < 140, 'o')
tip('under: big spread 15+', lambda g, k: g.get('sp_close') is not None and abs(g['sp_close']) >= 15, 'u')
tip('under: tight spread <=3 total>=150', lambda g, k: g.get('sp_close') is not None and abs(g['sp_close']) <= 3 and g[k] >= 150, 'u')
# model + tempo agreement: edge AND projected possessions extreme
print('== D. model edge 4+ vs open, split by extra filters')
def f_split(name, f):
    B = [g for g in O if abs(g['m'] - g['open']) >= 4 and f(g)]
    show(name, [('o' if g['m'] > g['open'] else 'u', g['open'], g['actual']) for g in B])
f_split('unders only', lambda g: g['m'] < g['open'])
f_split('overs only', lambda g: g['m'] > g['open'])
f_split('both teams 8+ games', lambda g: min(g['gp_h'], g['gp_a']) >= 8)
f_split('either team < 5 games', lambda g: min(g['gp_h'], g['gp_a']) < 5)
f_split('conference game', lambda g: g['confgame'])
f_split('non-conference', lambda g: not g['confgame'])
f_split('total >= 150', lambda g: g['open'] >= 150)
f_split('total < 135', lambda g: g['open'] < 135)

# ---------- analysts ----------
P = json.load(gzip.open('data/an_picks.json.gz', 'rt'))
P = [p for p in P if p.get('period') in (None, 'game') and not p.get('live') and p.get('result') in ('win', 'loss', 'push') and p.get('odds') and (not p.get('created') or not p.get('start') or p['created'] <= p['start'])]
P.sort(key=lambda p: (p['day'], p.get('created') or ''))
def pu(p):
    o = p['odds']
    return (o / 100 if o > 0 else 100 / -o) if p['result'] == 'win' else (-1 if p['result'] == 'loss' else 0)
print('== E. Action Network over/under picks (full game, pre-game), 1 unit risked at the posted price:', len(P), 'picks', P[0]['day'], 'to', P[-1]['day'])
tot = defaultdict(lambda: [0, 0, 0, 0.0])
for p in P:
    r = tot[p['name']]; r[0] += p['result'] == 'win'; r[1] += p['result'] == 'loss'; r[2] += p['result'] == 'push'; r[3] += pu(p)
allu = sum(pu(p) for p in P); print(f'  everyone: {sum(p["result"] == "win" for p in P)}-{sum(p["result"] == "loss" for p in P)}  {allu:+.1f}u  roi {100 * allu / len(P):+.1f}%')
for side in ('over', 'under'):
    S = [p for p in P if p['type'] == side]; u = sum(pu(p) for p in S); print(f'  all {side}s: {sum(p["result"] == "win" for p in S)}-{sum(p["result"] == "loss" for p in S)}  {u:+.1f}u roi {100 * u / len(S):+.1f}%')
print('  analysts with 50+ graded totals picks (full history, not walk-forward):')
for n, r in sorted(tot.items(), key=lambda kv: -kv[1][3]):
    if r[0] + r[1] >= 50: print(f'    {n:<28} {r[0]}-{r[1]}-{r[2]}  {r[3]:+.1f}u  roi {100 * r[3] / (r[0] + r[1] + r[2]):+.1f}%')
print('  walk-forward (judged only on the analyst\'s totals record before that day):')
for mn in (30, 50, 100):
    run = defaultdict(lambda: [0, 0.0]); day_buf = []; cur = None; F = []; byseason = defaultdict(lambda: [0, 0.0])
    for p in P:
        if p['day'] != cur:
            for q in day_buf: run[q['name']][0] += 1; run[q['name']][1] += pu(q)
            day_buf = []; cur = p['day']
        r = run[p['name']]
        if r[0] >= mn and r[1] > 0: F.append(p); byseason[p['season']][0] += 1; byseason[p['season']][1] += pu(p)
        day_buf.append(p)
    u = sum(pu(p) for p in F)
    print(f'    up on {mn}+ prior totals picks: {sum(p["result"] == "win" for p in F)}-{sum(p["result"] == "loss" for p in F)}  {u:+.1f}u  roi {100 * u / max(1, len(F)):+.1f}%   by season: ' + ', '.join(f'{s}: {100 * v[1] / v[0]:+.1f}% ({v[0]})' for s, v in sorted(byseason.items())))
    if mn == 50: FOL = F
# model + analyst agreement
byid = {g['id']: g for g in G}
print('  profitable-to-date analysts (50+) crossed with the model (model vs the pick\'s own number):')
for name, f in (('model agrees by 2+', lambda e: e >= 2), ('model agrees 0-2', lambda e: 0 <= e < 2), ('model disagrees 0-2', lambda e: -2 < e < 0), ('model disagrees by 2+', lambda e: e <= -2)):
    S = []
    for p in FOL:
        g = byid.get(an2e.get(str(p['gid'])) or an2e.get(p['gid']))
        if not g or p.get('value') is None: continue
        e = (g['m'] - p['value']) * (1 if p['type'] == 'over' else -1)
        if f(e): S.append(p)
    u = sum(pu(p) for p in S); print(f'    {name:<24} {sum(p["result"] == "win" for p in S)}-{sum(p["result"] == "loss" for p in S)}  {u:+.1f}u  roi {100 * u / max(1, len(S)):+.1f}%')
print('  all analysts crossed with the model:')
for name, f in (('model agrees by 3+', lambda e: e >= 3), ('model disagrees by 3+', lambda e: e <= -3)):
    S = []
    for p in P:
        g = byid.get(an2e.get(str(p['gid'])))
        if not g or p.get('value') is None: continue
        e = (g['m'] - p['value']) * (1 if p['type'] == 'over' else -1)
        if f(e): S.append(p)
    u = sum(pu(p) for p in S); print(f'    {name:<24} {sum(p["result"] == "win" for p in S)}-{sum(p["result"] == "loss" for p in S)}  {u:+.1f}u  roi {100 * u / max(1, len(S)):+.1f}%')
