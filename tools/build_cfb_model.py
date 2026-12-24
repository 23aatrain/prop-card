"""Rebuild cfb_model.json (read by lines.html, the Line Shop) from a CFB Team Grades model run.

Usage: python3 -I tools/build_cfb_model.py WORKDIR cfb_model.json [--tuesday]

WORKDIR is the folder the weekly model ran in (holds cfb_lines.csv, cfb_bets.csv,
cfb_totals.csv and sl.txt). With --tuesday, this run's market lines become the
reference lines (tue_home, tue_total; since Dec 4 2026 the Sunday run sets them, as the
official line); otherwise the reference lines already in cfb_model.json are kept, game by
game, and a game that has none yet gets this run's line.
"""
import json, sys, datetime
import pandas as pd

D, OUT = sys.argv[1], sys.argv[2]
TUE = '--tuesday' in sys.argv[3:]

try:
    old = json.load(open(OUT))
except FileNotFoundError:
    old = {'games': []}
O = {(g['away'], g['home']): g for g in old.get('games', [])}

L = pd.read_csv(f'{D}/cfb_lines.csv')
B = pd.read_csv(f'{D}/cfb_bets.csv').set_index('matchup')
T = pd.read_csv(f'{D}/cfb_totals.csv').set_index('matchup')
S = pd.read_csv(f'{D}/sl.txt', sep='|', names=['away', 'home', 'pa', 'ph', 'ou', 'hl', 'slg', 'slpick']).set_index(['away', 'home'])


def home_val(s, home):
    """'Michigan +3.5' -> 3.5 (home spread, negative = home favored)."""
    r = str(s)[len(home):].strip()
    return 0.0 if r == 'PK' else float(r)


def num(x):
    try:
        v = float(x)
        return None if v != v else v
    except (TypeError, ValueError):
        return None


# Dec 18 2026 (Aidan): every game carries its site (venue, city, event) and whether the listed home team gets its home
# edge, shown on the Line Shop and This week game cards. Venue and neutral flag come from this run's schedule
# (sched_YEAR.csv, CFBD/cfbfastR: venue, neutral_site, notes); cities and hand-checked games from cfb-data/sites.json
# (a game listed there wins over the schedule); a game with neither keeps its old site. Home edge points from cfb-data/grades.csv.
import os, glob
REPO = os.path.dirname(os.path.abspath(OUT))
try:
    SITES = json.load(open(f'{REPO}/cfb-data/sites.json'))
except FileNotFoundError:
    SITES = {'venues': {}, 'games': {}}
try:
    HE = pd.read_csv(f'{REPO}/cfb-data/grades.csv').set_index('team').home_edge.to_dict()
except Exception:
    HE = {}
# Dec 23 2026 (Aidan): neutral-site games give the closer team a distance edge (tools/cfb_travel.py), added to model_home here,
# from this run's raw line, so it is counted once. site gets near_team / near_pts / near_mi / far_mi.
sys.path.insert(0, os.path.join(REPO, 'tools'))
import cfb_travel
SCHED = {}
for f in sorted(glob.glob(f'{D}/sched_*.csv'))[-1:]:
    sc = pd.read_csv(f, low_memory=False)
    hcol = 'home_team' if 'home_team' in sc.columns else None
    if hcol and 'away_team' in sc.columns:
        sc = sc[sc.completed != True] if 'completed' in sc.columns else sc
        for x in sc.itertuples():
            SCHED[(x.away_team, x.home_team)] = dict(venue=str(getattr(x, 'venue', '') or '').replace('nan', ''),
                                                    neutral=bool(getattr(x, 'neutral_site', False) == True),
                                                    event=str(getattr(x, 'notes', '') or '').replace('nan', ''))


def site_for(away, home, old_site):
    s = SITES.get('games', {}).get(f'{away}|{home}') or SCHED.get((away, home))
    if not s:      # keep the old site, minus its distance edge (cfb_travel.apply adds it again)
        return {k: v for k, v in old_site.items() if not k.startswith(('near_', 'far_'))} if old_site else old_site
    venue = s.get('venue', '')
    neutral = bool(s.get('neutral'))
    he = None if neutral else HE.get(home)
    return dict(venue=venue, city=s.get('city') or SITES.get('venues', {}).get(venue, ''), event=s.get('event', ''),
                neutral=neutral, edge_team=None if neutral else home,
                edge_pts=None if he is None or he != he else round(float(he), 1))


games = []
for r in L.itertuples():
    k = (r.away, r.home)
    o = O.get(k, {})
    s = S.loc[k] if k in S.index else None
    wx = T.loc[r.matchup, 'weather'] if r.matchup in T.index else ''
    wx = '' if wx != wx else str(wx)
    games.append(dict(
        away=r.away, home=r.home,
        grade=B.loc[r.matchup, 'grade'] if r.matchup in B.index else None,
        # Dec 4 2026: bet rules from tools/cfb_post.py (bowl and CFP games are information only): the pages
        # cap the live grade at `cap` and show `rule`
        cap='C' if r.matchup in B.index and 'rule' in B.columns and isinstance(B.loc[r.matchup, 'rule'], str) and B.loc[r.matchup, 'rule'] else None,
        rule=(B.loc[r.matchup, 'rule'] if r.matchup in B.index and 'rule' in B.columns and isinstance(B.loc[r.matchup, 'rule'], str) else '') or '',
        model_home=home_val(r.model_spread, r.home),
        sl_home=round(-(float(s.ph) - float(s.pa)), 1) if s is not None else None,
        tue_home=home_val(r.spread, r.home) if TUE or o.get('tue_home') is None else o.get('tue_home'),
        model_total=num(r.model_total),
        sl_total=float(s.pa) + float(s.ph) if s is not None else None,
        tue_total=num(r.total) if TUE or o.get('tue_total') is None else o.get('tue_total'),
        total_grade=T.loc[r.matchup, 'grade'] if r.matchup in T.index else None,
        weather=wx or o.get('weather', '') or '',
        proj_away=num(getattr(r, 'proj_away', None)),
        proj_home=num(getattr(r, 'proj_home', None)),
        # Dec 7 2026: teams whose QB-out adjustment (qb_out.txt, 4 pts) is already in model_home, so the Line Shop's opt-out
        # adjustment (cfb-optout-data state.json) doesn't count the same QB twice
        qb_out=[x.split(':')[0].strip() for x in str(B.loc[r.matchup, 'qb_note']).split(';') if ':' in x]
               if r.matchup in B.index and 'qb_note' in B.columns and isinstance(B.loc[r.matchup, 'qb_note'], str) else [],
        site=site_for(r.away, r.home, o.get('site')),
    ))
    cfb_travel.apply(games[-1])

today = datetime.date.today().isoformat()
args = sys.argv[3:]
week = int(args[args.index('--week') + 1]) if '--week' in args else old.get('week')
out = {
    'source': f'CFB Team Grades (https://claude.ai/artifact/SzBTNvffYWB7d22EaNiCXX), {"Tuesday" if TUE else "update"} run of {today}',
    'week': week,
    'updated': today,
    'games': games,
}
# Dec 21 2026: missing SportsLine numbers came through as NaN, which is not valid JSON and broke the Line Shop's CFB
# model and matchup cards; write them as null instead, and refuse any other NaN/inf
import math
def _clean(v):
    if isinstance(v, float) and (math.isnan(v) or math.isinf(v)): return None
    if isinstance(v, dict): return {k: _clean(x) for k, x in v.items()}
    if isinstance(v, (list, tuple)): return [_clean(x) for x in v]
    return v
json.dump(_clean(out), open(OUT, 'w'), indent=1, ensure_ascii=False, allow_nan=False)
print(len(games), 'games written;', sum(g['tue_home'] is None for g in games), 'without a Tuesday line')
