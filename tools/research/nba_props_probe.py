"""One-off probe for the NBA props backtest (Aidan, Dec 20 2026): saves one day of Action Network's public NBA picks feed and one
ESPN box score, so the backtest script can be written against the real field names. Read-only public data."""
import json, sys, urllib.request
def get(u):
    r = urllib.request.Request(u, headers={'User-Agent': 'Mozilla/5.0 (nba-props-bt)', 'Accept': 'application/json'})
    with urllib.request.urlopen(r, timeout=60) as f: return json.load(f)
out = sys.argv[1]
an = get('https://api.actionnetwork.com/web/v2/scoreboard/picks/nba?date=20251210')
json.dump(an, open(out + '/an_20251210.json', 'w'))
sb = get('https://site.api.espn.com/apis/site/v2/sports/basketball/nba/scoreboard?dates=20251210')
json.dump(sb, open(out + '/espn_sb.json', 'w'))
eid = sb['events'][0]['id']
json.dump(get(f'https://site.api.espn.com/apis/site/v2/sports/basketball/nba/summary?event={eid}'), open(out + '/espn_summary.json', 'w'))
print('ok')
