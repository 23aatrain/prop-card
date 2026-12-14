"""NHL Team Grades model (Aidan, Dec 14 2026: "look into what we did for NBA and do the same for NHL").

Same idea as the NBA model, in goals instead of points:
- Each team's offense and defense in goals per game above/below league average, adjusted for opponent and home ice, solved from
  every game so far (free NHL box scores via the open fastRhockey dataset), recent games weighted more, pulled toward a preseason
  prior (last season's final rating, regressed toward average).
- Results are a blend of real goals and shot-based goals (shots on goal x league shooting %), because shots carry over from game
  to game better than goals do. Shootout goals don't count.
- Goalies are taken out of the team ratings: each goalie gets his own rating (saves above an average goalie per shot, shrunk
  toward average), so an upcoming game's line uses that night's starter. That's hockey's biggest lineup swing.
Grade = 50 + 10 x goals better than an average NHL team per game on neutral ice, with an average goalie.

Tuned on 2023-24 and 2024-25 (walk-forward, ratings frozen the morning of each game), checked blind on 2025-26 and this season:
see tools/nhl_backtest.py and nhl-data/backtest.json.
"""
import math
import numpy as np, pandas as pd

ET = 'America/New_York'
P = dict(HALF=70.0, LAM=12.0, REG=0.8, HPRI=0.18, LAMH=300.0, ALPHA=0.5, GK=1500.0, GHALF=200.0)
SH = 28.5          # league shots on goal per team-game (goalie value -> goals)
OT_SHARE = 0.24    # share of games tied after 60 minutes (2025-26: 25%, this season 21%)
ALIAS = {'ARI': 'UTA'}   # Arizona moved to Utah (2024-25); last season's Arizona rating seeds Utah


def _sched(path):
    s = pd.read_parquet(path)
    s['home_team_abbr'] = s.home_team_abbr.replace(ALIAS); s['away_team_abbr'] = s.away_team_abbr.replace(ALIAS)
    s['dt'] = pd.to_datetime(s.game_time, utc=True).dt.tz_convert(ET)
    return s


def load_games(sched_path, line_path, team_box_path, goalie_box_path, scoring_path=None):
    """One row per finished game: gid, season, stype (R/P), dt, home, away, hg/ag (goals, shootout winner's goal removed),
    hs/as_ (shots), so (shootout), ot (went past regulation), hgk/agk (starting goalie ids)."""
    s = _sched(sched_path)
    s = s[s.game_type.isin(['R', 'P']) & s.game_state.isin(['OFF', 'FINAL'])]
    ln = pd.read_parquet(line_path)[['game_id', 'home_shots', 'away_shots', 'has_shootout']]
    g = s.merge(ln, on='game_id', how='left')
    gb = pd.read_parquet(goalie_box_path)
    gb['sec'] = gb.toi.fillna('0:00').map(lambda t: int(str(t).split(':')[0]) * 60 + int(str(t).split(':')[1]) if ':' in str(t) else 0)
    st = gb.sort_values('sec').groupby(['game_id', 'home_away']).tail(1).set_index(['game_id', 'home_away']).player_id
    hs, as_ = g.home_shots, g.away_shots
    if hs.isna().any():   # shots from team box if the line score is missing
        tb = pd.read_parquet(team_box_path)[['game_id', 'home_away', 'shots_on_goal']].set_index(['game_id', 'home_away']).shots_on_goal
        hs = hs.fillna(pd.Series([tb.get((i, 'home')) for i in g.game_id], index=g.index))
        as_ = as_.fillna(pd.Series([tb.get((i, 'away')) for i in g.game_id], index=g.index))
    so = g.has_shootout.fillna(False).astype(bool)
    if scoring_path:   # the line score's shootout flag is always false: the scoring table lists the shootout winner as period SO
        sc = pd.read_parquet(scoring_path, columns=['game_id', 'period_type'])
        so = so | g.game_id.isin(sc[sc.period_type == 'SO'].game_id)
    h0, a0 = g.home_score.astype(float), g.away_score.astype(float)
    hg = h0 - (so & (h0 > a0)).astype(float); ag = a0 - (so & (a0 > h0)).astype(float)
    ot = so.copy()
    if scoring_path:
        ot = ot | g.game_id.isin(sc[sc.period_type.isin(['OT', 'SO'])].game_id)
    out = pd.DataFrame({'gid': g.game_id.astype(int), 'season': g.season, 'stype': g.game_type, 'dt': g.dt,
                        'home': g.home_team_abbr, 'away': g.away_team_abbr, 'hg': hg, 'ag': ag, 'hs': hs.astype(float), 'as_': as_.astype(float),
                        'so': so, 'ot': ot,
                        'hgk': [st.get((i, 'home')) for i in g.game_id], 'agk': [st.get((i, 'away')) for i in g.game_id],
                        'hsc': g.home_score.astype(float), 'asc': g.away_score.astype(float)})
    out['date'] = out.dt.dt.date
    out = out[out.hs.notna() & (out.hs > 0)]
    return out.sort_values('dt').reset_index(drop=True)


def goalie_rows(goalie_box_path):
    """Per goalie-game: shots faced and goals allowed while he was in net (empty-net goals aren't his)."""
    gb = pd.read_parquet(goalie_box_path)
    gb['dt'] = pd.to_datetime(gb.game_date)
    return pd.DataFrame({'gid': gb.game_id.astype(int), 'pid': gb.player_id, 'name': gb.player_name, 'team': gb.team_abbrev.replace(ALIAS),
                         'sa': pd.to_numeric(gb.shots_against, errors='coerce').fillna(0), 'ga': pd.to_numeric(gb.goals_against, errors='coerce').fillna(0),
                         'start': gb.starter.fillna(False).astype(bool), 'date': gb.dt})


def goalie_ratings(gr, asof, prior=None, p=P):
    """Saves above an average goalie per shot faced, weighted toward recent games, shrunk toward 0 (GK shots of 'average').
    prior: dict pid -> last season's value (carried at half strength). Returns dict pid -> value per shot."""
    a_ = pd.Timestamp(asof)
    a_ = (a_.tz_convert(ET).tz_localize(None) if a_.tzinfo else a_).normalize()
    d = gr[gr.date < a_]
    if not len(d): return dict(prior or {}), 0.9
    lsv = 1 - d.ga.sum() / max(1, d.sa.sum())
    age = (d.date.max() - d.date).dt.days.values
    w = 0.5 ** (age / p['GHALF'])
    d = d.assign(w=w, sax=(d.sa * (1 - lsv) - d.ga) * w, saw=d.sa * w)
    a = d.groupby('pid')[['sax', 'saw']].sum()
    out = {}
    for pid, r in a.iterrows():
        pr = (prior or {}).get(pid, 0.0)
        out[pid] = (r.sax + pr * p['GK'] * 0.5) / (r.saw + p['GK'])
    for pid, v in (prior or {}).items():
        if pid not in out: out[pid] = v * 0.5
    return out, lsv


def solve(g, teams, asof, prior=None, p=P, gk=None):
    """Ratings from games before `asof`. O = goals per game above average scored, D = goals per game below average allowed
    (higher = better), with goalies taken out (gk = dict goalie id -> saves above average per shot).
    Returns dict: O, D (arrays in `teams` order), lg (league goals per team-game, average goalie), h (home edge in goals), n."""
    asof = pd.Timestamp(asof)
    if asof.tzinfo is None: asof = asof.tz_localize(ET)
    T = len(teams); ti = {t: i for i, t in enumerate(teams)}
    d = g[(g.dt < asof) & g.home.isin(ti) & g.away.isin(ti)]
    pr = np.zeros((T, 2))
    if prior:
        for t, v in prior.items():
            if t in ti: pr[ti[t]] = v[:2]
    if len(d) == 0:
        return dict(O=pr[:, 0].copy(), D=pr[:, 1].copy(), lg=3.0, h=p['HPRI'], n=0)
    gk = gk or {}
    age = (asof - d.dt).dt.total_seconds().values / 86400
    w = 0.5 ** (age / p['HALF'])
    lsh = (d.hg.sum() + d.ag.sum()) / max(1, d.hs.sum() + d.as_.sum())
    # goals an average goalie would have allowed: add back what the goalie saved above average
    gh = d.hg.values + np.array([gk.get(x, 0.0) for x in d.agk]) * d.hs.values
    ga = d.ag.values + np.array([gk.get(x, 0.0) for x in d.hgk]) * d.as_.values
    yh = (1 - p['ALPHA']) * gh + p['ALPHA'] * lsh * d.hs.values
    ya = (1 - p['ALPHA']) * ga + p['ALPHA'] * lsh * d.as_.values
    if 'mh' in d.columns:   # injured skaters (tools/nhl_inj.py): fit ratings on full-strength results
        dm = (d.mh.fillna(0).values - d.ma.fillna(0).values) / 2
        yh = yh + dm; ya = ya - dm
    lg = np.average(np.r_[yh, ya], weights=np.r_[w, w])
    n = len(d); rows = 2 * n
    hi = d.home.map(ti).values; ai = d.away.map(ti).values
    A = np.zeros((rows + 2 * T + 1, 2 * T + 1)); y = np.zeros(rows + 2 * T + 1); W = np.zeros(rows + 2 * T + 1)
    r = np.arange(n)
    A[r, hi] = 1; A[r, T + ai] = -1; A[r, 2 * T] = 0.5; y[:n] = yh - lg; W[:n] = w
    A[n + r, ai] = 1; A[n + r, T + hi] = -1; A[n + r, 2 * T] = -0.5; y[n:rows] = ya - lg; W[n:rows] = w
    k = np.arange(T)
    A[rows + k, k] = 1; y[rows + k] = pr[:, 0]; W[rows + k] = p['LAM']
    A[rows + T + k, T + k] = 1; y[rows + T + k] = pr[:, 1]; W[rows + T + k] = p['LAM']
    A[-1, 2 * T] = 1; y[-1] = p['HPRI']; W[-1] = p['LAMH']
    sw = np.sqrt(W)
    x = np.linalg.lstsq(A * sw[:, None], y * sw, rcond=None)[0]
    O, D, h = x[:T], x[T:2 * T], x[2 * T]
    O -= O.mean(); D -= D.mean()
    return dict(O=O, D=D, lg=float(lg), h=float(h), n=n)


def season_prior(prev, teams_prev, teams, p=P):
    out = {}
    for i, t in enumerate(teams_prev):
        t = ALIAS.get(t, t)
        if t in teams: out[t] = (p['REG'] * prev['O'][i], p['REG'] * prev['D'][i])
    return out


def expect(rat, ti, h, a, neutral=False, gh=0.0, ga=0.0, mh=0.0, ma=0.0):
    """Expected goals (home, away). gh/ga = starting goalie value (saves above average per shot) for home/away;
    mh/ma = goals per game the team is without (injured skaters)."""
    i, j = ti[h], ti[a]
    hh = 0 if neutral else rat['h']
    lh = rat['lg'] + rat['O'][i] - rat['D'][j] + hh / 2 - ga * SH - mh / 2 + ma / 2
    la = rat['lg'] + rat['O'][j] - rat['D'][i] - hh / 2 - gh * SH - ma / 2 + mh / 2
    return max(0.8, lh), max(0.8, la)


def _pois(l, n=16):
    p = np.exp(-l) * np.cumprod(np.r_[1.0, l / np.arange(1, n)])
    return p


def probs(lh, la, line_total=None, puck=1.5):
    """Win chances from independent Poisson goals in regulation (tie -> overtime/shootout, split by strength),
    plus over chance at `line_total` and the favorite's -1.5 puck line chance."""
    ph, pa = _pois(lh), _pois(la)
    M = np.outer(ph, pa)                     # M[i, j] = home i, away j
    I, J = np.indices(M.shape)
    tie = M[I == J].sum()
    # regulation ties are under-counted by independent Poisson (2023-26: 22-24% real vs ~20% here): scale up
    k = OT_SHARE / max(tie, 1e-9) if tie < OT_SHARE else 1.0
    hw, aw = M[I > J].sum(), M[I < J].sum()
    s = (1 - tie * k) / max(1e-9, hw + aw)
    hw, aw, tie = hw * s, aw * s, tie * k
    otp = lh / (lh + la)
    otp = 0.5 + (otp - 0.5) * 0.6            # overtime/shootout closer to a coin flip
    out = dict(ph=hw + tie * otp, tie=tie, reg_h=hw, reg_a=aw)
    if line_total is not None:
        # over: final score (an OT/SO game gets one more goal); a whole-number total pushes
        tot = I + J
        t_end = np.where(I == J, tot + 1, tot)
        Mn = M.copy(); Mn[I == J] *= k; Mn[I != J] *= s
        out['over'] = float(Mn[t_end > line_total].sum()); out['under'] = float(Mn[t_end < line_total].sum())
    # puck line: home -1.5 = home wins in regulation by 2+ (empty-net goals push leaders over: +6% share of 1-goal leads)
    Mn = M.copy(); Mn[I == J] *= k; Mn[I != J] *= s
    one_h, one_a = Mn[I - J == 1].sum(), Mn[J - I == 1].sum()
    out['h_m15'] = float(Mn[I - J >= 2].sum() + 0.18 * one_h); out['a_m15'] = float(Mn[J - I >= 2].sum() + 0.18 * one_a)
    return out


def grades(rat):
    return 50 + 10 * (rat['O'] + rat['D'])


def b2b_flags(sched):
    out, last = {}, {}
    for x in sched.sort_values('dt').itertuples():
        d = x.dt.tz_convert(ET).date()
        for t in (x.home, x.away):
            if t in last and (d - last[t]).days == 1: out[(x.gid, t)] = 1
            last[t] = d
    return out


def to_american(p):
    p = min(max(p, 1e-4), 1 - 1e-4)
    return -100 * p / (1 - p) if p >= 0.5 else 100 * (1 - p) / p


def implied(o):
    if o is None or (isinstance(o, float) and math.isnan(o)): return None
    return -o / (-o + 100) if o < 0 else 100 / (o + 100)
