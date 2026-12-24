"""CBB spread model v2 (Aidan, Dec 23 2026: "For CBB can you look to improve the spread bets and track it like you do for model V2?").
PAPER ONLY: it changes no real bet, model line or Discord alert.

Predicts how many points the opening spread (Action Network book 30) will move by the close, from pre-game numbers only:
  mkt      power ratings solved from past CLOSING spreads (20-day half-life): what the market already thinks of each team
  pts      ratings from final margins (blowouts shrunk past 20, 90-day half-life)
  luck     the same after taking out 3-point and free-throw shooting luck
  fast     final-margin ratings with a 22-day half-life
  plus the opener itself, results against the spread (last 3 / last 10), last game's surprise, recent shooting luck, rest, games in the last
  7 days, consecutive games away from home, and home court. All as home minus away.
Pick = 1+ point of predicted move ("edge"), December on, both teams 8+ games. Walk-forward: a game only ever sees earlier days.
The coefficients in tools/spreads/v2_coef.json are frozen (fit on 2024-25 and 2025-26); results.txt has the blind test.

V3 (Aidan, Dec 23 2026: "look for ways to improve spreads with numbers less than 20?"): the same idea, trained only on spreads under 20, with
closing-line ratings that lean harder on each team's own lines (mk3) and three new inputs: how far each team's openers have moved for or
against it so far this season (mv5, mv15) and the same by conference (mvc). Frozen in v3_coef.json; results.txt has the tests.

usage: python3 tools/spreads/model.py <data dir> <games.json from tools/totals/model.py> [out model_spreads.json]
       TRAIN=1 python3 tools/spreads/model.py <data dir> <games.json>     refits v2_coef.json and prints the blind test"""
import json, gzip, os, sys
from collections import defaultdict
from datetime import date, datetime, timezone
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
FEATS = ['mkt', 'luck', 'pts', 'fast', 'open', 'ats3', 'ats10', 'last', 'lk', 'rest', 'g7', 'away_run', 'site']
FEATS3 = ['mk3', 'luck', 'pts', 'fast'] + FEATS[4:] + ['mv5', 'mv15', 'mvc']
RATE = dict(mk3=(.15, 20), mkt=(.6, 20), pts=(2.5, 90), luck=(2.5, 90), fast=(2.5, 22))   # ridge strength, half-life in days
EDGE, MIN_GP, MAX_MOVE = 1.0, 8, 12


def fl(x): return float(x) if x not in (None, '') else None


def solve(H, n, prior, lam, w):
    h, a, y, s = H[:, 0].astype(int), H[:, 1].astype(int), H[:, 2], H[:, 3]
    M = np.zeros((n + 1, n + 1)); b = np.zeros(n + 1); N = np.full_like(h, n)
    for i, j, v in ((h, h, w), (a, a, w), (h, a, -w), (a, h, -w), (h, N, w * s), (N, h, w * s), (a, N, -w * s), (N, a, -w * s)): np.add.at(M, (i, j), v)
    M[n, n] += (w * s * s).sum() + 20; b[n] += 20 * 3.2 + (w * s * y).sum()
    np.add.at(b, h, w * y); np.add.at(b, a, -w * y)
    M[np.arange(n), np.arange(n)] += lam; b[:n] += lam * prior
    return np.linalg.solve(M, b)


def feats(R, n, log, ix, hid, aid, neutral, day):
    h, a = ix[hid], ix[aid]; site = 0. if neutral else 1.
    r = {'p_' + k: float(R[k][h] - R[k][a] + R[k][n] * site) for k in RATE}; r['site'] = site
    D = date.fromisoformat(day); v = {}
    for t, k in ((hid, 'h'), (aid, 'a')):
        L = log[t]; at = [x['ats'] for x in L if x['ats'] is not None]
        v[k] = dict(ats3=float(np.mean(at[-3:])) if at else 0., ats10=float(np.sum(at[-10:]) / (len(at[-10:]) + 4)), last=L[-1]['res'] / 10 if L else 0.,
                    lk=float(np.mean([x['lk'] for x in L[-4:]])) if L else 0., rest=min(10, (D - date.fromisoformat(L[-1]['day'])).days) if L else 10,
                    g7=sum((D - date.fromisoformat(x['day'])).days <= 7 for x in L), away_run=next((i for i, x in enumerate(reversed(L)) if x['home']), len(L)))
    r.update({q: float(v['h'][q] - v['a'][q]) for q in v['h']}); r['gp'] = min(len(log[hid]), len(log[aid]))
    return r


def vec(m, opn, F=FEATS):
    """Model inputs for one game at home opening line `opn`."""
    return [-opn if k == 'open' else m['p_' + k] + opn if k in RATE else m[k] for k in F]


def predict(C, m, opn):
    """Points the home side is expected to gain by the close (+ = the home side is the bet at the opener)."""
    return C['intercept'] + sum(c * (x - mu) / sd for c, x, mu, sd in zip(C['coef'], vec(m, opn, C['features']), C['mu'], C['sd']))


ENDS = {}   # season -> ratings at its end, filled by build()


def build(dd, gp, prior=None):
    """prior: ratings at the end of the season before the first one in the data (women's runs carry only two seasons)"""
    load = lambda n: json.load(gzip.open(os.path.join(dd, n + '.json.gz'), 'rt'))
    J = json.load(open(gp))['games']; A = {a['id']: a for a in load('an_games')}; E = {g['id']: g for g in load('espn_games')}
    try: U = load('upcoming')
    except Exception: U = []
    rows, up, prev = [], [], prior or {}
    for se in sorted({g['season'] for g in J}):
        G = [g for g in J if g['season'] == se]; last = se == max(g['season'] for g in J)
        ids = {E[g['id']][s]['id'] for g in G for s in ('home', 'away')}
        if last: ids |= {u[s]['id'] for u in U if u['season'] == se for s in ('home', 'away')}
        ids = sorted(ids); ix = {t: i for i, t in enumerate(ids)}; n = len(ids)
        P = {k: np.array([prev.get(k, {}).get(t, -14 if prev else 0) * .8 for t in ids]) for k in RATE}
        H = {k: [] for k in RATE}; R = {k: np.r_[P[k], 3.2] for k in RATE}; log = defaultdict(list)
        by = defaultdict(list); mv = defaultdict(list); cf = defaultdict(list); conf = {}   # opener -> close moves this season, by team and by conference
        for g in G:
            for s in ('home', 'away'): conf[E[g['id']][s]['id']] = E[g['id']][s].get('conf')
        def moves(h, a):
            f = lambda L, n, s: sum(L[-n:]) / (len(L[-n:]) + s); ch, ca = conf.get(h), conf.get(a)
            return dict(mv5=f(mv[h], 5, 3) - f(mv[a], 5, 3), mv15=f(mv[h], 15, 6) - f(mv[a], 15, 6), mvc=0. if ch == ca else f(cf[ch], 60, 20) - f(cf[ca], 60, 20))
        for g in G: by[g['day']].append(g)
        d0 = date.fromisoformat(min(by))
        def close(g):
            a = A.get(g.get('an')) or {}; c = a.get('sp_close')
            return c if c is not None else (a.get('latest') or [None] * 4)[3]
        for day in sorted(by):
            dn = (date.fromisoformat(day) - d0).days
            for g in by[day]:
                e = E[g['id']]; r = feats(R, n, log, ix, e['home']['id'], e['away']['id'], g['neutral'], day)
                r.update(moves(e['home']['id'], e['away']['id'])); r.update(id=g['id'], season=se, day=day, dn=dn, home=g['home'], away=g['away'], nonD1=g['nonD1'], margin=fl(e['home']['pts']) - fl(e['away']['pts']),
                         open=(A.get(g.get('an')) or {}).get('sp_open'), close=close(g)); rows.append(r)
            for g in by[day]:
                e = E[g['id']]; hh, aa = e['home'], e['away']; h, a = ix[hh['id']], ix[aa['id']]; site = 0. if g['neutral'] else 1.
                mr = 0. if g['ot'] else fl(hh['pts']) - fl(aa['pts'])   # overtime games were tied after 40 minutes
                cl = None if day.startswith('2022-02') or g['nonD1'] else close(g)   # Feb 2022: bad lines in the feed
                cap = lambda m: float(np.sign(m) * (min(abs(m), 20) + max(0, abs(m) - 20) * .4))
                try:
                    q = [fl(t[k]) for t in (hh, aa) for k in ('tpa', 'tpm', 'fta', 'ftm')]
                    lk = 3 * ((q[1] - .34 * q[0]) - (q[5] - .34 * q[4])) * .75 + ((q[3] - .71 * q[2]) - (q[7] - .71 * q[6])) * .6
                except Exception: lk = 0.
                H['pts'].append((h, a, cap(mr), site, dn)); H['fast'].append((h, a, cap(mr), site, dn)); H['luck'].append((h, a, cap(mr - lk), site, dn))
                if cl is not None: H['mkt'].append((h, a, -cl, site, dn)); H['mk3'].append((h, a, -cl, site, dn))
                exp = R['pts'][h] - R['pts'][a] + R['pts'][n] * site
                for t, sg, ho in ((hh['id'], 1, True), (aa['id'], -1, False)):
                    log[t].append(dict(day=day, ats=None if cl is None else float(np.clip(sg * (mr + cl), -25, 25)), res=float(np.clip(sg * (mr - exp), -30, 30)), lk=sg * lk, home=ho and not g['neutral']))
            for g in by[day]:
                op, cl = (A.get(g.get('an')) or {}).get('sp_open'), close(g)
                if op is None or cl is None or abs(op - cl) > MAX_MOVE or g['nonD1']: continue
                h, a = E[g['id']]['home']['id'], E[g['id']]['away']['id']; mv[h].append(op - cl); mv[a].append(cl - op)
                if conf[h] != conf[a]: cf[conf[h]].append(op - cl); cf[conf[a]].append(cl - op)
            for k, (lam, hl) in RATE.items():
                X = np.array(H[k])
                if len(X) > 20: R[k] = solve(X, n, P[k], lam, .5 ** ((dn - X[:, 4]) / hl))
        if last:
            for u in U:
                if u['season'] != se: continue
                hid, aid = u['home']['id'], u['away']['id']; r = feats(R, n, log, ix, hid, aid, u['neutral'], u['day']); r.update(moves(hid, aid))
                up.append(dict(date=u['day'], start=u['utc'], home=u['home']['name'], away=u['away']['name'], neutral=u['neutral'],
                               ok=bool(u['day'][5:7] != '11' and r['gp'] >= MIN_GP), v2={k: round(float(x), 4) for k, x in r.items()}))
        prev = {k: {t: float(R[k][i] - np.median(R[k][:n])) for t, i in ix.items()} for k in RATE}; ENDS[se] = prev
    return rows, up


def fit(S, alpha=200, F=FEATS, cap=99, clip=99):
    S = [g for g in S if abs(g['open'] - g['close']) <= MAX_MOVE and abs(g['open']) < cap]   # bigger "moves" are feed errors; training only, never the test
    X = np.array([vec(g, g['open'], F) for g in S]); mu, sd = X.mean(0), X.std(0) + 1e-9; Z = np.c_[np.ones(len(X)), (X - mu) / sd]
    b = np.linalg.solve(Z.T @ Z + alpha * np.diag([0] + [1] * X.shape[1]), Z.T @ np.clip([g['open'] - g['close'] for g in S], -clip, clip))
    return dict(version='spread v3' if F is FEATS3 else 'spread v2', features=F, intercept=float(b[0]), coef=b[1:].tolist(), mu=mu.tolist(), sd=sd.tolist())


def record(B):
    """B: (side sign, game). Record at the opener and at the close, and points of line movement our way."""
    def r(k):
        d = [s * (g['margin'] + g[k]) for s, g in B]; w, l = sum(x > 0 for x in d), sum(x < 0 for x in d)
        return dict(w=w, l=l, p=len(d) - w - l, pct=round(100 * w / (w + l), 1) if w + l else None)
    m = [s * (g['open'] - g['close']) for s, g in B]
    return dict(at_open=r('open'), vs_close=r('close'), clv_avg=round(float(np.mean(m)), 2) if m else None, clv_beat=sum(x > 0 for x in m), clv_against=sum(x < 0 for x in m), n=len(B))


def picks(C, S, edge=EDGE):
    return [(1 if p > 0 else -1, g) for g in S for p in [predict(C, g, g['open'])] if abs(p) >= edge]


if __name__ == '__main__':
    rows, up = build(sys.argv[1], sys.argv[2]); cp = os.path.join(HERE, 'v2_coef.json')
    L = [g for g in rows if g['open'] is not None and g['close'] is not None and not g['nonD1'] and g['gp'] >= MIN_GP and g['day'][5:7] not in ('10', '11')]
    if os.environ.get('TRAIN'):
        T = {s: [g for g in L if g['season'] == s] for s in (2025, 2026)}
        for e in (.5, .75, 1., 1.25, 1.5):
            a, b = picks(fit(T[2026]), T[2025], e), picks(fit(T[2025]), T[2026], e)
            print(f'edge {e}+  both', record(a + b)); print('    2024-25', record(a)); print('    2025-26', record(b))
        C = fit(T[2025] + T[2026]); C['trained'] = 'Ridge(alpha=200) on opening minus closing home spread, 2024-25 and 2025-26, December on, both teams 8+ games'
        json.dump(C, open(cp, 'w'), indent=1)
        U = {s: [g for g in T[s] if abs(g['open']) < 20] for s in T}; f3 = lambda S: fit(S, F=FEATS3, cap=20, clip=4)
        for e in (.75, 1., 1.25, 1.5, 2.):
            a, b = picks(f3(T[2026]), U[2025], e), picks(f3(T[2025]), U[2026], e)
            print(f'V3, spreads under 20, edge {e}+  both', record(a + b)); print('    2024-25', record(a)); print('    2025-26', record(b))
        C3 = f3(T[2025] + T[2026]); C3['trained'] = 'Ridge(alpha=200) on opening minus closing home spread (clipped at 4), spreads under 20, 2024-25 and 2025-26'
        json.dump(C3, open(os.path.join(HERE, 'v3_coef.json'), 'w'), indent=1)
        N = [g for g in rows if g['season'] == 2027 and g['day'][5:7] == '11' and g['open'] is not None and g['close'] is not None and not g['nonD1'] and g['gp'] >= 3]
        print('November 2026, 3+ games (never fit on, outside the December rule)', record(picks(C, N)))
        for e in (1., 1.25, 1.5): print(f'V3 November 2026, under 20, edge {e}+', record(picks(C3, [g for g in N if abs(g['open']) < 20], e)))
    C = json.load(open(cp)); cur = [g for g in L if g['season'] == max(x['season'] for x in rows) and g['season'] > 2026]
    chk = {str(e): record(picks(C, cur, e)) for e in (.75, 1., 1.25, 1.5)}
    print('this season, December on, every pick at the opener:', len(cur), 'games', json.dumps(chk))
    # does the current spread model (its saved morning lines, cbb-data/scorecard_games.json) back the pick? (Aidan, Dec 23 2026: "Sure test that")
    try: SC = {(x['date'], x['away'], x['home']): x['model'] for x in json.load(open(os.path.join(HERE, '..', '..', 'cbb-data', 'scorecard_games.json')))['games']}
    except Exception as e: print('scorecard unavailable', e); SC = {}
    J = [(s, g, s * (g['open'] - SC[(g['day'], g['away'], g['home'])])) for s, g in picks(C, cur) if SC.get((g['day'], g['away'], g['home'])) is not None]
    split = {k: record([(s, g) for s, g, d in J if f(d)]) for k, f in (('agree', lambda d: d > 0), ('disagree', lambda d: d <= 0), ('agree2', lambda d: d >= 2), ('agree4', lambda d: d >= 4), ('disagree2', lambda d: d <= -2))}
    N4 = [(1 if g['open'] > SC[k] else -1, g) for g in rows if g['season'] > 2026 and g['day'][5:7] not in ('10', '11') and g['open'] is not None and g['close'] is not None and abs(g['open']) < 20
          for k in [(g['day'], g['away'], g['home'])] if SC.get(k) is not None and abs(g['open'] - SC[k]) >= 4]
    C3 = json.load(open(os.path.join(HERE, 'v3_coef.json'))); c20 = [g for g in cur if abs(g['open']) < 20]
    J3 = [(s, g, s * (g['open'] - SC[k])) for s, g in picks(C3, c20) for k in [(g['day'], g['away'], g['home'])] if SC.get(k) is not None]
    for e in (1., 1.25, 1.5): split[f'v3_{e}'] = record(picks(C3, c20, e)); split[f'v2u20_{e}'] = record(picks(C, c20, e))
    for q in (0, 2, 3, 4): split[f'v3m{q}'] = record([(s, g) for s, g, d in J3 if d >= q])
    m_ = [g for g in c20 if abs(g['open'] - g['close']) <= MAX_MOVE]
    if len(m_) > 30: split['r_move'] = {n: round(float(np.corrcoef([predict(c, g, g['open']) for g in m_], [g['open'] - g['close'] for g in m_])[0, 1]), 3) for n, c in (('v2', C), ('v3', C3))}
    split['cur4'] = record(N4)   # the current model alone, 4+ off the opener
    split['agree4'] = record([(s, g) for s, g, d in J if d >= 4 and abs(g['open']) < 20])   # the both4 rule: spreads under 20 only
    print('current model on the same picks:', len(J), json.dumps(split))
    if len(sys.argv) > 3:
        json.dump(dict(updated=datetime.now(timezone.utc).isoformat(), edge=EDGE, season_check=dict(games=len(cur), through=max((g['day'] for g in cur), default=None), **chk['1.0'], split=split), games=up), open(sys.argv[3], 'w'), indent=0)
        print('upcoming', len(up), 'eligible', sum(x['ok'] for x in up))
