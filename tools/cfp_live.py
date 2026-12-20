"""Finished CFP games from ESPN's scoreboard -> cfb-data/cfp_results.json (read by tools/cfp_sim.py).

Usage: python3 -I tools/cfp_live.py SCHEDULE.csv tools/cfp_state.json cfb-data/cfp_results.json
Run by .github/workflows/cfp-sim.yml every 15 minutes (Dec 20 2026, Aidan: "update the CFB Sim now and after each game").
ESPN team ids are the same as the cfbfastR schedule's home_id/away_id, so teams are matched by id (name as a fallback).
Prints changed=true when a game has gone final since the last saved file (the workflow then reruns the sim); if ESPN
can't be reached it keeps the old file and the schedule's own finals still count in the sim.
"""
import sys, json, urllib.request
import pandas as pd

SPATH, STATE, OUT = sys.argv[1:4]
st = json.load(open(STATE)); BT = set(st.get('bracket') or [])
s = pd.read_csv(SPATH, low_memory=False)
ID = {}
for r in s.itertuples():
    ID[str(r.home_id)] = r.home_team; ID[str(r.away_id)] = r.away_team
try: old = json.load(open(OUT))
except Exception: old = {'games': []}
URL = 'https://site.api.espn.com/apis/site/v2/sports/football/college-football/scoreboard?dates={}&groups=80&limit=300'
import datetime
_now = datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(hours=5)   # ET day; yesterday too, for late finals
DAYS = [(_now - datetime.timedelta(days=d)).strftime('%Y%m%d') for d in (1, 0)]
games = []
try:
    ev = []
    for d in DAYS:
        req = urllib.request.Request(URL.format(d), headers={'User-Agent': 'Mozilla/5.0'})
        ev += json.load(urllib.request.urlopen(req, timeout=30)).get('events', [])
    for e in ev:
        c = e['competitions'][0]; tm = {}
        for x in c['competitors']:
            t = x['team']; name = ID.get(str(t.get('id'))) or t.get('location')
            tm[x['homeAway']] = (name, x.get('score'))
        if 'home' not in tm or 'away' not in tm or tm['home'][0] not in BT or tm['away'][0] not in BT: continue
        stt = c.get('status', e.get('status', {})).get('type', {})
        games.append({'home': tm['home'][0], 'away': tm['away'][0], 'home_points': tm['home'][1], 'away_points': tm['away'][1],
                      'final': bool(stt.get('completed')), 'status': stt.get('shortDetail', ''), 'start': e.get('date')})
except Exception as ex:
    print('ESPN scoreboard not reached:', ex); games = []
# keep earlier days' games already saved
for g in old.get('games', []):
    if not any({x['home'], x['away']} == {g['home'], g['away']} for x in games): games.append(g)
# schedule finals count as finals too, so a slow ESPN feed never hides one
for r in s[(s.season_type == 'postseason') & (s.completed == True)].itertuples():
    if r.home_team in BT and r.away_team in BT and not any({g['home'], g['away']} == {r.home_team, r.away_team} and g['final'] for g in games):
        games = [g for g in games if {g['home'], g['away']} != {r.home_team, r.away_team}]
        games.append({'home': r.home_team, 'away': r.away_team, 'home_points': int(r.home_points), 'away_points': int(r.away_points),
                      'final': True, 'status': 'Final', 'start': r.start_date})
games.sort(key=lambda g: str(g.get('start')))
key = lambda gs: sorted((g['home'], g['away'], str(g['home_points']), str(g['away_points'])) for g in gs if g.get('final'))
changed = key(games) != key(old.get('games', []))
json.dump({'_about': 'CFP games from ESPN (finals lock in on the CFP Simulator). Written by tools/cfp_live.py.', 'games': games}, open(OUT, 'w'), indent=1)
print('finals:', [f"{g['away']} {g['away_points']} at {g['home']} {g['home_points']}" for g in games if g['final']])
print(f'changed={"true" if changed else "false"}')
