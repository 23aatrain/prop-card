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
VIDEO GAME STARTING POINT (Aidan, Dec 22 2026: "Since we have access to each sport video game, want to check that?"): the average play mixed in
  above is replaced by what the player's preseason video game rating predicts. NBA: 2K rating before opening night (nba-data/2k/history.csv),
  GAME_MIN minutes. NHL skaters: EA's NHL rating at launch (nhl-data/ea/nhlYY.csv, the 360 best that EA publishes; everyone else starts at the
  unlisted players' average), GAME_GP games. No file for the season = plain average, as before. Checked on 2026-27 to Dec 22 only (one season):
  NBA later per-40 GmSc from 15/30/50% of the season .62/.71/.74 -> .72/.76/.77, later margins .415 -> .453 early, no change late.
  NHL later GmSc from 20/35/50% .63/.72/.72 -> .76/.77/.75, later margins .26 -> .31. In-season rating changes aren't used: they follow the
  same box scores (2K now vs GmSc: r = .95). Goalies (25) are too few to test. No college basketball game exists (EA's is due in 2028).
LAST SEASON STARTING POINT, college (Aidan, Dec 22 2026: "Ok" to testing it): returning players and transfers start from what last season's value
  predicts; a player who missed last season uses the one before;
  newcomers start from the newcomers' average. LAST_MIN minutes. Blind on 2024-25, 2025-26 and 2026-27, better in every season:
  later per-40 GmSc after ~4 / 9 / 17 games: CBB .57/.61/.60 -> .66/.65/.62, WCBB .67/.71/.74 -> .76/.75/.76 (transfers CBB early .54 -> .65);
  later margins early CBB .47 -> .56, WCBB .66 -> .73. Freshmen don't change. NBA: last season worked about as well as 2K and adding it to 2K didn't help.
Grade = 50 + 10 x standard deviations from the average listed player (NHL: forwards, defensemen and goalies each against their own).

Blind test, 2023-24 to Dec 22 2026 (rate on earlier games, predict later ones; r = correlation):
  later game margins from who played: NBA .345 -> .400, CBB .452 -> .540, WCBB .649 -> .701, NHL .194 -> .23
  next season for players who changed teams (per-40, opponent-adjusted): NBA .62 -> .70, CBB .37 -> .59, WCBB .56 -> .74

usage: python3 tools/player_grades.py nba|cbb|wcbb PLAYER_BOX.parquet OUT.json [LAST_SEASON.parquet SEASON_BEFORE.parquet, college]
       python3 tools/player_grades.py nhl SKATER_BOX.parquet GOALIE_BOX.parquet SCHEDULE.parquet OUT.json   |  --test
       python3 tools/player_grades.py best GRADES.json PROFILES.json ...     after the grades: Best player tags on the team profiles"""
import json, os, sys
from datetime import datetime
from zoneinfo import ZoneInfo
import numpy as np, pandas as pd

SHRINK, DEF, PM, PM_K, RIDGE = 100, .5, .3, 500, .3
SHOTS, H_K, G_K = .04, 8, 2000
GAME_MIN, GAME_GP, LAST_MIN = 150, 16, 150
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


def basketball(p, sport, game=None):
    """p: pid, t, o, h (+.5 home / -.5 away), m, gs, pm. game: {pid: preseason video game rating, or last season's value in college}. Returns per-player value and its parts."""
    n = p.groupby('t').game_id.nunique(); keep = set(n[n >= max(2, .5 * n.quantile(.75))].index); p = p[p.t.isin(keep) & p.o.isin(keep)].copy()   # drops non-D1 teams
    mu, de, he = team_fit(p); adj = sport != 'nba'
    p['x'] = p.gs - (p.m / 200 * (p.o.map(de) + he * p.h) if adj else 0); p['d'] = -p.t.map(de) * p.m / 5
    a = p.groupby('pid').agg(x=('x', 'sum'), m=('m', 'sum'), d=('d', 'sum'), pm=('pm', 'sum'), n=('m', 'size'), t=('t', 'last'))
    a['rate'] = 40 * a.x / a.m; a['def'] = DEF * a.d / a.m
    base = a.rate + a['def']; a['ovr'] = pd.Series(game or {}, dtype=float).reindex(a.index); pr, k = mu / 5, SHRINK
    fit = a.ovr.notna() & (a.m >= min(200, a.m.quantile(.6)))
    if fit.sum() >= 100:
        pr, k = pd.Series(np.polyval(np.polyfit(a.ovr[fit], base[fit], 1, w=np.sqrt(a.m[fit])), a.ovr), index=a.index), GAME_MIN if sport == 'nba' else LAST_MIN
        new = pr.isna(); pr = pr.fillna((base[new] * a.m[new]).sum() / a.m[new].sum() if sport != 'nba' and new.sum() >= 30 else mu / 5)
    a['v'] = (base * a.m + k * pr) / (a.m + k); a['pmv'] = 0.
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


def ratings_2k(p):
    """({pid: 2K rating before opening night}, {pid: 2K rating now})"""
    try:
        import nba_2k as K
        h = K.load(); q = p.groupby('pid').agg(n=('athlete_display_name', 'last'), t=('team_abbreviation', 'last')); d0 = str(p.game_date.min())[:10]
        pre, now = (K.Ratings(h, d) for d in (d0, '9999')); f = lambda R: {i: float(o) for i, o in ((r.Index, R.get(r.n, r.t)) for r in q.itertuples()) if o is not None}
        return (f(pre) if (h.date < d0).any() else {}), f(now)
    except Exception as e: print('no 2K ratings:', repr(e)[:120]); return {}, {}


def listed(a):
    return (a.m / a.n >= 10) & (a.n >= np.maximum(3, np.ceil(.4 * a.groupby('t').n.transform('max'))))


def run_bb(sport, path, out, *last):
    p = load_bb(path, sport); pre, now = ratings_2k(p) if sport == 'nba' else ({}, {}); print('2K ratings:', len(pre)) if sport == 'nba' else None
    lg = {}
    if last and sport != 'nba':
        for f in reversed(last):                                  # oldest first, so a more recent season wins
            z = basketball(load_bb(f, sport), sport); x = scale(z.v, listed(z)); z = z[z.m >= 100]; pre.update(z.v.to_dict()); lg = x[z.index].to_dict()
        print('last season:', len(pre), 'players')
    a = basketball(p, sport, pre); a['g'] = scale(a.v, listed(a))
    write(out, {i: dict(g=round(r.g, 1), r40=round(r.rate, 1), d=round(r['def'], 1), **({'pm': round(r.pmv, 1), **({'vg': int(now[i])} if i in now else {})} if sport == 'nba' else {'lg': round(lg[i], 1)} if i in lg else {})) for i, r in a[a.m >= 30].iterrows()})


def run_nhl(sk, go, sch, out):
    s = pd.read_parquet(sch); ids = set(s[s.game_type.astype(str).isin(['R', '2'])].game_id.astype(int)); k = pd.read_parquet(sk); k = k[k.game_id.astype(int).isin(ids)].copy()
    n = lambda d, c: pd.to_numeric(d[c], errors='coerce').fillna(0)
    k['m'] = k.toi.astype(str).map(lambda t: int(t.split(':')[0]) + int(t.split(':')[1]) / 60 if ':' in t else 0.); k = k[k.m > 0]
    k['gs'] = .75 * n(k, 'goals') + .625 * n(k, 'assists') + .075 * n(k, 'shots_on_goal') + .05 * n(k, 'blocked_shots') + .15 * n(k, 'plus_minus') - .075 * n(k, 'pim')
    k['sog'] = n(k, 'shots_on_goal'); t = k.groupby(['game_id', 'team_abbrev'], as_index=False).sog.sum(); t = t.merge(t, on='game_id'); t = t[t.team_abbrev_x != t.team_abbrev_y]
    sa = t.groupby('team_abbrev_x').sog_y.mean(); k['v'] = k.gs + SHOTS * k.team_abbrev.map(t.sog_y.mean() - sa) * k.m / 60
    k = k.sort_values('game_date'); a = k.groupby('player_id').agg(v=('v', 'sum'), n=('v', 'size'), pos=('position', 'last'), t=('team_abbrev', 'last')); a['D'] = a.pos == 'D'
    a['pr'] = a.D.map(k.assign(D=k.position == 'D').groupby('D').v.mean()); K = H_K; E = {}
    f = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'nhl-data', 'ea', f"nhl{int(str(s.game_id.iloc[0])[:4]) + 1 - 2000}.csv")
    if os.path.exists(f):
        E = dict(pd.read_csv(f).groupby('player_id').ovr.last()); a['ovr'] = pd.Series(E, dtype=float).reindex(a.index); K = GAME_GP
        for d in (True, False):
            u = a.D == d; L = a[u & a.ovr.notna() & (a.n >= 3)]; un = a[u & a.ovr.isna()]
            if len(L) >= 30: b = np.polyfit(L.ovr, L.v / L.n, 1, w=np.sqrt(L.n)); a.loc[u, 'pr'] = np.where(a.ovr[u].notna(), np.polyval(b, a.ovr[u].fillna(0)), un.v.sum() / max(1, un.n.sum()))
    print('EA ratings:', len(E)); a['v'] = (a.v + K * a.pr) / (a.n + K); gm = k.groupby('team_abbrev').game_id.nunique(); R = {}
    for _, q in a.groupby('D'):
        g = scale(q.v, q.n >= np.maximum(3, np.ceil(.4 * q.t.map(gm)))); R.update({str(int(i)): dict(g=round(float(x), 1), **({'vg': int(E[i])} if i in E else {})) for i, x in g.items() if q.n[i] >= 3})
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
    z = pd.DataFrame([dict(game_id=g, pid=f'{g % 20}-{t}-{i}', t=t, o=o, h=h, m=10., gs=3., pm=0.) for g in range(60) for t, o, h in (('A', 'B', .5), ('B', 'A', -.5)) for i in range(5)])
    z.loc[z.pid.str.endswith('0'), 'gs'] = 5.; r2 = basketball(z, 'cbb', {i: 90 if i.endswith('0') else 70 for i in z.pid.unique()}); r1 = basketball(z, 'cbb')
    assert r2.v['3-A-0'] > r1.v['3-A-0'] and r2.v['3-A-1'] < r1.v['3-A-1']                                                # a good rating lifts a small sample
    s = scale(pd.Series([1., 2, 3]), np.array([True] * 3)); assert list(s) == [40, 50, 60]
    print('player_grades: all checks passed')


if __name__ == '__main__':
    if sys.argv[1] == '--test': test()
    elif sys.argv[1] == 'best': best(*sys.argv[2:])
    elif sys.argv[1] == 'nhl': run_nhl(*sys.argv[2:6])
    else: run_bb(*sys.argv[1:])
