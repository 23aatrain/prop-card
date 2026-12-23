"""Paper tracker for first-half unders in bowl games and the CFP (Aidan, Dec 4 2026: track, no bets).

Usage:
  python3 -I tools/cfb_paper_1h.py log   cfb-data/paper_1h.json lines.json
  python3 -I tools/cfb_paper_1h.py grade cfb-data/paper_1h.json scores.json

lines.json: [{"date": "YYYY-MM-DD" (ET), "away", "home", "kickoff": ISO time, "open_1h", "line_1h", "line_fg", "source"}]
  One entry per bowl or CFP game, read from a public odds page. `log` keeps one row per game: open_1h from the first
  sighting, line_1h / line_fg updated on every run until kickoff (the last pre-kickoff number stands as the close).
scores.json: [{"date", "away", "home", "away_1h", "home_1h", "half_over": true}] first-half points from a scoreboard;
  `grade` sets h1 and result (Under / Over / Push vs line_1h) as soon as the first half is over (Aidan, Dec 19 2026: grade at
  halftime). "half_over" is true at halftime, in the 2nd half or at the final; "final": true still counts.
The paper bet is always the first-half Under at the logged closing number, to win 1 unit at -110 (Aidan, Dec 22 2026). Nothing here is a bet.
"""
import sys, json, os, datetime

cmd, path, src = sys.argv[1:4]
db = json.load(open(path)) if os.path.exists(path) else {'note': 'Paper only: first-half unders in bowls and the CFP, closing 1H total, to win 1u at -110. Not bets.', 'games': []}
key = lambda g: (g['date'], g['away'], g['home'])
idx = {key(g): g for g in db['games']}
now = datetime.datetime.now(datetime.timezone.utc)
for r in json.load(open(src)):
    k = key(r)
    if cmd == 'log':
        if r.get('line_1h') in (None, ''): continue
        g = idx.get(k)
        if g is None:
            g = idx[k] = dict(date=r['date'], away=r['away'], home=r['home'], kickoff=r.get('kickoff', ''), open_1h=r.get('open_1h') or r['line_1h'], line_1h=None, line_fg=None, source=r.get('source', ''), h1=None, result=None)
            db['games'].append(g)
        ko = g.get('kickoff') or r.get('kickoff')
        if ko and datetime.datetime.fromisoformat(ko.replace('Z', '+00:00')) <= now: continue   # started: keep the last pre-kickoff number
        g['line_1h'], g['line_fg'], g['updated'] = r['line_1h'], r.get('line_fg'), now.isoformat(timespec='minutes')
    elif cmd == 'grade':
        g = idx.get(k)
        if g is None or g.get('result') or not (r.get('half_over') or r.get('final')) or g.get('line_1h') is None: continue
        h1 = r['away_1h'] + r['home_1h']; g['h1'] = h1
        g['result'] = 'Under' if h1 < g['line_1h'] else 'Over' if h1 > g['line_1h'] else 'Push'
done = [g for g in db['games'] if g.get('result')]
u = sum(g['result'] == 'Under' for g in done); o = sum(g['result'] == 'Over' for g in done)
db['record'] = dict(under=u, over=o, push=len(done) - u - o, units=round(u - 1.1 * o, 2), open=sum(1 for g in db['games'] if not g.get('result')))
json.dump(db, open(path, 'w'), indent=1)
print(json.dumps(db['record']))
