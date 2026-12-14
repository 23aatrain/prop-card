"""Walk-forward backtest of the NHL Team Grades model (ratings frozen the morning of each game, as the page uses them).

Usage: python3 -I tools/nhl_backtest.py OUT.json DATADIR SEASON ... (oldest first, e.g. 2023 2024 2025 2026 2027; the first is
only a prior). DATADIR holds the fastRhockey files nhl_schedule_S, linescore_S, team_box_S, goalie_box_S, scoring_S (.parquet).
Each game uses the goalies who actually started (the page uses that night's announced or expected starter).
Writes win-chance log loss, average miss on the margin and total, and per-game predictions (for grading against sportsbooks).
Tuned on 2023-24 and 2024-25; 2025-26 and this season are blind tests.
"""
import sys, os, json, math
sys.path.insert(0, os.path.dirname(__file__))
import numpy as np, pandas as pd
import nhl_model as M


def load(D, S):
    f = lambda t: os.path.join(D, f'{t}_{S}.parquet')
    return M.load_games(f('nhl_schedule'), f('linescore'), f('team_box'), f('goalie_box'), f('scoring')), M.goalie_rows(f('goalie_box'))


def run(G, GR, p=M.P, keep=False, use_goalies=True, inj=True):
    tm = lambda g: sorted(set(g.home) | set(g.away))
    out, rows_all = [], {}
    for k in range(1, len(G)):
        g, gp = G[k], G[k - 1]
        T, Tp = tm(g), tm(gp); ti = {t: i for i, t in enumerate(T)}
        gkp, _ = M.goalie_ratings(GR[k - 1], gp.dt.max() + pd.Timedelta(days=1), None, p)
        prev = M.solve(gp[gp.stype == 'R'], Tp, gp.dt.max() + pd.Timedelta(days=1), None, {**p, 'HALF': 1e9}, gkp)
        prior = M.season_prior(prev, Tp, T, p)
        rs = g[g.stype == 'R']; rows = []
        for d, day in rs.groupby('date'):
            asof = pd.Timestamp(d).tz_localize(M.ET)
            gk, _ = M.goalie_ratings(GR[k], asof, gkp, p) if use_goalies else ({}, 0)
            r = M.solve(rs, T, asof, prior, p, gk)
            for x in day.itertuples():
                lh, la = M.expect(r, ti, x.home, x.away, False, gk.get(x.hgk, 0.0), gk.get(x.agk, 0.0),
                                  getattr(x, 'mh', 0.0) if inj else 0.0, getattr(x, 'ma', 0.0) if inj else 0.0)
                pr = M.probs(lh, la)
                rows.append((x.gid, x.hsc - x.asc, lh - la, x.hsc + x.asc, lh + la + pr['tie'], pr['ph'], int(x.hsc > x.asc), lh, la))
        a = np.array(rows, dtype=float)
        ph = np.clip(a[:, 5], 1e-6, 1 - 1e-6); y = a[:, 6]
        lab = f"{int(str(g.season.iloc[0])[-4:]) - 1}-{str(int(str(g.season.iloc[0])[-4:]) % 100).zfill(2)}"
        out.append(dict(season=lab, n=len(a), ll=round(float(-np.mean(y * np.log(ph) + (1 - y) * np.log(1 - ph))), 4),
                        brier=round(float(np.mean((ph - y) ** 2)), 4), mae=round(float(np.abs(a[:, 1] - a[:, 2]).mean()), 3),
                        tmae=round(float(np.abs(a[:, 3] - a[:, 4]).mean()), 3), tbias=round(float((a[:, 3] - a[:, 4]).mean()), 3),
                        pick=round(float(np.mean((ph > .5) == (y == 1))), 3), blind=lab not in ('2023-24', '2024-25')))
        if keep: rows_all[lab] = [[int(r[0]), round(r[7], 3), round(r[8], 3), round(r[5], 4), int(r[1]), int(r[3])] for r in rows]   # gid, home xG, away xG, home win, margin, total
    return out, rows_all


if __name__ == '__main__':
    OUT, D, *SS = sys.argv[1:]
    import nhl_inj as I
    L = [load(D, s) for s in SS]
    G, GR = [x[0] for x in L], [x[1] for x in L]
    B2B = 0.35   # same as tools/nhl_build.py
    for k, s_ in enumerate(SS):   # injured skaters (who actually sat) and back-to-backs, as the page uses them
        ab = I.absences(I.load_skaters(os.path.join(D, f'skater_box_{s_}.parquet')))[0].set_index(['gid', 'team']).act
        sc = M._sched(os.path.join(D, f'nhl_schedule_{s_}.parquet')); sc = sc[sc.game_type == 'R']
        fl = M.b2b_flags(pd.DataFrame({'gid': sc.game_id.astype(int), 'dt': sc.dt, 'home': sc.home_team_abbr, 'away': sc.away_team_abbr}))
        G[k]['mh'] = [float(ab.get((i, t), 0)) + B2B * fl.get((i, t), 0) for i, t in zip(G[k].gid, G[k].home)]
        G[k]['ma'] = [float(ab.get((i, t), 0)) + B2B * fl.get((i, t), 0) for i, t in zip(G[k].gid, G[k].away)]
    res, rows = run(G, GR, keep=True)
    for s in res: print(s)
    json.dump(dict(seasons=res, params=M.P), open(OUT, 'w'), indent=1)
    json.dump(rows, open(OUT.replace('.json', '_rows.json'), 'w'), separators=(',', ':'))
