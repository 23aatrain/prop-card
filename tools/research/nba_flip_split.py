"""One-off: does the NBA second-half flip boost differ by side? (Aidan, Dec 19 2026: "is there any difference what side they play on?")

Splits the expected-flip effect by home vs visitor scoring and by arena (home team), and the tracked bet (second-half Over at the
pregame line, flip expected, neither team on a back-to-back) by home team and by visitor. Flip = the tracker's own walk-forward
habit estimate (p < .5), with 2023-24 used only to warm the habits up. Paper research only, nothing is a bet.
  python3 tools/research/nba_flip_split.py HIST.csv OUT_DIR
"""
import sys, os, csv, json, statistics as st
from datetime import date, timedelta
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
import nba_halves as N

SPANS = [(date(2023, 10, 24), date(2024, 4, 14)), (date(2024, 10, 22), date(2025, 4, 13)),
         (date(2025, 10, 21), date(2026, 4, 12)), (date(2026, 10, 20), date(2026, 12, 18))]


def games_for(d):
    j = N.get(N.ESPN.format(d.strftime('%Y%m%d')))
    out = []
    for e in j.get('events') or []:
        c = (e.get('competitions') or [{}])[0]; T = {x.get('homeAway'): x for x in c.get('competitors') or []}
        if (e.get('season') or {}).get('type') != 2 or set(T) != {'home', 'away'} or c.get('neutralSite'): continue
        if not ((c.get('status') or {}).get('type') or {}).get('completed'): continue
        h, a = (N.ALIAS.get(x, x) for x in ((T[s].get('team') or {}).get('abbreviation') for s in ('home', 'away')))
        q = {s: [float(x.get('value') or 0) for x in T[s].get('linescores') or []] for s in ('home', 'away')}
        if h not in N.TEAMS or a not in N.TEAMS or min(len(v) for v in q.values()) < 4: continue
        out.append(dict(id=str(e['id']), d=d.isoformat(), t=e['date'], h=h, a=a, arena=(c.get('venue') or {}).get('fullName'),
                        h1h=sum(q['home'][:2]), h2h=sum(q['home'][2:4]), h1a=sum(q['away'][:2]), h2a=sum(q['away'][2:4]),
                        h2ot=sum(q['home'][2:]) + sum(q['away'][2:])))
    return out


def main(hist, outdir):
    lines = {}
    for r in csv.DictReader(open(hist)):
        if r.get('h2'): lines[(r['date'], r['a'], r['h'])] = (float(r['h2']), int(float(r['h2_o'])) if r.get('h2_o') else -110)
    G, bad = [], 0
    for a, b in SPANS:
        d = a
        while d <= b:
            try: G += games_for(d)
            except Exception as e:
                bad += 1; print(d, type(e).__name__, e)
                if bad > 20: sys.exit('too many failed days')
            d += timedelta(days=1)
    G.sort(key=lambda g: (g['t'], g['id']))
    played = {(x, g['d']) for g in G for x in (g['h'], g['a'])}
    # walk-forward habit, carried across seasons (start of 2023-24 from the tracker's prior; 2023-24 is warm-up only)
    p = {t: (1 - N.STAY if t in N.FLIP else N.STAY) for t in N.TEAMS}
    import math
    f = lambda gap, m: math.exp(-(gap - m) ** 2 / 2 / N.SD ** 2)
    rows = []
    for g in G:
        pr = round(min(.96, max(.04, p[g['a']] * .92 + .04)), 3)
        prev = (date.fromisoformat(g['d']) - timedelta(days=1)).isoformat()
        b2b = (g['h'], prev) in played or (g['a'], prev) in played
        L = lines.get((g['d'], g['a'], g['h']))
        rows.append(g | dict(p=pr, flip=pr < .5, b2b=b2b, line=L[0] if L else None, od=L[1] if L else None))
        gap = (g['h1h'] + g['h1a']) - (g['h2h'] + g['h2a'])
        x, y = f(gap, N.GAP[0]), f(gap, N.GAP[1]); q = p[g['a']]
        n, l = q * (N.SURE * x + (1 - N.SURE) * y), (1 - q) * (N.SURE * y + (1 - N.SURE) * x)
        q = n / (n + l); p[g['a']] = q * N.KEEP + (1 - q) * (1 - N.KEEP)
    R = [r for r in rows if r['d'] >= '2024-10-01']

    m = lambda xs: round(st.mean(xs), 2) if xs else None
    def split(rs):
        F, Nn = [r for r in rs if r['flip']], [r for r in rs if not r['flip']]
        o = dict(n_flip=len(F), n_normal=len(Nn))
        for side in ('h', 'a'):
            for k, X in (('flip', F), ('normal', Nn)):
                o[f'{side}_{k}_1h'] = m([r['h1' + side] for r in X]); o[f'{side}_{k}_2h'] = m([r['h2' + side] for r in X])
            # boost = how much more the team's 2H-minus-1H swing is in flipped games than normal ones
            if F and Nn: o[f'{side}_boost'] = round((o[f'{side}_flip_2h'] - o[f'{side}_flip_1h']) - (o[f'{side}_normal_2h'] - o[f'{side}_normal_1h']), 2)
        return o

    def rec(rs):
        w = l = pu = 0; u = 0.0
        for r in rs:
            if r['h2ot'] == r['line']: pu += 1; continue
            if r['h2ot'] > r['line']: w += 1; u += r['od'] / 100 if r['od'] > 0 else 100 / -r['od']
            else: l += 1; u -= 1
        return dict(w=w, l=l, p=pu, units=round(u, 2), roi=round(100 * u / max(1, w + l + pu), 1))

    bets = [r for r in R if r['flip'] and not r['b2b'] and r['line'] is not None and r['od'] is not None]
    out = dict(note='Expected flips from the walk-forward habit estimate; 2024-25 to Dec 18 2026; regulation quarters for the side split, '
                    'overtime counts for the Over record (as in the tracker).',
               overall=split(R), bet_total=rec(bets),
               by_home_team={t: split([r for r in R if r['h'] == t]) | dict(bet=rec([b for b in bets if b['h'] == t])) for t in sorted(N.TEAMS)},
               by_visitor={t: dict(bet=rec([b for b in bets if b['a'] == t])) for t in sorted(N.TEAMS)},
               arenas={t: sorted({r['arena'] for r in R if r['h'] == t and r['arena']}) for t in sorted(N.TEAMS)},
               by_season={s: split([r for r in R if s[:4] + '-10' <= r['d'] < str(int(s[:4]) + 1) + '-07']) for s in ('2024-25', '2025-26', '2026-27')})
    os.makedirs(outdir, exist_ok=True)
    json.dump(out, open(os.path.join(outdir, 'flip_split.json'), 'w'), indent=1)
    with open(os.path.join(outdir, 'games.csv'), 'w', newline='') as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0])); w.writeheader(); w.writerows(rows)
    print(json.dumps(out['overall'], indent=1), out['bet_total'], len(R), 'games')


if __name__ == '__main__':
    main(*sys.argv[1:3])
