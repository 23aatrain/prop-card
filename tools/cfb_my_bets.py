"""Add graded bowl/CFP bets (week 16+) from the CFB Bet Card feed copy to cfb-data/my_bets.csv, which cfb-history.html and the
public home page's College football record read. (Aidan, Dec 26 2026: keep each sport's record current every morning.)
Usage: python3 -I tools/cfb_my_bets.py <cfb.csv feed copy> cfb-data/my_bets.csv
Rows already there are kept as they are (stakes too); only a changed result is updated. Safe to run again.
Prints the card record (baseline = weeks 1-15 season totals + every graded bowl/CFP row on the feed)."""
import csv, re, sys
BASE = {'w': 61, 'l': 61, 'p': 0, 'u': -10.97}      # season before the bowls (CFB Bets 2026, By week, weeks 1-15)
UNIT = 50.0
feed = [r for r in csv.DictReader(open(sys.argv[1], encoding='utf-8')) if r['bet'] and (r['week'] or '0').isdigit() and int(r['week']) >= 16]
rd = csv.DictReader(open(sys.argv[2], encoding='utf-8')); cols = rd.fieldnames; rows = list(rd)
have = {r['key']: r for r in rows}
slug = lambda s: re.sub(r'[^a-z0-9]+', '-', s.lower()).strip('-')
MON = 'Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec'.split()
def clock(k):
    try: m = round(float(k) * 1440)
    except ValueError: return k
    return f'{(m // 60) % 12 or 12}:{m % 60:02d} {"PM" if m >= 720 else "AM"}'
W = L = P = 0; U = 0.0; new = []; bad = []
for r in feed:
    res = r['result'].strip().title()
    if res not in ('Win', 'Loss', 'Push', 'Void'): continue
    m = re.search(r'risk ([\d.]+)u to win ([\d.]+)u', r['note'] or '')
    o = float(r['odds']) if r['odds'] else None
    if m: rk, tw = float(m[1]), float(m[2])
    elif o: rk, tw = (-o / 100, 1.0) if o < 0 else (1.0, o / 100)
    else: bad.append(r['bet']); continue
    pl = tw if res == 'Win' else -rk if res == 'Loss' else 0.0
    W += res == 'Win'; L += res == 'Loss'; P += res == 'Push'; U += pl
    key = f"feed-{r['date']}-{slug(r['bet'])}-{r['odds']}"
    if key in have:
        h = have[key]
        if h['result'] != res:
            h['result'] = res; h['pl'] = f"{float(h['to_win']) if res == 'Win' else -float(h['stake']) if res == 'Loss' else 0:g}"
        continue
    d = r['date']; when = f"{MON[int(d[4:6]) - 1]} {int(d[6:])} {clock(r['kickoff'])}".strip()
    bet = f"{r['bet']} ({r['matchup']})" if re.match(r'(1H |2H |1Q )?(Over|Under) ', r['bet']) else r['bet']   # a total needs its game
    new.append(dict(zip(cols, [key, r['week'], when, bet, r['type'], f'{rk * UNIT:g}', f'{tw * UNIT:g}', res, f'{pl * UNIT:g}', f"{r['book']} · {r['matchup']}".strip(' ·')])))
with open(sys.argv[2], 'w', newline='', encoding='utf-8') as f:
    w = csv.DictWriter(f, cols, lineterminator='\n'); w.writeheader(); w.writerows(new[::-1] + rows)
print(f'added {len(new)}; card record {BASE["w"] + W}-{BASE["l"] + L}-{BASE["p"] + P} {BASE["u"] + U:+.2f}u')
if bad: print('NO STAKE OR ODDS, skipped:', bad)
