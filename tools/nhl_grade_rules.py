"""Which NHL potential bets earn a grade (Aidan, Dec 2 2026: "only tell me to bet what you think is profitable").

Usage: python3 -I tools/nhl_grade_rules.py nhl-data   (needs nhl-data/backtest_rows.json and nhl-data/lines/hist_*.csv)
For moneylines (model win chance minus the book's no-vig chance) and totals (model over/under chance minus no-vig chance), at
DraftKings' opening and closing numbers, tries edge thresholds on the tuning seasons (2023-24, 2024-25). A bet type earns a grade
only if a threshold made 3%+ on 100+ tuning bets AND made 3%+ on the blind seasons (2025-26, this season) on 50+ bets
(Dec 14 2026: 'only profitable' - a blind +1% at a 2-point edge was too close to break-even to count).
Writes nhl-data/rules.json (empty list of bets when nothing passes) and the full table to nhl-data/grading.json.
"""
import sys, os, json, glob
sys.path.insert(0, os.path.dirname(__file__))
import pandas as pd
import nhl_model as M

D = sys.argv[1]
rows = json.load(open(f'{D}/backtest_rows.json'))
L = pd.concat([pd.read_csv(f) for f in glob.glob(f'{D}/lines/hist_*.csv')]).drop_duplicates('gid').set_index('gid')
TUNE = ('2023-24', '2024-25')
pay = lambda o: 100 / -o if o < 0 else o / 100
nv = lambda a, b: (M.implied(a) / (M.implied(a) + M.implied(b))) if a is not None and b is not None and M.implied(a) and M.implied(b) else None
bets = []   # season, kind, when, edge, won (1/0/0.5 push), payout
for lab, rr in rows.items():
    for gid, lh, la, ph, mg, tot in rr:
        if gid not in L.index: continue
        x = L.loc[gid]
        for when, sfx in (('open', '_open'), ('close', '')):
            mh, ma = x.get('ml_h' + sfx), x.get('ml_a' + sfx)
            mh = None if pd.isna(mh) else float(mh); ma = None if pd.isna(ma) else float(ma)
            q = nv(mh, ma)
            if q is not None:
                for side, p, o, won in (('home', ph, mh, mg > 0), ('away', 1 - ph, ma, mg < 0)):
                    e = p - (q if side == 'home' else 1 - q)
                    bets.append((lab, 'ml', when, e, 1.0 if won else 0.0, pay(o)))
            t = x.get('tot' + sfx); ov, un = x.get('over' + sfx), x.get('under' + sfx)
            if pd.isna(t): continue
            ov = -110.0 if pd.isna(ov) else float(ov); un = -110.0 if pd.isna(un) else float(un)
            pr = M.probs(lh, la, float(t)); qo = nv(ov, un)
            for side, p, o, won in (('over', pr['over'], ov, tot > t), ('under', pr['under'], un, tot < t)):
                e = p - (qo if side == 'over' else 1 - qo)
                bets.append((lab, 'tot_' + side, when, e, 0.5 if tot == t else (1.0 if won else 0.0), pay(o)))
B = pd.DataFrame(bets, columns=['season', 'kind', 'when', 'edge', 'won', 'pay'])
B['pl'] = B.apply(lambda r: 0 if r.won == 0.5 else (r.pay if r.won else -1.0), axis=1)
table, rules = [], []
for kind in ('ml', 'tot_over', 'tot_under'):
    for when in ('open', 'close'):
        for th in (0.02, 0.03, 0.04, 0.05, 0.06, 0.08, 0.10):
            b = B[(B.kind == kind) & (B.when == when) & (B.edge >= th)]
            t, bl = b[b.season.isin(TUNE)], b[~b.season.isin(TUNE)]
            roi = lambda z: round(100 * z.pl.sum() / len(z), 1) if len(z) else None
            table.append(dict(kind=kind, when=when, th=th, n_tune=len(t), roi_tune=roi(t), n_blind=len(bl), roi_blind=roi(bl),
                              win_tune=round(t.won.mean(), 3) if len(t) else None, win_blind=round(bl.won.mean(), 3) if len(bl) else None))
for kind in ('ml', 'tot_over', 'tot_under'):
    for when in ('open', 'close'):
        ok = [r for r in table if r['kind'] == kind and r['when'] == when and r['n_tune'] >= 100 and (r['roi_tune'] or -1) >= 3]
        ok = [r for r in ok if r['n_blind'] >= 50 and (r['roi_blind'] or -1) >= 3]
        if ok:
            rules.append(dict(kind=kind, when=when, th=ok[0]['th'], roi_tune=ok[0]['roi_tune'], roi_blind=ok[0]['roi_blind'], n=ok[0]['n_tune'] + ok[0]['n_blind']))
            break
json.dump(dict(rules=rules, games=int(L.shape[0])), open(f'{D}/rules.json', 'w'), indent=1)
json.dump(table, open(f'{D}/grading.json', 'w'), indent=0)
print('NHL grading rules:', rules or 'none passed')
for r in table:
    if r['th'] in (0.03, 0.05, 0.08): print(r)
