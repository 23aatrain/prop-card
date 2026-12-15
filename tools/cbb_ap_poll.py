"""AP Top 25 for CBB Team Grades (Aidan, Dec 14 2026: "If a team made the AP poll mention it").
Reads ESPN's rankings feed and writes {team name as on the grades page: [rank, last week's rank or null]}. Teams are matched by
ESPN team id (the logo file names in cbb-data/logos.json). Any problem exits with an error and leaves the last good file alone.
Usage: python3 cbb_ap_poll.py <logos.json> <out.json>"""
import json, sys, urllib.request

LOGOS, OUT = sys.argv[1:3]
URL = 'https://site.api.espn.com/apis/site/v2/sports/basketball/mens-college-basketball/rankings'
feed = json.load(urllib.request.urlopen(urllib.request.Request(URL, headers={'User-Agent': 'Mozilla/5.0'}), timeout=30))
name = {f.split('.')[0]: t for t, f in json.load(open(LOGOS, encoding='utf-8')).items()}
poll = next((p for p in feed.get('rankings', []) if p.get('type') == 'ap' or p.get('name', '').startswith('AP')), None)
if not poll: sys.exit('no AP poll in the feed')
ranks = [r for r in poll.get('ranks', []) if 1 <= r.get('current', 0) <= 25]
missing = [r['team'].get('location') for r in ranks if str(r['team']['id']) not in name]
if missing: print('::warning::AP teams not on the grades page:', missing)
if not 20 <= len(ranks) <= 30: sys.exit(f'expected about 25 ranked teams, got {len(ranks)}')
out = {'week': (poll.get('occurrence') or {}).get('displayValue', ''), 'date': (poll.get('date') or '')[:10],
       'd': {name[str(r['team']['id'])]: [r['current'], r.get('previous') or None] for r in ranks if str(r['team']['id']) in name}}
json.dump(out, open(OUT, 'w', encoding='utf-8'), ensure_ascii=False, separators=(',', ':'))
print(out)
