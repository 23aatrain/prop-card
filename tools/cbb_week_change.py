"""CBB grade change over the last week, for the "Wk chg" column on CBB Team Grades (Aidan, Dec 10 2026: main table uses only
#, Team, Conf, Rec, Grade, Wk chg, same order as CFB Team Grades).
Compares today's grades in cbb-grades.html with the version committed 7 days ago (git history; the workflow checks out enough of it).
Usage: python3 cbb_week_change.py <cbb-grades.html> <out.json>"""
import json, re, subprocess, sys
from datetime import datetime, timedelta, timezone

PAGE, OUT = sys.argv[1:3]
ET = timezone(timedelta(hours=-5))
grab = lambda h: {x['t']: x['g'] for x in json.loads(re.search(r"const D=(\{.*?\});\nconst esc", h, re.S).group(1))['g']}
now = grab(open(PAGE, encoding='utf-8').read())
since = (datetime.now(ET) - timedelta(days=7)).strftime('%Y-%m-%d 12:00 -0500')
sha = subprocess.run(['git', 'rev-list', '-1', f'--before={since}', 'HEAD', '--', PAGE], capture_output=True, text=True).stdout.strip()
out = {'updated': datetime.now(ET).strftime('%a %b %-d, %-I:%M %p ET'), 'd': {}}
if sha:
    when = subprocess.run(['git', 'show', '-s', '--format=%cI', sha], capture_output=True, text=True).stdout.strip()
    old = grab(subprocess.run(['git', 'show', f'{sha}:{PAGE}'], capture_output=True, text=True).stdout)
    out['since'] = when[:10]
    out['d'] = {t: round(g - old[t], 1) for t, g in now.items() if t in old}
json.dump(out, open(OUT, 'w', encoding='utf-8'), separators=(',', ':'))
print(f"{len(out['d'])} week changes since {out.get('since')} -> {OUT}")
