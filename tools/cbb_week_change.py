"""CBB grade change over the last week, for the "Wk chg" column on CBB Team Grades (Aidan, Dec 10 2026: main table uses only
#, Team, Conf, Rec, Grade, Wk chg, same order as CFB Team Grades).
Compares the grades at the latest AP poll Monday (noon ET) with the Monday before, from git history (the workflow checks out enough of it).
Usage: python3 cbb_week_change.py <cbb-grades.html> <out.json>"""
import json, re, subprocess, sys
from datetime import datetime, timedelta, timezone

PAGE, OUT = sys.argv[1:3]
ET = timezone(timedelta(hours=-5))
grab = lambda h: {x['t']: x['g'] for x in json.loads(re.search(r"const D=(\{.*?\});\nconst esc", h, re.S).group(1))['g']}
# AP poll weeks (Aidan, Dec 10 2026: "do it by when the AP poll comes out"): the AP men's poll comes out Mondays, so Wk chg is the
# grade move from one poll Monday to the next (grades as of noon ET each Monday, after the morning run), fixed all week like the
# poll's own movement, and it rolls over every Monday at noon.
now_et = datetime.now(ET)
m1 = (now_et - timedelta(days=now_et.weekday())).replace(hour=12, minute=0, second=0, microsecond=0)
if m1 > now_et: m1 -= timedelta(days=7)
m0 = m1 - timedelta(days=7)
def at(ts):
    sha = subprocess.run(['git', 'rev-list', '-1', f'--before={ts.isoformat()}', 'HEAD', '--', PAGE], capture_output=True, text=True).stdout.strip()
    return grab(subprocess.run(['git', 'show', f'{sha}:{PAGE}'], capture_output=True, text=True).stdout) if sha else None
new_g, old_g = at(m1), at(m0)
out = {'updated': now_et.strftime('%a %b %-d, %-I:%M %p ET'), 'since': m0.strftime('%Y-%m-%d'), 'to': m1.strftime('%Y-%m-%d'), 'd': {}}
if new_g and old_g:
    out['d'] = {t: round(g - old_g[t], 1) for t, g in new_g.items() if t in old_g}
json.dump(out, open(OUT, 'w', encoding='utf-8'), separators=(',', ':'))
print(f"{len(out['d'])} week changes {out['since']} -> {out['to']} -> {OUT}")
