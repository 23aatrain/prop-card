#!/usr/bin/env python3
"""Correlated parlay check for the NFL pre-game board (Aidan, Dec 24 2026: "Can our pregame log check for correlated parlays").

For every game on the board that hasn't started, each two picks with a model chance and a price are matched against the backtested
correlation table (tools/nfl_corr.json: 2018 to 2026, by position and stat, kept only at 0.10 or stronger with the same sign in
2018-23 and 2024-26). Adds g['parlays'] = dict(pairs=[...], stacks=[...], clash=[...], unpriced=n).
  pairs  two picks that help each other AND are each a positive edge on their own at the board's price
         (proven = both picks are also in a market with a backtested edge)
  stacks 3 or 4 different players (a team side can be one leg) where every pick links to another at 0.10+ and no two work against
         each other, same rules as pairs. Backtest: actual hits came within 1-2% of this formula on 260 three- and four-player stacks.
  clash  two picks with positive edges that work against each other (don't parlay these)
There is no same-game-parlay price feed, so a pair is never called profitable: `need` is the price that leaves a 5% edge,
`fair` is break-even. Joint chance = Gaussian copula at the model's own chances (checked against alt lines in the backtest).
usage as a module: add_parlays(board); by hand: python3 tools/nfl_corr.py nfl-data/pregame.json  (prints, writes nothing)
"""
import csv, json, math, os, re, subprocess, sys
from datetime import datetime, timezone
from itertools import combinations
from statistics import NormalDist

HERE = os.path.dirname(os.path.abspath(__file__))
ROSTER = 'https://github.com/nflverse/nflverse-data/releases/download/rosters/roster_{y}.csv'
STAT = {'receiving yards': 'rec_yds', 'rushing yards': 'rush_yds', 'passing yards': 'pass_yds', 'pass completions': 'pass_cmp',
        'receptions': 'rec', 'rush attempts': 'rush_att', 'tackles + assists': 'tkl'}
FIX = {'JAC': 'JAX', 'LAR': 'LA', 'WSH': 'WAS'}
POS = {'FB': 'RB', 'HB': 'RB', 'QB': 'QB', 'RB': 'RB', 'WR': 'WR', 'TE': 'TE'}
CUSHION = 1.05
N = NormalDist()


def tm(t): return FIX.get(t, t)
def norm(s): return re.sub(r'(jr|sr|ii|iii|iv|v)$', '', re.sub(r'[^a-z ]', '', str(s).lower()).strip()).replace(' ', '')
def dec(o): return 1 + (100 / -o if o < 0 else o / 100)


def american(p, up=False):
    """Fair price for chance p. up=True rounds toward the bettor needing more."""
    d = 1 / p - 1
    v = d * 100 if d >= 1 else -100 / d
    return int(math.ceil(v) if up else round(v))


def joint(pa, pb, phi):
    """P(both) for two picks at chances pa, pb whose hit/miss correlation at 50/50 is phi."""
    r = math.sin(math.pi * phi / 2); x, y, n = N.inv_cdf(pa), N.inv_cdf(pb), 100; h = r / n
    f = lambda t: math.exp(-(x * x - 2 * t * x * y + y * y) / (2 * (1 - t * t))) / (2 * math.pi * math.sqrt(1 - t * t))
    return pa * pb + h / 3 * sum((1 if k in (0, n) else 4 if k % 2 else 2) * f(k * h) for k in range(n + 1))


def halton(i, b):
    f, r = 1.0, 0.0
    while i: f /= b; r += f * (i % b); i //= b
    return r


def joint_n(ps, phis, n=3000):
    """P(all) for 3+ picks. phis[(i, j)] with i < j. Genz's method on a fixed point set, so reruns give the same number."""
    k = len(ps); C = [[1.0 if i == j else math.sin(math.pi * phis[min(i, j), max(i, j)] / 2) for j in range(k)] for i in range(k)]
    L = [[0.0] * k for _ in range(k)]
    for i in range(k):
        for j in range(i + 1):
            v = C[i][j] - sum(L[i][m] * L[j][m] for m in range(j))
            if i == j: L[i][i] = math.sqrt(max(v, 1e-6))
            else: L[i][j] = v / L[j][j]
    h = [N.inv_cdf(p) for p in ps]; tot = 0.0
    for t in range(1, n + 1):
        y, e, f = [], N.cdf(h[0]), N.cdf(h[0])
        for i in range(1, k):
            y.append(N.inv_cdf(min(max(halton(t, (2, 3, 5)[i - 1]) * e, 1e-12), 1 - 1e-12)))
            e = N.cdf((h[i] - sum(L[i][m] * y[m] for m in range(i))) / L[i][i]); f *= e
        tot += f
    return tot / n


def positions(year):
    txt = subprocess.run(['curl', '-sSfL', '--max-time', '60', ROSTER.format(y=year)], capture_output=True, text=True, check=True).stdout
    return {(norm(r['full_name']), tm(r['team'])): POS.get(r['position'], 'DEF' if r['position'] in ('LB', 'DB', 'DL') else r['position'])
            for r in csv.DictReader(txt.splitlines())}


def legs(g, pos):
    out, skipped = [], 0
    for p in g.get('props', []):
        b, st, t = p.get('best') or {}, STAT.get(p['stat']), tm(p['team'])
        ps = pos.get((norm(p['player']), t))
        if not (b.get('p') and b.get('odds') and st and ps): skipped += 1; continue
        if p.get('price_ok') is False: skipped += 1; continue
        out.append(dict(who=norm(p['player']), team=t, pos=ps, stat=st, side=p['side'], p=b['p'], odds=b['odds'], book=b.get('book'), proven=p.get('status') != 'no edge',
                        text=f"{p['player']} ({t}) {p['side']} {b['line']} {p['stat']}"))
    home, away = tm(g['home']), tm(g['away']); seen = set()
    for l in g.get('lines', []):
        gr, m = l.get('grade') or {}, l.get('market')
        if m not in ('spread', 'moneyline') or not gr.get('p') or not gr.get('odds'): continue
        t = tm(str(l['side']).split()[0])
        if t not in (home, away) or (m, t) in seen: continue
        seen.add((m, t))
        out.append(dict(who='TEAM', team=t, pos='TEAM', stat='cover' if m == 'spread' else 'win', side='Over', p=gr['p'], odds=gr['odds'], book=None, proven=gr.get('status') == 'profitable',
                        text=l['play'] if m == 'spread' else f'{t} to win'))
    for x in out: x['edge'] = x['p'] - 1 / dec(x['odds'])
    return out, skipped


def lookup(T, a, b):
    if a['pos'] == b['pos'] == 'TEAM': return None
    rel = 'self' if a['who'] == b['who'] and a['team'] == b['team'] else 'same' if a['team'] == b['team'] else 'opp'
    v = T.get('|'.join([rel, a['pos'], a['stat'], b['pos'], b['stat']])) or T.get('|'.join([rel, b['pos'], b['stat'], a['pos'], a['stat']]))
    return (v[0] * (1 if a['side'] == b['side'] else -1), v[1]) if v else None


def weak(A, a, b):
    """The measured link between two picks even when it's too small to count alone. None if it was never measured."""
    rel = 'same' if a['team'] == b['team'] else 'opp'
    v = A.get('|'.join([rel, a['pos'], a['stat'], b['pos'], b['stat']]), A.get('|'.join([rel, b['pos'], b['stat'], a['pos'], a['stat']])))
    return None if v is None else v * (1 if a['side'] == b['side'] else -1)


def row(L, j, **k):
    return dict(legs=[x['text'] for x in L], odds=[x['odds'] for x in L], books=[x['book'] for x in L], p=round(j, 3), proven=all(x['proven'] for x in L), **k)


def price(j): return dict(fair=american(j), need=american(j / CUSHION, True))


def check(g, T, pos, A=None):
    L, skipped = legs(g, pos); good, clash, stacks = [], [], []; L = [x for x in L if x['edge'] > 0]
    for a, b in combinations(L, 2):
        v = lookup(T, a, b)
        if not v: continue
        phi, n = v; j = joint(a['p'], b['p'], phi); d = row([a, b], j, corr=round(phi, 2), games=n)
        if phi > 0: good.append(dict(d, **price(j)))
        else: clash.append(d)
    for k in (3, 4):
        for S in combinations(L, k) if A else ():
            if len({(x['who'], x['team']) for x in S}) < k or sum(x['pos'] == 'TEAM' for x in S) > 1: continue
            ph = {(i, j): weak(A, S[i], S[j]) for i, j in combinations(range(k), 2)}
            if any(v is None or v < -0.03 for v in ph.values()): continue
            if any(max(v for ij, v in ph.items() if i in ij) < 0.10 for i in range(k)): continue
            j = joint_n([x['p'] for x in S], ph); stacks.append(row(S, j, **price(j)))
    rank = lambda x: (-x['proven'], -x['p'])
    return dict(pairs=sorted(good, key=rank), stacks=sorted(stacks, key=rank)[:5], clash=clash, unpriced=skipped)


def add_parlays(B, now=None):
    J = json.load(open(os.path.join(HERE, 'nfl_corr.json'))); now = now or datetime.now(timezone.utc)
    pos = positions(B.get('season') or now.year); n = c = s = 0
    for g in B.get('games', []):
        if datetime.fromisoformat(g['start'].replace('Z', '+00:00')) <= now: continue
        g['parlays'] = check(g, J['pairs'], pos, J['all']); s += len(g['parlays']['stacks']); n += len(g['parlays']['pairs']); c += len(g['parlays']['clash'])
    return f'correlated parlays: {n} pairs that help each other, {s} stacks of 3+, {c} that clash'


if __name__ == '__main__':
    B = json.load(open(sys.argv[1])); print(add_parlays(B, datetime.fromisoformat(sys.argv[2]) if len(sys.argv) > 2 else None))
    for g in B['games']:
        x = g.get('parlays')
        if x and (x['pairs'] or x['stacks'] or x['clash'] or x['unpriced']): print(g['game'], json.dumps(x, indent=1))
