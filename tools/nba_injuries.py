"""ESPN NBA injury report -> nba-data/injuries/latest.json, plus one copy per day (nba-data/injuries/YYYY-MM-DD.json) so injury-aware
lines can be backtested later (Aidan, Dec 14 2026).

Usage: python3 tools/nba_injuries.py RAW.json OUTDIR
RAW.json = https://site.api.espn.com/apis/site/v2/sports/basketball/nba/injuries (free, no key), downloaded by the workflow.
"""
import sys, os, json, re, datetime as dt
sys.path.insert(0, os.path.dirname(__file__))
from nba_2k import TEAM

RAW, OUT = sys.argv[1:3]
d = json.load(open(RAW))
rows = []


def aid(a):
    if a.get('id'): return str(a['id'])
    for l in a.get('links') or []:
        m = re.search(r'/id/(\d+)', l.get('href', ''))
        if m: return m.group(1)
    m = re.search(r'a:(\d+)', a.get('uid', '') or '')
    return m.group(1) if m else ''


for tm in d.get('injuries', []):
    tname = tm.get('displayName', '')
    for x in tm.get('injuries', []):
        a = x.get('athlete') or {}
        det = x.get('details') or {}
        team = TEAM.get(tname) or (a.get('team') or {}).get('abbreviation', '')
        rows.append(dict(team=team, id=aid(a), name=a.get('displayName', ''), status=x.get('status', ''),
                         fs=((det.get('fantasyStatus') or {}).get('description', '') if isinstance(det.get('fantasyStatus'), dict) else ''),
                         date=(x.get('date') or '')[:10], ret=(det.get('returnDate') or '')[:10],
                         what=' '.join(str(det.get(k, '')) for k in ('side', 'location', 'type') if det.get(k)).strip(),
                         note=(x.get('shortComment') or '')[:400]))
now = dt.datetime.now(dt.timezone(dt.timedelta(hours=-5)))
out = dict(updated=now.strftime('%a %b %-d, %-I:%M %p ET'), n=len(rows), rows=rows)
os.makedirs(OUT, exist_ok=True)
json.dump(out, open(f'{OUT}/latest.json', 'w'), separators=(',', ':'))
json.dump(out, open(f'{OUT}/{now:%Y-%m-%d}.json', 'w'), separators=(',', ':'))
print(f'NBA injuries: {len(rows)} players listed -> {OUT}')
