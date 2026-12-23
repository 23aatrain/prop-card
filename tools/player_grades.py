"""Player grades (Aidan, Dec 22 2026: "Can you try and improve 'what it misses'"), used by players.js next to plain GmSc.

GmSc's gaps: no opponent adjustment, more minutes = higher number, team defense barely counts, basketball and hockey on different scales.
Basketball value, per 40 minutes:
  1. GmSc in each game, less what an average player would gain or lose against that opponent and at home/away (ridge fit of every team's
     GmSc for and allowed). College only: in the NBA schedules are so even that it changed nothing.
  2. divided by minutes, with SHRINK minutes of average play mixed in so a hot 100 minutes doesn't outrank a season
  3. + DEF x his team's defense (opponents' GmSc held below average, opponent-adjusted) / 5 players
  4. NBA only: + PM x his plus/minus per 40 against his own team's average (PM_K minutes of zero mixed in). ESPN has no college plus/minus.
NHL value, per game: GmSc with penalties (-0.15 per minor's worth of minutes) + SHOTS x shots his team keeps below average per 60 x his ice
  time, H_K average games mixed in. Opponent adjustment and per-minute rates were tried and dropped: neither predicted better.
Goalies: goals saved per shot against the league average, G_K league-average shots mixed in. Not adjusted for shot quality.
Grade = 50 + 10 x standard deviations from the average listed player (NHL: forwards, defensemen and goalies each against their own).

Blind test, 2023-24 to Dec 22 2026 (rate on earlier games, predict later ones; r = correlation):
  later game margins from who played: NBA .345 -> .400, CBB .452 -> .540, WCBB .649 -> .701, NHL .194 -> .23
  next season for players who changed teams (per-40, opponent-adjusted): NBA .62 -> .70, CBB .37 -> .59, WCBB .56 -> .74

usage: python3 tools/player_grades.py nba|cbb|wcbb PLAYER_BOX.parquet OUT.json
       python3 tools/player_grades.py nhl SKATER_BOX.parquet GOALIE_BOX.parquet SCHEDULE.parquet OUT.json   |  --test
       python3 tools/player_grades.py best GRADES.json PROFILES.json ...     after the grades: Best player tags on the team profiles"""
import json, sys
from datetime import datetime
from zoneinfo import ZoneInfo
import numpy as np, pandas as pd

SHRINK, DEF, PM, PM_K, RIDGE = 100, .5, .3, 500, .3
SHOTS, H_K, G_K = .04, 8, 2000
BENCH = 35          # Best player tag: grade above a bench-level player x minutes (the grade alone tagged 16-minute reserves)


def team_fit(p, lam=RIDGE):
    """(league average, {team: GmSc allowed per 200 minutes vs average, opponent-adjusted}, home edge)"""
    g = p.groupby(['game_id', 't', 'o', 'h'], as_index=False).agg(gs=('gs', 'sum'), m=('m', 'sum'))
    T = sorted(set(g.t) | set(g.o)); n = len(T); ti = {t: i for i, t in enumerate(T)}
    a, b, h = g.t.map(ti).to_numpy(), g.o.map(ti).to_numpy() + n, g.h.to_numpy(float); y = (g.gs / g.m * 200).to_numpy(); mu = y.mean(); y = y - mu
    M = np.zeros((2 * n + 1, 2 * n + 1)); r = np.zeros(2 * n + 1)
    for i in (a, b): np.add.at(M, (i, i), 1); np.add.at(M, (i, 2 * n), h); np.add.at(M, (2 * n, i), h); np.add.at(r, i, y)
    np.add.at(M, (a, b), 1); np.add.at(M, (b, a), 1); M[2 * n, 2 * n] = (h * h).sum() + .01; r[2 * n] = (h * y).sum()
    M[np.arange(2 * n), np.arange(2 * n)] += lam; x = np.linalg.solve(M, r)
    return mu, dict(zip(T, x[n:2 * n])), x[2 * n]


def basketball(p, sport):
    """p: pid, t, o, h (+.5 home / -.5 away), m, gs, pm. Returns per-player value and its parts."""
    n = p.groupby('t').game_id.nunique(); keep = set(n[n >= max(2, .5 * n.quantile(.75))].index); p = p[p.t.isin(keep) & p.o.isin(keep)].copy()   # drops non-D1 teams
    mu, de, he = team_fit(p); adj = sport != 'nba'
    p['x'] = p.gs - (p.m / 200 * (p.o.map(de) + he * p.h) if adj else 0); p['d'] = -p.t.map(de) * p.m / 5
    a = p.groupby('pid').agg(x=('x', 'sum'), m=('m', 'sum'), d=('d', 'sum'), pm=('pm', 'sum'), n=('m', 'size'), t=('t', 'last'))
    a['rate'] = 40 * a.x / a.m; a['def'] = DEF * a.d / a.m
    a['v'] = ((a.rate + a['def']) * a.m + SHRINK * mu / 5) / (a.m + SHRINK); a['pmv'] = 0.
    if sport == 'nba':
        T = p.groupby('t')[['pm', 'm']].sum(); a['pmv'] = PM * 40 * (a.pm - a.m * (T.pm / T.m).reindex(a.t).to_numpy()) / (a.m + PM_K); a['v'] += a.pmv
    return a


def scale(v, ok):
    """50 = average listed player, 10 = one standard deviation"""
    return 50 + 10 * (v - v[ok].mean()) / v[ok].std()


def load_bb(path, sport):
    p = pd.read_parquet(path); p = p[p.season_type.isin([2] if sport == 'nba' else [2, 3]) & p.athlete_id.notna()].copy()
    num = lambda c: pd.to_numeric(p[c], errors='coerce').fillna(0) if c in p else 0.
    p['m'] = num('minutes'); p['pm'] = num('plus_minus')
    p['gs'] = (num('points') + .4 * num('field_goals_made') - .7 * num('field_goals_attempted') - .4 * (num('free_throws_attempted') - num('free_throws_made')) + .7 * num('offensive_rebounds')
               + .3 * num('defensive_rebounds') + num('steals') + .7 * num('assists') + .7 * num('blocks') - .4 * num('fouls') - num('turnovers'))
    p['t'], p['o'], p['pid'] = p.team_id.astype(str), p.opponent_team_id.astype(str), p.athlete_id.astype('int64').astype(str)
    p['h'] = np.where(p.home_away == 'home', .5, -.5); p = p[p.m > 0].sort_values('game_date')
    mins = p.groupby(['game_id', 't']).m.transform('sum'); return p[mins > 150]          # skip box scores with missing players


def run_bb(sport, path, out):
    a = basketball(load_bb(path, sport), sport); gm = a.groupby('t').n.transform('max')
    ok = (a.m / a.n >= 10) & (a.n >= np.maximum(3, np.ceil(.4 * gm))); a['g'] = scale(a.v, ok)
    write(out, {i: dict(g=round(r.g, 1), r40=round(r.rate, 1), d=round(r['def'], 1), **({'pm': round(r.pmv, 1)} if sport == 'nba' else {})) for i, r in a[a.m >= 30].iterrows()})


def run_nhl(sk, go, sch, out):
    s = pd.read_parquet(sch); ids = set(s[s.game_type.astype(str).isin(['R', '2'])].game_id.astype(int)); k = pd.read_parquet(sk); k = k[k.game_id.astype(int).isin(ids)].copy()
    n = lambda d, c: pd.to_numeric(d[c], errors='coerce').fillna(0)
    k['m'] = k.toi.astype(str).map(lambda t: int(t.split(':')[0]) + int(t.split(':')[1]) / 60 if ':' in t else 0.); k = k[k.m > 0]
    k['gs'] = .75 * n(k, 'goals') + .625 * n(k, 'assists') + .075 * n(k, 'shots_on_goal') + .05 * n(k, 'blocked_shots') + .15 * n(k, 'plus_minus') - .075 * n(k, 'pim')
    k['sog'] = n(k, 'shots_on_goal'); t = k.groupby(['game_id', 'team_abbrev'], as_index=False).sog.sum(); t = t.merge(t, on='game_id'); t = t[t.team_abbrev_x != t.team_abbrev_y]
    sa = t.groupby('team_abbrev_x').sog_y.mean(); k['v'] = k.gs + SHOTS * k.team_abbrev.map(t.sog_y.mean() - sa) * k.m / 60
    k = k.sort_values('game_date'); a = k.groupby('player_id').agg(v=('v', 'sum'), n=('v', 'size'), pos=('position', 'last'), t=('team_abbrev', 'last')); a['D'] = a.pos == 'D'
    a['v'] = (a.v + H_K * a.D.map(k.assign(D=k.position == 'D').groupby('D').v.mean())) / (a.n + H_K); gm = k.groupby('team_abbrev').game_id.nunique(); R = {}
    for _, q in a.groupby('D'):
        g = scale(q.v, q.n >= np.maximum(3, np.ceil(.4 * q.t.map(gm)))); R.update({str(int(i)): dict(g=round(float(x), 1)) for i, x in g.items() if q.n[i] >= 3})
    g = pd.read_parquet(go); g = g[g.game_id.astype(int).isin(ids)]; g = g.assign(sa=n(g, 'shots_against'), ga=n(g, 'goals_against')); g = g[g.sa > 0]; L = g.ga.sum() / g.sa.sum()
    b = g.groupby('player_id').agg(sa=('sa', 'sum'), ga=('ga', 'sum'), n=('sa', 'size'), t=('team_abbrev', 'last')); b['v'] = L - (b.ga + G_K * L) / (b.sa + G_K)
    x = scale(b.v, b.n >= np.maximum(3, np.ceil(.25 * b.t.map(gm)))); R.update({str(int(i)): dict(g=round(float(y), 1)) for i, y in x.items() if b.n[i] >= 3})
    write(out, R)


def write(out, R):
    if len(R) < 100 or any(v['g'] != v['g'] for v in R.values()): sys.exit(f'player grades look wrong ({len(R)} players): not written')
    json.dump(dict(updated=datetime.now(ZoneInfo('America/New_York')).strftime('%a %b %-d, %-I:%M %p ET'), p=R), open(out, 'w'), separators=(',', ':'))
    print(f'{len(R)} player grades -> {out}')


def best(grades, *files):
    """Put each player's grade ('gr') in the team profiles and pick 'best' (the Best player tag) among players with half the team's games
    and 10+ minutes: basketball = (grade - BENCH) x minutes a game, NHL = highest grade, which already counts ice time (Aidan, Dec 22 2026). A team with no graded regular keeps the builder's GmSc pick."""
    P = json.load(open(grades))['p']
    for f in files:
        raw = open(f, encoding='utf-8').read(); D = json.loads(raw); ch = 0
        for x in (D.get('prof') or D['teams']).values():
            r = x['rot'] if 'rot' in x else x; L = r['players'] if 'players' in r else r['start'] + r['bench']; gm = r.get('games') or r.get('gp') or max((q['gp'] for q in L), default=0)
            for q in L + r.get('goalies', []):
                g = P.get(q['id']); q.pop('gr', None)
                if g: q['gr'] = g['g']
            ok = [q for q in L if 'gr' in q and q['gp'] >= max(3, gm / 2) and q.get('mpg', q.get('toi', 0)) >= (10 if 'mpg' in q else 0)]
            if ok: b = max(ok, key=lambda q: (q['gr'] - BENCH) * q['mpg'] if 'mpg' in q else q['gr'])['id']; ch += b != r.get('best'); r['best'] = b
        json.dump(D, open(f, 'w', encoding='utf-8'), separators=(',', ':'), ensure_ascii='\\u' in raw); print(f'{f}: best player changed on {ch} teams')


def test():
    rng = np.random.default_rng(1); rows = []; dq = {t: (t - 4.5) * 4 for t in range(10)}       # team t allows dq more GmSc than average
    for g in range(400):
        a, b = rng.choice(10, 2, replace=False)
        for t, o, h in ((a, b, .5), (b, a, -.5)):
            for i in range(5): m = 40 if i else 20; rows.append(dict(game_id=g, pid=f'{t}-{i}', t=str(t), o=str(o), h=h, m=m, gs=(12 + i + dq[o] / 5 + 2 * h) * m / 40 + rng.normal(0, 1), pm=0.))
    p = pd.DataFrame(rows); mu, de, he = team_fit(p); assert all(abs(de[str(t)] - q) < 1.5 for t, q in dq.items()), de
    r = basketball(p, 'cbb'); assert abs(r.rate['3-4'] - r.rate['8-4']) < 1 and abs(r.rate['3-4'] - 16) < 1               # same players, different schedules
    assert r['def']['0-1'] > r['def']['9-1'] + 2                                                                          # better defense, more credit
    s = scale(pd.Series([1., 2, 3]), np.array([True] * 3)); assert list(s) == [40, 50, 60]
    print('player_grades: all checks passed')


if __name__ == '__main__':
    if sys.argv[1] == '--test': test()
    elif sys.argv[1] == 'best': best(*sys.argv[2:])
    elif sys.argv[1] == 'nhl': run_nhl(*sys.argv[2:6])
    else: run_bb(*sys.argv[1:4])
