"""Committee view for cfb-grades.html: how the CFP selection committee would rank teams, from their resumes.

Aidan, Dec 5 2026: "a separate rating system in a new tab for what the CFP committee or AP values... I like how we have
Ohio State here but the committee may value different things". The betting grades measure how good a team is; this measures
what the committee rewards: wins and losses, who you played, who you beat, bad losses, power-conference membership, plus
team strength (its "eye test").

Model: a pairwise logistic fit (is team A ranked above team B?) on the committee's FINAL top 25 for 2014-2025 (2020 left out),
tools/cfb_committee_history.json. Each feature is standardized within the season's contender pool (FBS teams that are top 40
by strength or have 9+ wins). Team strength = a ridge power rating from capped scoring margins (24), home field fit, FCS
teams pooled. Quality wins/bad losses use that strength rank. Leave-one-season-out backtest: see the fit file.

Usage:
  python3 -I tools/cfb_committee.py fit SCHED_DIR tools/cfb_committee_fit.json      (SCHED_DIR has cfb_schedules_<year>.csv)
  python3 -I tools/cfb_committee.py build SCHEDULE.csv cfb-data/grades.csv tools/cfp_state.json tools/cfb_committee_fit.json cfb-data/committee.json
SCHEDULE.csv = this season's cfbfastR schedule
(https://raw.githubusercontent.com/sportsdataverse/cfbfastR-data/main/schedules/csv/cfb_schedules_<season>.csv).
Information only: not used by the betting model.
"""
import sys, json, os, datetime
import numpy as np, pandas as pd

FIX = {'Miami (FL)': 'Miami', 'Appalachian State': 'App State'}
P4 = {'SEC', 'Big Ten', 'Big 12', 'ACC'}
# Dec 6 2026 (Aidan): fit on the 12-team playoff seasons only (2024 on), with his blend of the committee's previous
# ranking and schedule strength plus wins, losses and power-conference membership. Power rating was tested too: its
# weight flipped sign between the two seasons (+0.17 / -0.54), i.e. no effect once the previous ranking is in, so it is
# left out. Each season tested after fitting on the other: top-12 miss 0.92/0.67 spots vs 1.42/1.0 for the older
# 10-input, all-seasons model.
FIT_FROM = 2024
FEATS = ['prev', 'sos', 'W', 'L', 'p4']
LABEL = {'W': 'Wins', 'L': 'Losses', 'pr': 'Team strength (eye test)', 'sos': 'Schedule strength',
         'q10': 'Wins over top-10 teams', 'q25': 'Wins over teams ranked 11-25', 'q50': 'Wins over teams ranked 26-50',
         'bad': 'Bad losses (to a team outside the top 60 or FCS)', 'p4': 'Power-conference team (or Notre Dame)',
         'prev': "Committee's previous ranking (it rarely reorders teams)"}

def features(s, y, prev=None):
    s = s[(s.season_type == 'regular') & (s.completed == True) & s.home_points.notna() & s.away_points.notna()].copy()
    fbs = set(s.loc[s.home_division == 'fbs', 'home_team']) | set(s.loc[s.away_division == 'fbs', 'away_team'])
    conf = dict(zip(s.home_team, s.home_conference)) | dict(zip(s.away_team, s.away_conference))
    nm = lambda t: t if t in fbs else 'FCS'
    s['h'] = s.home_team.map(nm); s['a'] = s.away_team.map(nm)
    s = s[~((s.h == 'FCS') & (s.a == 'FCS'))]
    teams = sorted(fbs) + ['FCS']; ix = {t: i for i, t in enumerate(teams)}
    X = np.zeros((len(s), len(teams) + 1)); yv = np.clip((s.home_points - s.away_points).values, -24, 24)
    for k, (h, a, neu) in enumerate(zip(s.h, s.a, s.neutral_site)):
        X[k, ix[h]] = 1; X[k, ix[a]] = -1; X[k, -1] = 0 if neu == True else 1
    w = np.linalg.solve(X.T @ X + 3.0 * np.eye(X.shape[1]), X.T @ yv)
    pr = dict(zip(teams, w[:-1])); pr['FCS'] = min(pr['FCS'], np.percentile([pr[t] for t in fbs], 5))
    prk = {t: i + 1 for i, t in enumerate(sorted(fbs, key=lambda t: -pr[t]))}
    rows = []
    for t in fbs:
        res = [(r.a, r.home_points - r.away_points) for r in s[s.home_team == t].itertuples()] + \
              [(r.h, r.away_points - r.home_points) for r in s[s.away_team == t].itertuples()]
        c = conf.get(t, '')
        rk = lambda o: 999 if o == 'FCS' else prk[o]
        rows.append(dict(team=t, conf=c, W=sum(m > 0 for _, m in res), L=sum(m < 0 for _, m in res), pr=pr[t], prk=prk[t],
            sos=float(np.mean([pr[o] for o, _ in res])) if res else 0.0,
            q10=sum(m > 0 and rk(o) <= 10 for o, m in res), q25=sum(m > 0 and 10 < rk(o) <= 25 for o, m in res),
            q50=sum(m > 0 and 25 < rk(o) <= 50 for o, m in res), bad=sum(m < 0 and rk(o) > 60 for o, m in res),
            p4=int(c in P4 or (c == 'Pac-12' and y <= 2023) or t == 'Notre Dame')))
    d = pd.DataFrame(rows).set_index('team')
    pr_ = {FIX.get(t, t): i + 1 for i, t in enumerate(prev or [])}
    d['prev'] = [max(0, 26 - pr_.get(t, 26)) for t in d.index]  # 25 for #1 down to 1 for #25, 0 unranked
    d['sosrk'] = d.sos.rank(ascending=False, method='min').astype(int)
    return d

def pool(d): return d[(d.prk <= 40) | (d.W >= 9)]
def z(d, ref): return (d[FEATS] - ref[FEATS].mean()) / ref[FEATS].std().replace(0, 1)

def pairs(d, ranking):
    rk = {t: i + 1 for i, t in enumerate(ranking)}
    p = d[d.index.isin(rk) | d.index.isin(pool(d).index)]
    Z = z(p, pool(d)); ts = list(p.index); X, Y, W = [], [], []
    for i, a in enumerate(ts):
        for b in ts[i + 1:]:
            ra, rb = rk.get(a, 99), rk.get(b, 99)
            if ra == rb: continue
            wt = 1.5 if max(ra, rb) <= 12 else 1.0; diff = (Z.loc[a] - Z.loc[b]).values; lab = int(ra < rb)
            X += [diff, -diff]; Y += [lab, 1 - lab]; W += [wt, wt]
    return np.array(X), np.array(Y), np.array(W)

def fitc(data, hist, years):
    from sklearn.linear_model import LogisticRegression
    X, Y, W = zip(*[pairs(data[y], hist[y]) for y in years])
    return LogisticRegression(C=1.0, fit_intercept=False, max_iter=5000).fit(np.vstack(X), np.concatenate(Y), sample_weight=np.concatenate(W)).coef_[0]

def scores(d, coef): return pd.Series(z(d, pool(d)).values @ coef, d.index).sort_values(ascending=False)

def do_fit(sdir, out):
    hist = {int(k): [FIX.get(t, t) for t in v] for k, v in json.load(open(os.path.join(os.path.dirname(__file__), 'cfb_committee_history.json'))).items() if k.isdigit()}
    prev = {int(k): v for k, v in json.load(open(os.path.join(os.path.dirname(__file__), 'cfb_committee_prev_history.json'))).items() if k.isdigit()}
    hist = {y: v for y, v in hist.items() if y >= FIT_FROM}
    data = {y: features(pd.read_csv(f'{sdir}/cfb_schedules_{y}.csv'), y, prev[y]) for y in hist}
    bt = []
    for y in hist:
        c = fitc(data, hist, [x for x in hist if x != y]); a = hist[y]
        p = list(scores(data[y], c).index); q = list(data[y].sort_values('prk').index)
        C0 = FEATS[:]; FEATS[:] = [x for x in C0 if x != 'prev']; c2 = fitc(data, hist, [x for x in hist if x != y]); r = list(scores(data[y], c2).index); FEATS[:] = C0
        f = lambda p: (float(np.mean([abs(p.index(t) - i) for i, t in enumerate(a[:12])])), len(set(p[:12]) & set(a[:12])), len(set(p[:25]) & set(a[:25])), float(np.mean([abs(p.index(t) - i) for i, t in enumerate(a)])))
        bt.append(dict(season=y, model=f(p), strength_only=f(q), resume_only=f(r)))
    coef = fitc(data, hist, list(hist))
    m = np.array([b['model'] for b in bt]).mean(0)[1:]; s = np.array([b['strength_only'] for b in bt]).mean(0)[1:]; r = np.array([b['resume_only'] for b in bt]).mean(0)[1:]
    t12 = [round(b['model'][0], 2) for b in bt]
    json.dump(dict(built=str(datetime.date.today()), seasons=sorted(hist), feats=FEATS, coef=[round(float(x), 4) for x in coef],
        backtest=dict(top12=round(m[0], 1), top25=round(m[1], 1), miss=round(m[2], 1), s_top12=round(s[0], 1), s_top25=round(s[1], 1), s_miss=round(s[2], 1), r_top25=round(r[1], 1), r_miss=round(r[2], 1), top12_miss=round(float(np.mean(t12)), 2), old_top12_miss=1.21, old_miss=1.16),
        by_season=bt), open(out, 'w'), indent=1)
    print(json.dumps(dict(zip(FEATS, coef.round(2)))), m.round(2), s.round(2))

def espn_fill(full):
    """Fill games the cfbfastR file hasn't marked final yet (it can lag a day) from ESPN's scoreboard; same game ids."""
    import urllib.request
    now = pd.Timestamp.now(tz='UTC'); st = pd.to_datetime(full.start_date, utc=True, errors='coerce')
    todo = full[(full.completed != True) & (st < now) & (st > now - pd.Timedelta(days=10))]
    n = 0
    for day in sorted(set(st[todo.index].dt.tz_convert('America/New_York').dt.strftime('%Y%m%d'))):
        try:
            u = f'https://site.api.espn.com/apis/site/v2/sports/football/college-football/scoreboard?dates={day}&groups=80&limit=300'
            ev = json.load(urllib.request.urlopen(urllib.request.Request(u, headers={'User-Agent': 'Mozilla/5.0'}), timeout=30)).get('events', [])
        except Exception as e:
            print('ESPN scoreboard failed for', day, e); continue
        for e in ev:
            c = e['competitions'][0]
            if not c['status']['type'].get('completed'): continue
            i = full.index[full.game_id.astype(str) == str(e['id'])]
            if not len(i) or full.loc[i[0], 'completed'] == True: continue
            sc = {t['homeAway']: float(t['score']) for t in c['competitors']}
            full.loc[i[0], ['home_points', 'away_points', 'completed']] = [sc['home'], sc['away'], True]; n += 1
    print('filled from ESPN:', n)
    return full

def do_build(spath, gpath, state, fitp, out):
    full = pd.read_csv(spath); y = int(full.season.max()); F = json.load(open(fitp)); coef = np.array(F['coef'])
    full['completed'] = full.completed.astype(object); full = espn_fill(full)
    assert F['feats'] == FEATS
    st = json.load(open(state)); prev = st.get('pre_title_ranking') or st.get('ranking', [])
    final = st.get('final_ranking') or []
    d = features(full, y, prev); sc = scores(d, coef); rank = {t: i + 1 for i, t in enumerate(sc.index)}
    Z = z(d, pool(d)); crk = {t: i + 1 for i, t in enumerate(final or st.get('ranking', []))}
    g = pd.read_csv(gpath).set_index('team'); grk = g['rank'].to_dict()
    # conference title games not played yet: rank if each side wins (by 7)
    done = full[(full.completed == True)]
    pend = full[(full.completed != True) & (full.season_type == 'regular') & (full.home_conference == full.away_conference) &
                (full.home_division == 'fbs') & full.notes.fillna('').str.contains('Championship')]
    ccg = {}
    for _, gm in pend.iterrows():
        for win in (gm.home_team, gm.away_team):
            x = full.copy(); i = gm.name
            x.loc[i, 'completed'] = True; x.loc[i, 'home_points'] = 31 if win == gm.home_team else 24; x.loc[i, 'away_points'] = 24 if win == gm.home_team else 31
            r = {t: k + 1 for k, t in enumerate(scores(features(x, y, prev), coef).index)}
            lose = gm.away_team if win == gm.home_team else gm.home_team
            ccg.setdefault(win, {'opp': lose, 'game': gm.notes if isinstance(gm.notes, str) else 'Conference title game', 'start': gm.start_date})['win'] = r[win]
            ccg.setdefault(lose, {'opp': win, 'game': gm.notes if isinstance(gm.notes, str) else 'Conference title game', 'start': gm.start_date})['lose'] = r[lose]
    top = [t for t in sc.index if rank[t] <= 40 or t in crk or t in ccg]
    teams = []
    for t in top:
        r = d.loc[t]
        teams.append(dict(team=t, conf=r.conf, W=int(r.W), L=int(r.L), rank=rank[t], score=round(50 + 4 * float(sc[t]), 1),
            cfp=crk.get(t), grade_rank=int(grk[t]) if t in grk else None, grade=float(g.loc[t, 'grade']) if t in g.index else None,
            str_rank=int(r.prk), sos_rank=int(r.sosrk), q10=int(r.q10), q25=int(r.q25), q50=int(r.q50), bad=int(r.bad),
            parts={k: round(4 * float(coef[j] * Z.loc[t, k]), 1) for j, k in enumerate(FEATS)}, ccg=ccg.get(t)))
    last = done[done.home_points.notna()].start_date.max()
    json.dump(dict(updated=datetime.datetime.now(datetime.timezone.utc).isoformat(timespec='minutes'), season=y, through=str(last)[:10],
        cfp_date='Final' if final else st.get('ranking_date', ''), cfp_final=bool(final), prev_date=st.get('pre_title_date', st.get('ranking_date', '')), fit=dict(seasons=F['seasons'], backtest=F['backtest']),
        weights=[dict(k=k, label=LABEL[k], w=round(float(c), 2)) for k, c in zip(FEATS, coef)], teams=teams), open(out, 'w'), separators=(',', ':'))
    print('built', out, len(teams), 'teams; title games pending:', len(pend))

if __name__ == '__main__':
    if sys.argv[1] == 'fit': do_fit(*sys.argv[2:4])
    else: do_build(*sys.argv[2:7])
