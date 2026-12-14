"""NHL data from ESPN's free feeds (no key). Run by .github/workflows/nhl-grades.yml (ESPN can't be reached from everywhere).

  python3 tools/nhl_espn.py now SCHEDULE.parquet OUTDIR     # next 3 days: lines (DraftKings first) + probable goalies -> OUTDIR/odds_now.json
  python3 tools/nhl_espn.py injuries OUTDIR                 # injury report -> OUTDIR/injuries/latest.json + a dated copy
  python3 tools/nhl_espn.py hist SCHEDULE.parquet OUT.csv   # opening/closing lines for every finished regular-season game (backtest)

Games are matched to the NHL schedule by date (ET) and teams. Moneylines are American odds; totals are goals.
Aidan, Dec 14 2026: NHL done like NBA (grade potential bets, check over/unders, show the current line).
"""
import sys, os, json, csv, re, time, urllib.request, concurrent.futures as cf
import pandas as pd

UA = {'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131 Safari/537.36'}
SB = 'https://site.api.espn.com/apis/site/v2/sports/hockey/nhl/scoreboard?dates={}&limit=40'
ODDS = 'https://sports.core.api.espn.com/v2/sports/hockey/leagues/nhl/events/{0}/competitions/{0}/odds'
INJ = 'https://site.api.espn.com/apis/site/v2/sports/hockey/nhl/injuries'
AB = {'NJ': 'NJD', 'SJ': 'SJS', 'TB': 'TBL', 'LA': 'LAK', 'UTAH': 'UTA', 'ARI': 'UTA', 'WAS': 'WSH', 'MON': 'MTL', 'LV': 'VGK', 'CLB': 'CBJ', 'NAS': 'NSH'}
NAME = {'Anaheim Ducks': 'ANA', 'Boston Bruins': 'BOS', 'Buffalo Sabres': 'BUF', 'Calgary Flames': 'CGY', 'Carolina Hurricanes': 'CAR',
        'Chicago Blackhawks': 'CHI', 'Colorado Avalanche': 'COL', 'Columbus Blue Jackets': 'CBJ', 'Dallas Stars': 'DAL', 'Detroit Red Wings': 'DET',
        'Edmonton Oilers': 'EDM', 'Florida Panthers': 'FLA', 'Los Angeles Kings': 'LAK', 'Minnesota Wild': 'MIN', 'Montreal Canadiens': 'MTL',
        'Montréal Canadiens': 'MTL', 'Nashville Predators': 'NSH', 'New Jersey Devils': 'NJD', 'New York Islanders': 'NYI', 'New York Rangers': 'NYR',
        'Ottawa Senators': 'OTT', 'Philadelphia Flyers': 'PHI', 'Pittsburgh Penguins': 'PIT', 'San Jose Sharks': 'SJS', 'Seattle Kraken': 'SEA',
        'St. Louis Blues': 'STL', 'Tampa Bay Lightning': 'TBL', 'Toronto Maple Leafs': 'TOR', 'Utah Mammoth': 'UTA', 'Utah Hockey Club': 'UTA',
        'Vancouver Canucks': 'VAN', 'Vegas Golden Knights': 'VGK', 'Washington Capitals': 'WSH', 'Winnipeg Jets': 'WPG'}
ab = lambda a: AB.get(a, a)


def get(url, tries=3):
    for k in range(tries):
        try:
            return json.load(urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=20))
        except Exception:
            time.sleep(1 + 2 * k)
    return None


def num(x):
    try: return float(str(x).replace('+', '').replace('EVEN', '100').replace('even', '100'))
    except Exception: return None


def dig(d, *path):
    for p in path:
        d = (d or {}).get(p) if isinstance(d, dict) else None
    if isinstance(d, dict): d = d.get('american', d.get('value'))
    return num(d)


def nhl_ids(sched_path):
    s = pd.read_parquet(sched_path)
    s['home_team_abbr'] = s.home_team_abbr.replace({'ARI': 'UTA'}); s['away_team_abbr'] = s.away_team_abbr.replace({'ARI': 'UTA'})
    s['d'] = pd.to_datetime(s.game_time, utc=True).dt.tz_convert('America/New_York').dt.strftime('%Y%m%d')
    return s, {(r.d, r.home_team_abbr, r.away_team_abbr): int(r.game_id) for r in s.itertuples()}


def board(date):
    """ESPN scoreboard for a date (YYYYMMDD): list of dict(eid, home, away, odds, probables)."""
    j = get(SB.format(date)) or {}
    out = []
    for e in j.get('events', []):
        c = (e.get('competitions') or [{}])[0]
        tm = {x.get('homeAway'): x for x in c.get('competitors', [])}
        if 'home' not in tm or 'away' not in tm: continue
        pb = {}
        for side in ('home', 'away'):
            for p in tm[side].get('probables') or []:
                a = p.get('athlete') or {}
                pb[side] = dict(name=a.get('displayName') or a.get('fullName', ''), id=str(a.get('id', '')),
                                st=(p.get('status') or {}).get('name', '') if isinstance(p.get('status'), dict) else str(p.get('status', '')))
        o = (c.get('odds') or [{}])[0] if c.get('odds') else {}
        out.append(dict(eid=str(e.get('id')), home=ab(tm['home']['team'].get('abbreviation', '')), away=ab(tm['away']['team'].get('abbreviation', '')),
                        state=((e.get('status') or {}).get('type') or {}).get('state', ''), prob=pb,
                        book=(o.get('provider') or {}).get('name', ''), tot=num(o.get('overUnder')),
                        ml_h=dig(o, 'homeTeamOdds', 'moneyLine') or dig(o, 'moneyline', 'home', 'close', 'odds'),
                        ml_a=dig(o, 'awayTeamOdds', 'moneyLine') or dig(o, 'moneyline', 'away', 'close', 'odds'),
                        details=o.get('details', '')))
    return out


def parse_core(j):
    """Opening/closing moneyline and total from the core odds feed, DraftKings first."""
    items = (j or {}).get('items') or []
    if not items: return None
    it = next((i for i in items if (i.get('provider') or {}).get('name') == 'DraftKings'), items[0])
    h, a = it.get('homeTeamOdds') or {}, it.get('awayTeamOdds') or {}
    return dict(book=(it.get('provider') or {}).get('name', ''),
                ml_h_open=dig(h, 'open', 'moneyLine'), ml_a_open=dig(a, 'open', 'moneyLine'),
                ml_h=dig(h, 'close', 'moneyLine') or num(h.get('moneyLine')), ml_a=dig(a, 'close', 'moneyLine') or num(a.get('moneyLine')),
                tot_open=dig(it, 'open', 'total'), tot=dig(it, 'close', 'total') or num(it.get('overUnder')),
                over_open=dig(it, 'open', 'over'), under_open=dig(it, 'open', 'under'),
                over=dig(it, 'close', 'over') or num(it.get('overOdds')), under=dig(it, 'close', 'under') or num(it.get('underOdds')),
                pl_h=dig(h, 'close', 'pointSpread'), pl_h_odds=dig(h, 'close', 'spread'), pl_a_odds=dig(a, 'close', 'spread'))


def match(rows, ids, date):
    out = []
    for r in rows:
        gid = ids.get((date, r['home'], r['away']))
        if gid: out.append({**r, 'gid': gid})
    return out


if __name__ == '__main__':
    mode = sys.argv[1]
    now = pd.Timestamp.now(tz='America/New_York')
    stamp = now.strftime('%a %b %-d, %-I:%M %p ET')
    if mode == 'injuries':
        OUT = sys.argv[2]; d = get(INJ) or {}
        rows = []
        for tm in d.get('injuries', []):
            team = NAME.get(tm.get('displayName', ''), '')
            for x in tm.get('injuries', []):
                a = x.get('athlete') or {}; det = x.get('details') or {}
                rows.append(dict(team=team or ab((a.get('team') or {}).get('abbreviation', '')), name=a.get('displayName', ''),
                                 status=x.get('status', ''), date=(x.get('date') or '')[:10], ret=(det.get('returnDate') or '')[:10],
                                 what=' '.join(str(det.get(k, '')) for k in ('side', 'location', 'type') if det.get(k)).strip(),
                                 note=(x.get('shortComment') or '')[:400]))
        if not rows: sys.exit('no injury rows')
        os.makedirs(OUT, exist_ok=True)
        out = dict(updated=stamp, n=len(rows), rows=rows)
        json.dump(out, open(f'{OUT}/latest.json', 'w'), separators=(',', ':'))
        json.dump(out, open(f'{OUT}/{now:%Y-%m-%d}.json', 'w'), separators=(',', ':'))
        print(f'NHL injuries: {len(rows)} players -> {OUT}')
    elif mode == 'now':
        s, ids = nhl_ids(sys.argv[2]); OUT = sys.argv[3]
        rows = []
        for k in range(4):
            d = (now + pd.Timedelta(days=k)).strftime('%Y%m%d')
            rows += match(board(d), ids, d)
        # fill in opening numbers from the core feed (the scoreboard only has the current line)
        with cf.ThreadPoolExecutor(12) as ex:
            core = list(ex.map(lambda r: parse_core(get(ODDS.format(r['eid']))), rows))
        for r, c in zip(rows, core):
            if c:
                for k_, v in c.items():
                    if v is not None and (r.get(k_) is None or k_ in ('tot_open', 'ml_h_open', 'ml_a_open', 'over', 'under', 'over_open', 'under_open', 'pl_h', 'pl_h_odds', 'pl_a_odds')): r[k_] = v
        os.makedirs(OUT, exist_ok=True)
        json.dump(dict(updated=stamp, rows=rows), open(f'{OUT}/odds_now.json', 'w'), separators=(',', ':'))
        # keep every probable-goalie sighting (who ESPN listed, when) for a later retest
        pg = [dict(gid=r['gid'], side=k_, seen=now.isoformat(), **v) for r in rows for k_, v in r.get('prob', {}).items()]
        if pg:
            os.makedirs(f'{OUT}/goalies', exist_ok=True)
            with open(f'{OUT}/goalies/{now:%Y-%m}.jsonl', 'a') as f:
                for x in pg: f.write(json.dumps(x, separators=(',', ':')) + '\n')
        print(f'NHL odds now: {len(rows)} games, {sum(1 for r in rows if r.get("ml_h") is not None)} with lines, {len(pg)} probable goalies')
    elif mode == 'hist':
        s, ids = nhl_ids(sys.argv[2]); OUT = sys.argv[3]
        fin = s[(s.game_type == 'R') & s.game_state.isin(['OFF', 'FINAL'])]
        dates = sorted(fin.d.unique())
        with cf.ThreadPoolExecutor(8) as ex:
            boards = list(ex.map(board, dates))
        rows = [r for d, b in zip(dates, boards) for r in match(b, ids, d)]
        with cf.ThreadPoolExecutor(16) as ex:
            core = list(ex.map(lambda r: parse_core(get(ODDS.format(r['eid']))), rows))
        out = []
        for r, c in zip(rows, core):
            if not c: continue
            out.append(dict(gid=r['gid'], eid=r['eid'], home=r['home'], away=r['away'], **c))
        if not out: sys.exit('no lines')
        with open(OUT, 'w', newline='') as f:
            w = csv.DictWriter(f, fieldnames=list(out[0])); w.writeheader(); w.writerows(out)
        print(f'NHL odds history: {len(out)} of {len(fin)} games -> {OUT}')
