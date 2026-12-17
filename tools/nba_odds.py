"""NBA sportsbook lines from ESPN's free odds feed (DraftKings first, else the first book listed), opening and closing numbers.

  python3 tools/nba_odds.py hist SCHEDULE.parquet OUT.csv     # every finished regular-season game (one-off, for the backtest)
  python3 tools/nba_odds.py add SCHEDULE.parquet OUT.csv      # daily: only finished games not in OUT.csv yet (NBA totals v2)
  python3 tools/nba_odds.py now SCHEDULE.parquet OUT.json     # games in the next 3 days: current lines for Potential bets

Spreads are from the home team's side (negative = home favored). Aidan, Dec 14 2026: "grade potential bets", "anything to check
over/unders", "show what the current bet is".
"""
import sys, os, json, csv, time, urllib.request, concurrent.futures as cf
import pandas as pd

URL = 'https://sports.core.api.espn.com/v2/sports/basketball/leagues/nba/events/{0}/competitions/{0}/odds'


def get(url, tries=3):
    for k in range(tries):
        try:
            req = urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0'})
            return json.load(urllib.request.urlopen(req, timeout=20))
        except Exception:
            time.sleep(1 + 2 * k)
    return None


def num(x):
    try: return float(str(x).replace('+', ''))
    except Exception: return None


def american(d, *path):
    for p in path:
        d = (d or {}).get(p)
    if isinstance(d, dict): d = d.get('american')
    return num(d)


def parse(gid, j):
    items = (j or {}).get('items') or []
    if not items: return None
    it = next((i for i in items if (i.get('provider') or {}).get('name') == 'DraftKings'), items[0])
    h, a = it.get('homeTeamOdds') or {}, it.get('awayTeamOdds') or {}
    return dict(gid=gid, book=(it.get('provider') or {}).get('name', ''),
                sp_open=american(h, 'open', 'pointSpread'), sp_close=american(h, 'close', 'pointSpread'), sp_now=num(it.get('spread')),
                sp_odds_h=american(h, 'close', 'spread'), sp_odds_a=american(a, 'close', 'spread'),
                tot_open=american(it, 'open', 'total'), tot_close=american(it, 'close', 'total'), tot_now=num(it.get('overUnder')),
                over_odds=american(it, 'close', 'over'), under_odds=american(it, 'close', 'under'),
                ml_h=num(h.get('moneyLine')), ml_a=num(a.get('moneyLine')), details=it.get('details', ''))


def fetch(ids):
    with cf.ThreadPoolExecutor(16) as ex:
        return [r for r in ex.map(lambda g: parse(g, get(URL.format(g))), ids) if r]


if __name__ == '__main__':
    mode, sch, out = sys.argv[1:4]
    s = pd.read_parquet(sch)
    s['dt'] = pd.to_datetime(s.date, utc=True)
    if mode == 'hist':
        ids = s[(s.season_type == 2) & s.status_type_completed].id.astype(str).tolist()
        rows = fetch(ids)
        with open(out, 'w', newline='') as f:
            w = csv.DictWriter(f, fieldnames=list(rows[0])); w.writeheader(); w.writerows(rows)
        print(f'NBA odds history: {len(rows)} of {len(ids)} games -> {out}')
    elif mode == 'add':
        old = list(csv.DictReader(open(out))) if os.path.exists(out) else []
        have = {str(r['gid']) for r in old}
        ids = [i for i in s[(s.season_type == 2) & s.status_type_completed].id.astype(str) if i not in have]
        new = [r for r in fetch(ids) if r['tot_close'] is not None or r['tot_now'] is not None]
        if new:
            with open(out, 'w', newline='') as f:
                w = csv.DictWriter(f, fieldnames=list(new[0])); w.writeheader(); w.writerows(old + new)
        print(f'NBA odds history: +{len(new)} of {len(ids)} missing games -> {out}')
    else:
        now = pd.Timestamp.now(tz='UTC')
        up = s[(~s.status_type_completed) & (s.dt > now - pd.Timedelta(hours=4)) & (s.dt < now + pd.Timedelta(days=3))]
        rows = fetch(up.id.astype(str).tolist())
        json.dump(dict(updated=pd.Timestamp.now(tz='America/New_York').strftime('%a %b %-d, %-I:%M %p ET'), rows=rows),
                  open(out, 'w'), separators=(',', ':'))
        print(f'NBA odds now: {len(rows)} of {len(up)} games -> {out}')
