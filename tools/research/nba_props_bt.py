"""NBA props backtest data (Aidan, Dec 20 2026: "backtest how our NBA props would've done", then a paper-only restart set up like NFL).
Collects, from public read-only feeds:
  picks.csv.gz  every pre-game Action Network NBA player-prop pick, 2023-24 season on (analyst, game, play, prop type, side, line,
                odds, posted time, tip time, Action Network's result)
  box.csv.gz    every NBA player box score from ESPN for the same dates (minutes, pts, reb, ast, 3pm, stl, blk, tov)
The analysis runs elsewhere on these two files.  usage: python3 tools/research/nba_props_bt.py OUTDIR"""
import csv, gzip, json, sys, time, urllib.request, concurrent.futures as cf
from datetime import date, timedelta, datetime, timezone

OUT = sys.argv[1]
AN = 'https://api.actionnetwork.com/web/v2/scoreboard/picks/nba?date={d}'
SB = 'https://site.api.espn.com/apis/site/v2/sports/basketball/nba/scoreboard?dates={d}&limit=50'
SUM = 'https://site.api.espn.com/apis/site/v2/sports/basketball/nba/summary?event={e}'


def get(u):
    for a in range(5):
        try:
            r = urllib.request.Request(u, headers={'User-Agent': 'Mozilla/5.0 (nba-props-bt)', 'Accept': 'application/json'})
            with urllib.request.urlopen(r, timeout=60) as f: return json.load(f)
        except Exception:
            if a == 4: return None
            time.sleep(2 + 3 * a)


today = datetime.now(timezone.utc).date()
days, d = [], date(2023, 10, 20)
while d < today:
    if d.month not in (7, 8, 9) and not (d.month == 10 and d.day < 15): days.append(d)
    d += timedelta(days=1)

# ---- Action Network prop picks
PC = ['id', 'user', 'expert', 'game_id', 'away', 'home', 'starts', 'created', 'play', 'ptype', 'side', 'line', 'odds', 'result', 'actual', 'units_net']
seen, rows, miss = set(), [], 0
with cf.ThreadPoolExecutor(6) as ex:
    boards = list(ex.map(lambda x: get(AN.format(d=x.strftime('%Y%m%d'))), days))
for day, b in zip(days, boards):
    if b is None: miss += 1; continue
    for g in b.get('games') or []:
        T = {t['id']: t.get('full_name') for t in g.get('teams') or []}
        for e in g.get('experts') or []:
            for p in e.get('picks') or []:
                if p.get('id') in seen or p.get('type') != 'custom' or p.get('is_live'): continue
                if (p.get('period') or 'game') not in ('game', 'competition'): continue
                if not str(p.get('custom_pick_type') or '').startswith('core_bet_type'): continue
                seen.add(p['id'])
                opt = (p.get('custom_pick_rules') or {}).get('options', {}).get(str((p.get('meta') or {}).get('option_type_id')), {})
                rows.append(dict(id=p['id'], user=(e.get('username') or '').lower(), expert=(e.get('name') or '').strip(), game_id=p.get('game_id'),
                                 away=T.get(g.get('away_team_id')), home=T.get(g.get('home_team_id')), starts=p.get('starts_at') or g.get('start_time'),
                                 created=p.get('created_at'), play=p.get('play'), ptype=p.get('custom_pick_type'), side=opt.get('option_type', ''),
                                 line=p.get('value'), odds=p.get('odds'), result=p.get('result'), actual=p.get('actual_value'), units_net=p.get('units_net')))
with gzip.open(f'{OUT}/picks.csv.gz', 'wt', newline='') as f:
    w = csv.DictWriter(f, fieldnames=PC); w.writeheader(); w.writerows(rows)
print('AN prop picks', len(rows), 'days missed', miss, flush=True)

# ---- ESPN box scores
with cf.ThreadPoolExecutor(8) as ex:
    sbs = list(ex.map(lambda x: get(SB.format(d=x.strftime('%Y%m%d'))), days))
ev = []
for day, s in zip(days, sbs):
    for e in (s or {}).get('events') or []:
        if ((e.get('status') or {}).get('type') or {}).get('completed'): ev.append((day, e['id'], e.get('date')))
print('ESPN games', len(ev), flush=True)
BC = ['date', 'start', 'event', 'team', 'opp', 'home', 'name', 'starter', 'min', 'pts', 'reb', 'ast', 'fg3', 'stl', 'blk', 'tov']
def box(x):
    day, eid, start = x
    s = get(SUM.format(e=eid))
    if not s: return []
    P = (s.get('boxscore') or {}).get('players') or []
    comp = ((s.get('header') or {}).get('competitions') or [{}])[0].get('competitors') or []
    side = {c.get('team', {}).get('displayName'): c.get('homeAway') for c in comp}
    names = [p.get('team', {}).get('displayName') for p in P]
    out = []
    for i, p in enumerate(P):
        team = names[i]; opp = names[1 - i] if len(names) == 2 else ''
        for st in p.get('statistics') or []:
            keys = st.get('keys') or []
            for a in st.get('athletes') or []:
                v = dict(zip(keys, a.get('stats') or []))
                if a.get('didNotPlay') or not v: continue
                try: mn = float(v.get('minutes') or 0)
                except ValueError: mn = 0
                if mn <= 0: continue
                f3 = str(v.get('threePointFieldGoalsMade-threePointFieldGoalsAttempted', '0-0')).split('-')[0]
                out.append(dict(date=day.isoformat(), start=start, event=eid, team=team, opp=opp, home=int(side.get(team) == 'home'),
                                name=a['athlete'].get('displayName'), starter=int(bool(a.get('starter'))), min=mn, pts=v.get('points'),
                                reb=v.get('rebounds'), ast=v.get('assists'), fg3=f3, stl=v.get('steals'), blk=v.get('blocks'), tov=v.get('turnovers')))
    return out
with cf.ThreadPoolExecutor(8) as ex:
    allb = list(ex.map(box, ev))
bad = sum(not b for b in allb)
with gzip.open(f'{OUT}/box.csv.gz', 'wt', newline='') as f:
    w = csv.DictWriter(f, fieldnames=BC); w.writeheader()
    for b in allb: w.writerows(b)
print('box rows', sum(map(len, allb)), 'games with no box', bad, flush=True)
