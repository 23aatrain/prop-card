"""Build cfb-data/team_stats.json: season team stats and FBS rankings for the CFB Team Grades page's team panel
(Aidan, Dec 4 2026: "similar team profiles for CFB team grades as we have for NFL").

Usage: python3 -I tools/build_cfb_team_stats.py WORKDIR cfb-data/team_stats.json [--season 2026] [--refresh]

Downloads this season's cfbfastR play-by-play and schedule into WORKDIR (kept between runs unless --refresh):
  https://github.com/sportsdataverse/sportsdataverse-data/releases/download/cfbfastR_cfb_pbp/play_by_play_<season>.parquet
  https://raw.githubusercontent.com/sportsdataverse/cfbfastR-data/main/schedules/csv/cfb_schedules_<season>.csv

Same shape as nfl_matchups.json "teams": per team, offense and defense (what it allowed) raw season numbers, each ranked
among FBS teams (1 = best), the opponent-adjusted rank for the play stats (offense and defense effects fitted together,
shrunk toward average, FCS opponents pooled as one team), an overall offense/defense rank (adjusted EPA per play), and
special teams. Raw numbers count every game a team played, FCS opponents included. Not used by the spread model.
"""
import json, os, re, subprocess, sys, datetime
import numpy as np, pandas as pd

PBP = 'https://github.com/sportsdataverse/sportsdataverse-data/releases/download/cfbfastR_cfb_pbp/play_by_play_%d.parquet'
SCH = 'https://raw.githubusercontent.com/sportsdataverse/cfbfastR-data/main/schedules/csv/cfb_schedules_%d.csv'
COLS = ['game_id', 'week', 'pos_team', 'def_pos_team', 'play_type', 'play_text', 'rush', 'pass', 'EPA', 'success', 'yards_gained',
        'down', 'distance', 'sack', 'stuffed_run', 'penalty_flag', 'yds_fg', 'home', 'neutral_site']
# stat: higher is better for an offense (True), worse (False), or no direction (None: shown without a rank)
GOOD = {'ppg': True, 'ypp': True, 'epa': True, 'rush_epa': True, 'pass_epa': True, 'sr': True, 'third': True, 'expl': True,
        'stuff': False, 'sack_rate': False, 'to_pg': False, 'plays': None, 'pass_rate': None}
ADJ = ['epa', 'rush_epa', 'pass_epa', 'sr', 'expl', 'stuff']          # play stats that also get an opponent-adjusted rank
TO_TYPES = {'Interception Return', 'Interception Return Touchdown', 'Fumble Recovery (Opponent)', 'Fumble Return Touchdown',
            'Fumble Recovery (Opponent) Touchdown'}


def fetch(url, f, refresh):
    if refresh or not os.path.exists(f):
        if subprocess.run(['curl', '-sSfL', '-o', f, url]).returncode:
            raise SystemExit('download failed: ' + url)


def yds(text, pat):
    m = re.search(pat, text or '', re.I)
    return None if not m else 0.0 if m.group(1) is None else float(m.group(1))


def main():
    wd, out = sys.argv[1], sys.argv[2]; args = sys.argv[3:]
    today = datetime.date.today()
    Y = int(args[args.index('--season') + 1]) if '--season' in args else today.year - (today.month < 7)
    os.makedirs(wd, exist_ok=True)
    fetch(PBP % Y, os.path.join(wd, f'pbp_{Y}.parquet'), '--refresh' in args)
    fetch(SCH % Y, os.path.join(wd, f'sched_{Y}.csv'), '--refresh' in args)
    s = pd.read_csv(os.path.join(wd, f'sched_{Y}.csv'), low_memory=False)
    s = s[(s.completed == True) & s.home_points.notna()]
    fbs = sorted(set(s.loc[s.home_division == 'fbs', 'home_team']) | set(s.loc[s.away_division == 'fbs', 'away_team']))
    d = pd.read_parquet(os.path.join(wd, f'pbp_{Y}.parquet'), columns=COLS)
    d = d[d.game_id.isin(s.game_id) & d.pos_team.notna() & d.def_pos_team.notna()]

    # ---- points (schedule, every completed game) ----
    pf = pd.concat([s[['home_team', 'home_points', 'away_points']].set_axis(['team', 'pf', 'pa'], axis=1),
                    s[['away_team', 'away_points', 'home_points']].set_axis(['team', 'pf', 'pa'], axis=1)])
    pts = pf.groupby('team').agg(gp=('pf', 'size'), pf=('pf', 'mean'), pa=('pa', 'mean'))

    # ---- scrimmage plays: runs and dropbacks (sacks count as dropbacks) ----
    p = d[((d.rush == 1) | (d['pass'] == 1)) & d.EPA.notna()].copy()
    ps, ru = p['pass'] == 1, p.rush == 1
    p['re'] = p.EPA.where(ru); p['pe'] = p.EPA.where(ps); p['pr'] = ps.astype(float)
    p['ex'] = ((ru & (p.yards_gained >= 10)) | (ps & (p.yards_gained >= 20))).astype(float)
    p['st'] = p.stuffed_run.where(ru).astype(float); p['sk'] = p.sack.where(ps).astype(float)
    t3 = (p.down == 3) & (p.penalty_flag != True)
    p['t3'] = (p.yards_gained >= p.distance).where(t3).astype(float)
    p['ha'] = np.where(p.neutral_site == True, 0, np.where(p.pos_team == p.home, 1, -1))
    tov = d[d.play_type.isin(TO_TYPES) & ~d.play_text.fillna('').str.contains('punt|kickoff|kick off|field goal', case=False)]

    def side(k):
        g = p.groupby(k)
        o = pd.DataFrame({'ypp': g.yards_gained.mean(), 'epa': g.EPA.mean(), 'rush_epa': g.re.mean(), 'pass_epa': g.pe.mean(),
                          'sr': g.success.mean(), 'expl': g.ex.mean(), 'stuff': g.st.mean(), 'sack_rate': g.sk.mean(),
                          'pass_rate': g.pr.mean(), 'third': g.t3.mean(), 'n': g.size(), 'games': g.game_id.nunique()})
        o['to_pg'] = tov.groupby(k).size().reindex(o.index).fillna(0) / o.games; o['plays'] = o.n / o.games
        return o
    O, D = side('pos_team'), side('def_pos_team')
    O['ppg'] = pts.pf; D['ppg'] = pts.pa

    # ---- opponent-adjusted ratings: offense + defense + home edge, per team-game, ridge toward average ----
    gm = p.groupby(['game_id', 'pos_team', 'def_pos_team'], as_index=False).agg(
        epa=('EPA', 'mean'), rush_epa=('re', 'mean'), pass_epa=('pe', 'mean'), sr=('success', 'mean'), expl=('ex', 'mean'),
        stuff=('st', 'mean'), ha=('ha', 'first')).dropna(subset=ADJ)
    F = set(fbs)
    gm['o'] = np.where(gm.pos_team.isin(F), gm.pos_team, '(FCS)'); gm['d'] = np.where(gm.def_pos_team.isin(F), gm.def_pos_team, '(FCS)')
    t = sorted(set(gm.o) | set(gm.d)); ix = {k: i for i, k in enumerate(t)}; n = len(t)
    A = np.zeros((len(gm), 2 * n + 2)); r = np.arange(len(gm))
    A[r, [ix[k] for k in gm.o]] = 1; A[r, [n + ix[k] for k in gm.d]] = 1; A[:, 2 * n] = 1; A[:, 2 * n + 1] = gm.ha.values
    AtA = A.T @ A + np.diag(np.r_[np.full(2 * n, 4.0), 1e-6, 1e-6]); R = {}
    for m in ADJ:
        b = np.linalg.solve(AtA, A.T @ gm[m].values)
        R[m] = dict(o=dict(zip(t, b[:n])), d=dict(zip(t, b[n:2 * n])), mu=float(b[2 * n]))
    teams_ = [k for k in fbs if k in ix and k in O.index and k in D.index]

    def adj_rank(m, sd):
        v = R[m][sd]; better_high = GOOD[m] == (sd == 'o')
        return {k: i + 1 for i, k in enumerate(sorted(teams_, key=lambda k: -v[k] if better_high else v[k]))}
    AR = {(m, sd): adj_rank(m, sd) for m in ADJ for sd in ('o', 'd')}

    def rank(df, k, defense):
        good = GOOD[k]
        if good is None: return {}
        ser = df.loc[teams_, k].dropna().round(4)
        return ser.rank(method='min', ascending=(good is False) != defense).astype(int).to_dict()   # ties share the better rank

    RK = {(k, w): rank(df, k, w == 'def') for k in GOOD for w, df in (('off', O), ('def', D))}
    st = special_teams(d, teams_)
    teams = {}
    for tm in teams_:
        e = {'gp': int(pts.gp.get(tm, 0))}
        for w, df in (('off', O), ('def', D)):
            u = {}
            for k in GOOD:
                v = df.at[tm, k]
                if pd.isna(v): continue
                u[k] = {'v': round(float(v), 4)}
                if tm in RK[(k, w)]: u[k]['rank'] = RK[(k, w)][tm]
                if k in ADJ: u[k]['adj_rank'] = AR[(k, 'o' if w == 'off' else 'd')][tm]
            e[w] = u
        e['overall'] = {'off': AR[('epa', 'o')][tm], 'def': AR[('epa', 'd')][tm],
                        'off_v': round(R['epa']['o'][tm] + R['epa']['mu'], 4), 'def_v': round(R['epa']['d'][tm] + R['epa']['mu'], 4)}
        if tm in st: e['st'] = st[tm]
        teams[tm] = e
    wk = int(s[s.game_id.isin(d.game_id)].week.max())
    json.dump({'season': Y, 'through_week': wk, 'n_teams': len(teams),
               'note': 'Raw numbers count every game, FCS opponents included; ranks are among FBS teams.', 'teams': teams},
              open(out, 'w'), separators=(',', ':'))
    print(len(teams), 'FBS teams written, through week', wk)


def special_teams(d, teams_):
    """Kicking team is pos_team on kickoffs, punts and field goals in cfbfastR. Yardage is read from the play text."""
    RET = r'(?:returns?|returned) (?:for )?(-?\d+) (?:yds|yards|yd)|(?:returns?|returned) for (no gain)|(\d+) yd (?:punt|kickoff) return'
    def ret(x):
        m = re.search(RET, x or '', re.I)
        if not m: return None
        return 0.0 if m.group(2) else float(m.group(1) or m.group(3))
    pu = d[d.play_type.isin(['Punt', 'Punt Return', 'Punt Return Touchdown', 'Blocked Punt', 'Blocked Punt Touchdown'])].copy()
    pu['dist'] = pu.play_text.map(lambda x: yds(x, r'punt (?:for )?(-?\d+) (?:yds|yards|yd)'))
    pu['ret'] = pu.play_text.map(ret)
    pu['tb'] = pu.play_text.fillna('').str.contains('touchback', case=False)
    pn = pu[pu.dist.notna()].copy(); pn['net'] = pn.dist - pn.ret.fillna(0) - 20 * pn.tb
    prr = pu[pu.ret.notna() & ~pu.tb]
    ko = d[d.play_type.isin(['Kickoff', 'Kickoff Return Touchdown', 'Kickoff Return (Offense)'])].copy()
    ko['ret'] = ko.play_text.map(ret)
    ko = ko[ko.ret.notna() & ~ko.play_text.fillna('').str.contains('touchback|fair catch|onside', case=False)]
    fg = d[d.play_type.isin(['Field Goal Good', 'Field Goal Missed', 'Blocked Field Goal', 'Blocked Field Goal Touchdown'])].copy()
    fg['dist'] = fg.yds_fg.where(fg.yds_fg.notna(), fg.play_text.map(lambda x: yds(x, r'(\d+)\s*(?:yd|yds|yard|yards)\b')))
    fg['made'] = (fg.play_type == 'Field Goal Good').astype(float)
    fga = fg.groupby('pos_team').size()
    fg50 = fg[fg.dist >= 50].groupby('pos_team').made.apply(lambda x: f'{int(x.sum())}/{len(x)}')
    S = {'fg_pct': (fg.groupby('pos_team').made.mean(), True), 'punt_net': (pn.groupby('pos_team').net.mean(), True),
         'kr_avg': (ko.groupby('def_pos_team').ret.mean(), True), 'pr_avg': (prr.groupby('def_pos_team').ret.mean(), True),
         'kr_allowed': (ko.groupby('pos_team').ret.mean(), False), 'pr_allowed': (prr.groupby('pos_team').ret.mean(), False)}
    out = {}
    for k, (ser, good) in S.items():
        ser = ser.reindex(teams_).dropna(); rk = ser.round(4).rank(method='min', ascending=not good).astype(int).to_dict()
        for tm, v in ser.items(): out.setdefault(tm, {})[k] = {'v': round(float(v), 4), 'rank': rk[tm]}
    for tm in out:
        if tm in fga: out[tm]['fga'] = int(fga[tm])
        if tm in fg50: out[tm]['fg50'] = fg50[tm]
    return out


if __name__ == '__main__':
    main()
