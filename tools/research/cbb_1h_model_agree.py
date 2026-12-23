"""CBB 1H Unders (moving cutoff, flat 48%) split by whether the totals model also likes the full-game Under (Aidan, Dec 23 2026). One-off.
Model = totals model v2 refitted on the OTHER season, so no game is graded by a model that saw it. 2024-25 and 2025-26.
  python3 tools/research/cbb_1h_model_agree.py an.json.gz games.json      (cbb-halves-hist branch; tools/totals/model.py output)"""
import sys, json, gzip, random
import numpy as np
A = json.load(gzip.open(sys.argv[1])); T = json.load(open(sys.argv[2])); BK = ('69', '68', '79', '71'); NORM = (.4652, .000492)
V = json.load(open('tools/totals/v2_coef.json')); F = V['features']
s_ = lambda g, a: None if g.get(a + '_h') is None or g.get(a + '_a') is None else g[a + '_h'] + g[a + '_a']
def feats(g):
    d = lambda k: None if g.get('tp3_' + k) is None or g.get('tp_' + k) is None else g['tp3_' + k] - g['tp_' + k]
    r = None if g.get('rest_h') is None or g.get('rest_a') is None else max(0, min(10, min(g['rest_h'], g['rest_a'])))
    x = dict(diff=g['p_tot'] - g['open'], open=g['open'], p_poss=g['p_poss'], pace_gap=abs(g['cur_t_h'] - g['cur_t_a']), tp_sum=s_(g, 'tp'), otp_sum=s_(g, 'otp'), tpr_sum=s_(g, 'tpr'), ftr_sum=s_(g, 'ftr'),
             luck3_h=d('h'), luck3_a=d('a'), res3=(g.get('res3_h') or 0) + (g.get('res3_a') or 0), res5=(g.get('res5_h') or 0) + (g.get('res5_a') or 0), rest_min=r, gp_min=min(g['gp_h'], g['gp_a']), dn=g['dn'], neu=float(bool(g['neutral'])))
    return [x[f] for f in F]
G = [g for g in T['games'] if g['season'] in (2025, 2026) and g.get('open') is not None and g.get('an') and not g['nonD1']]
X = np.array([[np.nan if v is None else v for v in feats(g)] for g in G], float); y = np.array([g['actual'] - g['open'] for g in G]); S = np.array([g['season'] for g in G]); gp = X[:, F.index('gp_min')]
for te, tr in ((2025, 2026), (2026, 2025)):
    I = (S == tr) & (gp >= 5); med = np.nanmedian(X[I], 0); Z = np.where(np.isnan(X), med, X); mu, sd = Z[I].mean(0), Z[I].std(0); Z = (Z - mu) / sd
    b = np.linalg.solve(Z[I].T @ Z[I] + 50 * np.eye(len(F)), Z[I].T @ (y[I] - y[I].mean()))
    for i in np.where(S == te)[0]: G[i]['mt'] = G[i]['open'] + float(y[I].mean() + Z[i] @ b)
M = {g['an']: g for g in G}
k = lambda o: 100 / o if o > 0 else -o / 100
def rec(X, d='d', o='o'):
    w = sum(x[d] > 0 for x in X); l = sum(x[d] < 0 for x in X); t = sum(k(x[o]) for x in X if x[d]); r = w - sum(k(x[o]) for x in X if x[d] < 0)
    return f"{w}-{l} {100*w/max(1,w+l):.1f}% {100*r/t if t else 0:+.1f}%"
def line(n, X, **kw): print(f"{n:34} {rec(X, **kw)} | {' '.join(f'{y}: {rec([x for x in X if x[chr(121)]==y], **kw)}' for y in (2025, 2026))}")
def ci(n, X):
    X = [x for x in X if x['d']]; print(n, len(X))
P = []
for r in A:
    g = M.get(r['id'])
    if not g or None in (r['h1h'], r['h1a'], r['hp'], r['ap']) or r['status'] != 'complete': continue
    best = None
    for b in BK:
        L = r['L'].get(b) or {}; e, f = L.get('event') or {}, L.get('firsthalf') or {}; fg, u, sp = e.get('u') or e.get('o'), f.get('u'), e.get('sh')
        if not fg or not u or not u[1] or not sp or not 100 <= fg[0] <= 200 or not 40 <= u[0] <= 110: continue
        x = dict(y=g['season'], sh=u[0]/fg[0], ex=u[0]/fg[0] - NORM[0] - NORM[1]*min(abs(sp[0]), 30), d=u[0]-r['h1h']-r['h1a'], o=u[1], sp=abs(sp[0]), fg=fg[0], fo=fg[1] or -110, fd=fg[0]-r['hp']-r['ap'],
                 mn=fg[0]-g['mt'], mo=g['open']-g['mt'], ok=g['dn'] >= 30 and min(g['gp_h'], g['gp_a']) >= 8, l1=u[0], pts=r['h1h']+r['h1a'])
        if best is None or x['sh'] > best['sh']: best = x
    if best: P.append(best)
print('games with a 1H line and a model total', len(P), {y: sum(x['y'] == y for x in P) for y in (2025, 2026)})
R = {'MOVING CUTOFF': [x for x in P if x['ex'] >= .012-1e-9], 'FLAT 48%': [x for x in P if x['sh'] >= .48-1e-9], 'ALL 1H UNDERS': P}
for n, X in R.items():
    print('\n==', n); line('all', X)
    for nm, key in (('model vs current total', 'mn'), ('model vs opener', 'mo')):
        for c, f in (('Under by any', lambda v: v > 0), ('Under by 1+', lambda v: v >= 1), ('Under by 2+', lambda v: v >= 2), ('Under by 3+', lambda v: v >= 3), ('Over by any', lambda v: v < 0), ('Over by 2+', lambda v: v <= -2)): line(f'{nm}: {c}', [x for x in X if f(x[key])])
    line('Dec on, 8+ games: current, Under', [x for x in X if x['ok'] and x['mn'] > 0]); line('Dec on, 8+ games: current, Over', [x for x in X if x['ok'] and x['mn'] < 0])
    line('full-game Under, model Under 2+ (now)', [x for x in X if x['mn'] >= 2], d='fd', o='fo')
random.seed(1)
for n in ('MOVING CUTOFF', 'FLAT 48%'):
    X = [x for x in R[n] if x['d']]; w = [x['d'] > 0 for x in X]; u = [x['mn'] > 0 for x in X]
    gap = lambda w: sum(a for a, b in zip(w, u) if b)/sum(u) - sum(a for a, b in zip(w, u) if not b)/(len(u)-sum(u))
    g0 = gap(w); c = 0
    for _ in range(4000): random.shuffle(w); c += abs(gap(w)) >= abs(g0)
    print(n, 'agree minus disagree', round(100*g0, 1), 'pts; chance by luck', c/4000)
