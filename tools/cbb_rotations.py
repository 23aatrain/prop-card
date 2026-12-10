"""CBB starting rotations and best player (Aidan, Dec 10 2026: "add each team's starting rotation and their best player").

Writes cbb-data/rotations.json for the team profiles on cbb-grades.html, from ESPN player box scores (hoopR player_box):
  - starting five = the five who started the team's most recent game (with their season starts);
  - bench rotation = the other players averaging 10+ minutes (up to five, most minutes first);
  - a regular (10+ minutes a game) who sat out the last game is flagged "out last game";
  - best player = highest average Game Score (Hollinger: PTS + .4 FGM - .7 FGA - .4 missed FT + .7 ORB + .3 DRB + STL
    + .7 AST + .7 BLK - .4 PF - TOV) among players who played at least half the team's games.
Headshots are headshots/cbb/<ESPN player id>.jpg (from Aidan's ESPN headshot pack, Dec 10 2026); class year from
cbb-data/players.json. Usage: python3 cbb_rotations.py <cbb-grades.html> <player_box_YYYY.parquet> <out.json>"""
import json, os, re, sys
from datetime import datetime, timedelta, timezone
import pandas as pd

GRADES, BOX, OUT = sys.argv[1:4]
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ET = timezone(timedelta(hours=-5))
now = datetime.now(ET)

h = open(GRADES, encoding='utf-8').read()
D = json.loads(re.search(r"const D=(\{.*?\});\nconst esc", h, re.S).group(1))
TEAMS = {x['t'] for x in D['g']}
try: CLS = json.load(open(os.path.join(ROOT, 'cbb-data', 'players.json'), encoding='utf-8'))
except Exception: CLS = {}
HS = os.path.join(ROOT, 'headshots', 'cbb')
have = set(f[:-4] for f in os.listdir(HS)) if os.path.isdir(HS) else set()

p = pd.read_parquet(BOX)
p = p[p.season_type.isin([2, 3]) & p.team_location.isin(TEAMS)].copy()
num = ['minutes', 'field_goals_made', 'field_goals_attempted', 'three_point_field_goals_made', 'three_point_field_goals_attempted',
       'free_throws_made', 'free_throws_attempted', 'offensive_rebounds', 'defensive_rebounds', 'rebounds', 'assists', 'steals',
       'blocks', 'turnovers', 'fouls', 'points']
for c in num: p[c] = pd.to_numeric(p[c], errors='coerce')
p['dnp'] = p.did_not_play.fillna(False).astype(bool) | p.minutes.fillna(0).le(0)
p['starter'] = p.starter.fillna(False).astype(bool)
played = p[~p.dnp].copy()
for c in num: played[c] = played[c].fillna(0.0)
played['gs'] = (played.points + 0.4 * played.field_goals_made - 0.7 * played.field_goals_attempted
                - 0.4 * (played.free_throws_attempted - played.free_throws_made) + 0.7 * played.offensive_rebounds
                + 0.3 * played.defensive_rebounds + played.steals + 0.7 * played.assists + 0.7 * played.blocks
                - 0.4 * played.fouls - played.turnovers)

r1 = lambda v: round(float(v), 1)
pct = lambda m, a: None if a <= 0 else round(float(m / a), 3)
out = {'updated': now.strftime('%a %b %-d, %-I:%M %p ET'), 'date': now.strftime('%Y-%m-%d'), 'teams': {}}
for t, g in p.groupby('team_location'):
    games = g.drop_duplicates('game_id')[['game_id', 'game_date']].sort_values('game_date')
    ng = len(games)
    if not ng: continue
    last_id = games.game_id.iloc[-1]
    last = g[g.game_id == last_id]
    pl = played[played.team_location == t]
    stats = {}
    for aid, x in pl.groupby('athlete_id'):
        n = len(x); s = x[num].sum()
        info = g[g.athlete_id == aid].iloc[-1]
        k = str(int(aid))
        stats[aid] = {
            'id': k, 'n': str(info.athlete_display_name), 'pos': str(info.athlete_position_abbreviation or ''),
            'j': '' if pd.isna(info.athlete_jersey) else str(info.athlete_jersey), 'cl': CLS.get(k, ''),
            'img': k in have, 'gp': n, 'gs_n': int(x.starter.sum()), 'mpg': r1(s.minutes / n), 'ppg': r1(s.points / n),
            'rpg': r1(s.rebounds / n), 'apg': r1(s.assists / n), 'spg': r1(s.steals / n), 'bpg': r1(s.blocks / n),
            'fg': pct(s.field_goals_made, s.field_goals_attempted),
            'fg3': pct(s.three_point_field_goals_made, s.three_point_field_goals_attempted),
            'ft': pct(s.free_throws_made, s.free_throws_attempted), 'gsc': r1(x.gs.mean()),
            'lastg': bool(((last.athlete_id == aid) & ~last.dnp).any()),
        }
    if not stats: continue
    starters = [a for a in last[last.starter & ~last.dnp].athlete_id if a in stats]
    if len(starters) < 5:   # box score without starter flags: the five with the most starts, then minutes
        starters = sorted(stats, key=lambda a: (-stats[a]['gs_n'], -stats[a]['mpg']))[:5]
    pos_order = {'G': 0, 'F': 1, 'C': 2}
    starters = sorted(starters, key=lambda a: (pos_order.get(stats[a]['pos'], 1), -stats[a]['mpg']))
    bench = sorted((a for a in stats if a not in starters and stats[a]['mpg'] >= 10 and stats[a]['gp'] >= 2),
                   key=lambda a: -stats[a]['mpg'])[:5]
    elig = [a for a in stats if stats[a]['gp'] >= max(1, ng / 2)] or list(stats)
    best = max(elig, key=lambda a: (stats[a]['gsc'], stats[a]['ppg']))
    # regulars who sat out the last game (not already listed)
    out_last = sorted((a for a in stats if not stats[a]['lastg'] and stats[a]['mpg'] >= 10 and a not in starters and a not in bench),
                      key=lambda a: -stats[a]['mpg'])
    row = lambda a: {k: v for k, v in stats[a].items() if v not in (None, '')}
    out['teams'][t] = {'gp': ng, 'last': str(games.game_date.iloc[-1]), 'start': [row(a) for a in starters],
                       'bench': [row(a) for a in bench + out_last], 'best': stats[best]['id']}

json.dump(out, open(OUT, 'w', encoding='utf-8'), separators=(',', ':'), ensure_ascii=False)
print(f'{len(out["teams"])} team rotations -> {OUT}')
