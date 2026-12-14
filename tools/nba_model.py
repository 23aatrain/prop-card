"""NBA Team Grades model (Aidan, Dec 14 2026: "do what we did for CBB in GitHub for NBA with the team grades and info and playoff sim").

Tempo-free ratings, same idea as the CBB model: each team's offense and defense in points per 100 possessions, adjusted for
opponent and home court, plus a pace rating. Solved from every game so far (free ESPN box scores via the open hoopR dataset),
recent games weighted more, pulled toward a preseason prior (last season's final rating, regressed toward average).
Grade = 50 + points better than an average NBA team on a neutral floor, at league-average pace.

Tuned on 2023-24 and 2024-25 (walk-forward, ratings frozen the morning of each game) and checked blind on 2025-26:
see tools/nba_backtest.py and nba-data/backtest.json.
"""
import numpy as np, pandas as pd

# Tuned settings (tools/nba_backtest.py). HALF = recency half-life in days, LAM = prior strength in game-equivalents,
# REG = share of last season's rating carried into the new season, LAMP / REGP the same for pace.
SIG = 14.0   # spread of results around the model margin (backtest sd 14.1-14.6): win chance = Phi(margin / SIG)
P = dict(HALF=60.0, LAM=8.0, REG=0.8, LAMP=8.0, REGP=0.7, HPRI=1.6, LAMH=200.0)   # HPRI lowered Dec 14 2026: home teams won by 1.2-1.7 a game the last 3 seasons


def load_games(team_box_path):
    """One row per game: date (ET), home, away, points, possessions, neutral flag, counts-in-standings flag."""
    t = pd.read_parquet(team_box_path)
    t = t[t.season_type.isin([2, 3])].copy()
    num = lambda c: pd.to_numeric(t[c], errors='coerce').fillna(0)
    t['pos_'] = num('field_goals_attempted') - num('offensive_rebounds') + num('total_turnovers') + 0.44 * num('free_throws_attempted')
    h = t[t.team_home_away == 'home']
    a = t[t.team_home_away == 'away'][['game_id', 'team_abbreviation', 'team_score', 'pos_']]
    g = h.merge(a, on='game_id', suffixes=('', '_a'))
    out = pd.DataFrame({
        'gid': g.game_id.astype(int), 'season': g.season, 'stype': g.season_type,
        'dt': pd.to_datetime(g.game_date_time, utc=True).dt.tz_convert('America/New_York'),
        'home': g.team_abbreviation, 'away': g.team_abbreviation_a,
        'hp': g.team_score.astype(float), 'ap': g.team_score_a.astype(float),
        'poss': (g.pos_ + g.pos__a) / 2})
    out['date'] = out.dt.dt.date
    out = out[(out.hp > 0) & (out.ap > 0) & (out.poss > 60)]
    return out.sort_values('dt').reset_index(drop=True)


def solve(g, teams, asof, prior=None, p=P):
    """Ratings from games before `asof`. O = points per 100 above average scored, D = points per 100 below average allowed
    (higher = better defense), so net = O + D. asof is a datetime or date. prior = dict team -> (O, D, Pace) offsets, or None.
    Returns dict: O, D, Pace (team offsets, per 100 / possessions), lg (league points per 100), lgp (league pace), h (home edge per 100)."""
    if not isinstance(asof, pd.Timestamp): asof = pd.Timestamp(asof).tz_localize('America/New_York') if not hasattr(asof, 'tzinfo') or asof.tzinfo is None else pd.Timestamp(asof)
    T = len(teams); ti = {t: i for i, t in enumerate(teams)}
    d = g[(g.dt < asof) & g.home.isin(ti) & g.away.isin(ti)]
    pr = np.zeros((T, 3))
    if prior:
        for t, v in prior.items():
            if t in ti: pr[ti[t]] = v
    if len(d) == 0:
        return dict(O=pr[:, 0].copy(), D=pr[:, 1].copy(), Pace=pr[:, 2].copy(), lg=114.0, lgp=99.0, h=p['HPRI'], n=0)
    age = (asof - d.dt).dt.total_seconds().values / 86400
    w = 0.5 ** (age / p['HALF'])
    hi = d.home.map(ti).values; ai = d.away.map(ti).values
    hppp = 100 * d.hp.values / d.poss.values; appp = 100 * d.ap.values / d.poss.values
    if 'ah' in d.columns:   # missing-player points (tools/nba_absences.py): fit ratings on full-strength results
        dh = (d.ah.fillna(0).values - d.aa.fillna(0).values) / 2 * 100 / d.poss.values
        hppp = hppp + dh; appp = appp - dh
    lg = np.average(np.r_[hppp, appp], weights=np.r_[w, w])
    lgp = np.average(d.poss.values, weights=w)
    n = len(d)
    # unknowns: O[0..T), D[T..2T), h ; rows: home offense, away offense, then prior rows
    rows = 2 * n
    A = np.zeros((rows + 2 * T + 1, 2 * T + 1)); y = np.zeros(rows + 2 * T + 1); W = np.zeros(rows + 2 * T + 1)
    r = np.arange(n)
    A[r, hi] = 1; A[r, T + ai] = -1; A[r, 2 * T] = 0.5; y[:n] = hppp - lg; W[:n] = w
    A[n + r, ai] = 1; A[n + r, T + hi] = -1; A[n + r, 2 * T] = -0.5; y[n:rows] = appp - lg; W[n:rows] = w
    k = np.arange(T)
    A[rows + k, k] = 1; y[rows + k] = pr[:, 0]; W[rows + k] = p['LAM']
    A[rows + T + k, T + k] = 1; y[rows + T + k] = pr[:, 1]; W[rows + T + k] = p['LAM']
    A[-1, 2 * T] = 1; y[-1] = p['HPRI']; W[-1] = p['LAMH']
    sw = np.sqrt(W)
    x = np.linalg.lstsq(A * sw[:, None], y * sw, rcond=None)[0]
    O, D, h = x[:T], x[T:2 * T], x[2 * T]
    O -= O.mean(); D -= D.mean()
    # pace: poss = lgp + Pace_h + Pace_a
    B = np.zeros((n + T, T)); z = np.zeros(n + T); V = np.zeros(n + T)
    B[r, hi] = 1; B[r, ai] += 1; z[:n] = d.poss.values - lgp; V[:n] = w
    B[n + k, k] = 1; z[n:] = pr[:, 2]; V[n:] = p['LAMP']
    sv = np.sqrt(V)
    Pc = np.linalg.lstsq(B * sv[:, None], z * sv, rcond=None)[0]; Pc -= Pc.mean()
    return dict(O=O, D=D, Pace=Pc, lg=lg, lgp=lgp, h=h, n=n)


def season_prior(prev_rat, teams_prev, teams, p=P):
    """Preseason prior: last season's final rating, regressed toward average."""
    out = {}
    for i, t in enumerate(teams_prev):
        if t in teams:
            out[t] = (p['REG'] * prev_rat['O'][i], p['REG'] * prev_rat['D'][i], p['REGP'] * prev_rat['Pace'][i])
    return out


def predict(rat, ti, h, a, neutral=False):
    """Projected (margin for home, total points, possessions)."""
    i, j = ti[h], ti[a]
    poss = rat['lgp'] + rat['Pace'][i] + rat['Pace'][j]
    hh = 0 if neutral else rat['h']
    ph = (rat['lg'] + rat['O'][i] - rat['D'][j] + hh / 2) * poss / 100
    pa = (rat['lg'] + rat['O'][j] - rat['D'][i] - hh / 2) * poss / 100
    return ph - pa, ph + pa, poss


def grades(rat):
    """Grade = 50 + net points per game vs an average team, neutral floor, league-average pace."""
    return 50 + (rat['O'] + rat['D']) * rat['lgp'] / 100


B2B = 2.5   # points a team loses on the second night of a back-to-back (backtest 2023-24 to this season: home on a b2b vs rested
            # visitor ran 3.3 pts under the model, visitor on a b2b 1.9 over; 2.5 cut the average miss in all four seasons)


def b2b_flags(sched):
    """sched: frame with gid, dt (any tz), home, away. Returns {(gid, team): 1} for teams playing on consecutive days."""
    out, last = {}, {}
    for x in sched.sort_values('dt').itertuples():
        d = x.dt.tz_convert('America/New_York').date() if x.dt.tzinfo else x.dt.date()
        for t in (x.home, x.away):
            if t in last and (d - last[t]).days == 1: out[(x.gid, t)] = 1
            last[t] = d
    return out
