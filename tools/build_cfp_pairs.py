"""Model lines and totals for every possible CFP matchup (cfb-data/cfp_pairs.json), read by tools/cfp_sim.py.

Usage: python3 -I tools/build_cfp_pairs.py WORKDIR cfb-data/cfp_pairs.json tools/cfp_state.json

WORKDIR = the weekly CFB run's work folder, after cfb_weekly.py has run there (it holds cfb_weekly.py, fpi.txt,
massey.txt, the downloaded data and cfb_lines.csv). This copies that folder to a scratch folder, writes an sl.txt
listing every ordered pair of contenders (the CFP top 25, the conference title-game teams and the top 30 by
grade), reruns cfb_weekly.py there unchanged, and reads the model's own spread and total for each pair. Nothing
in WORKDIR is changed. qb_out.txt, if present, is kept, so this week's QB-out adjustments apply to every pair.

Stored as matrices over `teams`. From the two directions of each pair: home = the model's margin with that team at home (its usual formula,
home edge included); neutral = (margin(A home) - margin(B home) - edge(A) + edge(B)) / 2, i.e. the same formula
with both teams' home edges taken out; total = the totals model (it does not depend on the site).
market = this week's listed spread and total for games already on the slate (from WORKDIR/cfb_lines.csv; its model
spread is neutral for neutral-site games, since cfb_weekly.py's Dec 3 2026 fix).
"""
import sys, os, json, shutil, subprocess, tempfile, datetime, itertools, re
import pandas as pd

W, OUT, STATE = sys.argv[1:4]
W = os.path.abspath(W)
g = pd.read_csv(f'{W}/cfb_grades.csv')
st = json.load(open(STATE))
s = pd.read_csv(f'{W}/sched_2026.csv', low_memory=False)
ccg = s[s.notes.fillna('').str.contains('Championship') & (s.season_type == 'regular') & (s.home_division == 'fbs') & (s.away_division == 'fbs')]
teams = list(dict.fromkeys(list(st.get('ranking', [])) + list(ccg.home_team) + list(ccg.away_team) + list(g.sort_values('grade', ascending=False).team.head(30))))
teams = [t for t in teams if t in set(g.team)]
tmp = tempfile.mkdtemp(prefix='cfp_pairs_')
skip = {'sl.txt', 'bet_log.csv', 'prev_grades.csv', 'cfb_bets.csv', 'cfb_lines.csv', 'cfb_totals.csv', 'cfb_grades.csv', 'tot_pred.csv', 'F.pkl', 'team26.pkl', 'feat.py', 'tot_core.py'}
for n in os.listdir(W):
    p = os.path.join(W, n)
    if n in skip: continue
    if os.path.isdir(p): shutil.copytree(p, os.path.join(tmp, n))
    elif n.endswith(('.csv', '.txt', '.py')): shutil.copy2(p, tmp)
with open(f'{tmp}/sl.txt', 'w') as f:
    for a, h in itertools.permutations(teams, 2): f.write(f'{a}|{h}|0|0|50|0|D|-\n')
subprocess.run([sys.executable, 'cfb_weekly.py', tmp], cwd=tmp, check=True, stdout=subprocess.DEVNULL,
               env={**os.environ, 'CFB_IGNORE_NEUTRAL': '1'})  # both directions of every pair, home edge included; neutral worked out below
ln = pd.read_csv(f'{tmp}/cfb_lines.csv')
gt = pd.read_csv(f'{tmp}/cfb_grades.csv').set_index('team')
def margin(home, txt):  # "Team -3.5" / "Team +2" / "Team PK" -> home margin
    m = re.match(r'^(.*) ([+-]?[\d.]+|PK)$', txt); t, v = m.group(1), m.group(2)
    v = 0.0 if v == 'PK' else float(v)
    return -v if t == home else v
H = {}; T = {}
for r in ln.itertuples():
    H[(r.home, r.away)] = margin(r.home, r.model_spread); T[tuple(sorted((r.home, r.away)))] = float(r.model_total)
E = gt.home_edge.to_dict()
# matrices indexed by `teams` (row = team A, column = team B; diagonal null): home[i][j] = A's margin hosting B,
# neutral[i][j] = A's margin at a neutral site, total[i][j] = the model total
r1 = lambda v: None if v is None else round(v, 1)
out = {'updated': datetime.date.today().isoformat(), 'source': 'CFB weekly model (cfb_weekly.py) rerun on every contender pair', 'teams': teams,
       'home': [[r1(H.get((a, b))) if a != b else None for b in teams] for a in teams],
       'neutral': [[r1((H[(a, b)] - H[(b, a)] - E[a] + E[b]) / 2) if a != b else None for b in teams] for a in teams],
       'total': [[r1(T.get(tuple(sorted((a, b))))) if a != b else None for b in teams] for a in teams], 'market': {}}
wl = pd.read_csv(f'{W}/cfb_lines.csv')
for r in wl.itertuples():
    out['market'][f'{r.home}|{r.away}'] = {'away': r.away, 'home': r.home, 'spread': r.spread, 'total': float(r.total), 'model_spread': r.model_spread, 'model_total': float(r.model_total)}
json.dump(out, open(OUT, 'w'), separators=(',', ':'))
open(OUT, 'a').write('\n')
shutil.rmtree(tmp, ignore_errors=True)
print(f'{len(teams)} teams, {len(teams)*(len(teams)-1)} directed pairs, {len(out["market"])} listed games ->', OUT)
