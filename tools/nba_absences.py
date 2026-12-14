"""Missing-player values for the NBA model (Aidan, Dec 14 2026: "look into injuries").

For every team-game, how much regular-rotation value the team was without, using only games before it:
- Each player's value per minute = his Hollinger game score per minute so far this season (shrunk toward league average over
  SHRINK minutes), minus replacement level REPL. Value in a game = that x his usual minutes (average of his last 10 games played).
- A "regular" = played for the team in at least one of its last 10 games, averages 12+ minutes, and hasn't since played for
  another team (trades).
- miss_act = value of regulars who didn't play in this game (what a perfect injury report would show; used to fit the ratings on
  full-strength results).
- miss_prev = value of regulars who also missed the team's previous game (what you'd know without an injury report).
"""
import numpy as np, pandas as pd

SHRINK, LGV, MINREG = 150.0, 0.30, 12.0


def load_players(path):
    p = pd.read_parquet(path)
    p = p[p.season_type == 2].copy()
    for c in ['minutes', 'points', 'field_goals_made', 'field_goals_attempted', 'free_throws_made', 'free_throws_attempted',
              'offensive_rebounds', 'defensive_rebounds', 'steals', 'assists', 'blocks', 'fouls', 'turnovers']:
        p[c] = pd.to_numeric(p[c], errors='coerce').fillna(0)
    p['gs'] = (p.points + .4 * p.field_goals_made - .7 * p.field_goals_attempted - .4 * (p.free_throws_attempted - p.free_throws_made)
               + .7 * p.offensive_rebounds + .3 * p.defensive_rebounds + p.steals + .7 * p.assists + .7 * p.blocks - .4 * p.fouls - p.turnovers)
    p['dt'] = pd.to_datetime(p.game_date_time, utc=True)
    p['gid'] = p.game_id.astype(int)
    return p[['gid', 'dt', 'team_abbreviation', 'athlete_id', 'athlete_display_name', 'minutes', 'gs']]


def absences(p, repl=0.18):
    """DataFrame gid, team, miss_act, miss_prev, full (value of all regulars), names_act, names_prev."""
    p = p.sort_values('dt')
    games = p[['gid', 'dt', 'team_abbreviation']].drop_duplicates(['gid', 'team_abbreviation']).sort_values('dt')
    played = p[p.minutes > 0]
    by_gt = {k: g for k, g in played.groupby(['gid', 'team_abbreviation'])}
    # running season totals per player (any team) and per-team history
    tot_gs, tot_min = {}, {}
    last_team = {}          # athlete -> team of his latest game played
    hist = {}               # (team) -> list of (gid, {athlete: minutes})
    recent_min = {}         # (team, athlete) -> list of minutes in games played
    names = {}
    out = []
    for gid, t in zip(games.gid.values, games.team_abbreviation.values):
        H = hist.setdefault(t, [])
        last10 = H[-10:]
        cand = set(a for _, m in last10 for a in m)
        reg = {}; emd = {}
        for a in cand:
            if last_team.get(a) != t: continue
            mins = recent_min.get((t, a), [])[-10:]
            if not mins: continue
            em = float(np.mean(mins))
            if em < MINREG: continue
            v = (tot_gs.get(a, 0) + LGV * SHRINK) / (tot_min.get(a, 0) + SHRINK)
            reg[a] = max(0.0, em * (v - repl)); emd[a] = em
        cur = by_gt.get((gid, t))
        now = set(cur.athlete_id) if cur is not None else set()
        prev = set(H[-1][1]) if H else set()
        ma = [a for a in reg if a not in now]
        mp = [a for a in reg if a not in prev]
        out.append((gid, t, sum(reg[a] for a in ma), sum(reg[a] for a in mp), sum(reg.values()),
                    '; '.join(names.get(a, '') for a in sorted(ma, key=lambda a: -reg[a]) if reg[a] > 0.5),
                    '; '.join(names.get(a, '') for a in sorted(mp, key=lambda a: -reg[a]) if reg[a] > 0.5),
                    [(a, emd[a], reg[a]) for a in ma], [(a, emd[a], reg[a]) for a in mp], [(a, emd[a], reg[a]) for a in reg]))
        # update with this game
        if cur is not None:
            m = {}
            for r in cur.itertuples():
                a = r.athlete_id
                tot_gs[a] = tot_gs.get(a, 0) + r.gs; tot_min[a] = tot_min.get(a, 0) + r.minutes
                last_team[a] = t; recent_min.setdefault((t, a), []).append(r.minutes); names[a] = r.athlete_display_name
                m[a] = r.minutes
            H.append((gid, m))
    # regulars right now (for upcoming games): same rule as above, after the latest game
    now = {}
    for t, H in hist.items():
        cand = set(a for _, m in H[-10:] for a in m)
        lst = []
        for a in cand:
            if last_team.get(a) != t: continue
            mins = recent_min.get((t, a), [])[-10:]
            em = float(np.mean(mins)) if mins else 0
            if em < MINREG: continue
            v = (tot_gs.get(a, 0) + LGV * SHRINK) / (tot_min.get(a, 0) + SHRINK)
            lst.append((a, em, max(0.0, em * (v - repl)), names.get(a, ''), a in H[-1][1]))
        now[t] = sorted(lst, key=lambda r: -r[2])
    absences.regulars_now = now
    return pd.DataFrame(out, columns=['gid', 'team', 'miss_act', 'miss_prev', 'full', 'who_act', 'who_prev', 'ids_act', 'ids_prev', 'ids_reg'])
