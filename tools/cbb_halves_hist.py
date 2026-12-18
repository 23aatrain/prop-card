"""One-off: past college basketball (D1 men) first-half and second-half spreads and totals, with half scores, for the CBB halves backtest
(Aidan, Dec 17 2026: "use what we built for NBA to look into first and second half ncaa spreads ... and totals").
Lines: Action Network's public feed (book 30 = open, 15 = consensus close, plus his books where the feed still has them).
Scores by half: Action Network's box score, with ESPN's scoreboard for neutral-site and conference flags.
  python3 tools/cbb_halves_hist.py OUT_DIR        writes OUT_DIR/an.json.gz, OUT_DIR/espn.json.gz, OUT_DIR/sample.json"""
import sys, os, json, gzip, time, urllib.request
from datetime import date, timedelta, datetime, timezone
from concurrent.futures import ThreadPoolExecutor

UA = {'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/131 Safari/537.36', 'Accept': 'application/json'}
BOOKS = ['15', '30', '69', '68', '75', '49', '2988', '79', '71']
AN = 'https://api.actionnetwork.com/web/v2/scoreboard/ncaab?bookIds={b}&division=D1&periods=event,firsthalf,secondhalf&date={d}'
ESPN = 'https://site.api.espn.com/apis/site/v2/sports/basketball/mens-college-basketball/scoreboard?dates={}&groups=50&limit=400'


def get(u, tries=4):
    for i in range(tries):
        try:
            with urllib.request.urlopen(urllib.request.Request(u, headers=UA), timeout=40) as r: b = r.read()
            if b[:2] == b'\x1f\x8b': b = gzip.decompress(b)
            return json.loads(b)
        except Exception as e:
            if getattr(e, 'code', 0) in (400, 404) or i == tries - 1: return None
            time.sleep(2 * (i + 1))


def side(mk, book, period, typ, s):
    for x in ((((mk or {}).get(book) or {}).get(period) or {}).get(typ) or []):
        if not x.get('is_live') and x.get('side') == s and x.get('value') is not None: return [x['value'], x.get('odds')]
    return None


def an_day(d):
    j = get(AN.format(b=','.join(BOOKS), d=d.strftime('%Y%m%d'))); out = []
    for g in (j or {}).get('games') or []:
        T = {t['id']: t for t in g.get('teams') or []}; b = g.get('boxscore') or {}; mk = g.get('markets') or {}
        h, a = T.get(g.get('home_team_id')) or {}, T.get(g.get('away_team_id')) or {}
        r = dict(id=g['id'], day=d.isoformat(), utc=g.get('start_time'), status=g.get('status'), type=g.get('type'),
                 h=h.get('location'), a=a.get('location'), hf=h.get('full_name'), af=a.get('full_name'), hid=h.get('id'), aid=a.get('id'),
                 hp=b.get('total_home_points'), ap=b.get('total_away_points'),
                 h1h=b.get('total_home_firsthalf_points'), h1a=b.get('total_away_firsthalf_points'),
                 h2h=b.get('total_home_secondhalf_points'), h2a=b.get('total_away_secondhalf_points'),
                 per=b.get('period'), lo=b.get('latest_odds'))
        L = {}
        for bk in BOOKS:
            for p in ('event', 'firsthalf', 'secondhalf'):
                v = dict(sh=side(mk, bk, p, 'spread', 'home'), sa=side(mk, bk, p, 'spread', 'away'), o=side(mk, bk, p, 'total', 'over'), u=side(mk, bk, p, 'total', 'under'))
                v = {k: x for k, x in v.items() if x}
                if v: L.setdefault(bk, {})[p] = v
        r['L'] = L; out.append(r)
    return d, out, j


def espn_day(d):
    j = get(ESPN.format(d.strftime('%Y%m%d'))); out = []
    for e in (j or {}).get('events') or []:
        c = (e.get('competitions') or [{}])[0]; T = {x.get('homeAway'): x for x in c.get('competitors') or []}
        if set(T) != {'home', 'away'}: continue
        r = dict(id=e['id'], day=d.isoformat(), utc=e.get('date'), neutral=bool(c.get('neutralSite')), conf=bool(c.get('conferenceCompetition')),
                 done=bool(((e.get('status') or {}).get('type') or {}).get('completed')), per=(e.get('status') or {}).get('period'),
                 stype=(e.get('season') or {}).get('type'))
        for s in ('home', 'away'):
            t = T[s]; tm = t.get('team') or {}
            r[s] = dict(id=tm.get('id'), name=tm.get('location'), abbr=tm.get('abbreviation'), pts=t.get('score'),
                        ls=[x.get('value') for x in t.get('linescores') or []])
        out.append(r)
    return d, out


def days():
    today = datetime.now(timezone(timedelta(hours=-5))).date()
    for s in (2024, 2025, 2026, 2027):
        d, end = date(s - 1, 11, 1), min(date(s, 4, 10), today - timedelta(days=1))
        while d <= end: yield d; d += timedelta(days=1)


if __name__ == '__main__':
    out = sys.argv[1]; os.makedirs(out, exist_ok=True); D = list(days()); A, E, sample, bad = [], [], None, 0
    with ThreadPoolExecutor(4) as ex:
        for d, rows, j in ex.map(an_day, D):
            if j is None: bad += 1; print('AN failed', d)
            A += rows
            if sample is None and any(r['L'] for r in rows): sample = next(g for g in j['games'] if g.get('markets'))
        for d, rows in ex.map(espn_day, D): E += rows
    json.dump(A, gzip.open(f'{out}/an.json.gz', 'wt')); json.dump(E, gzip.open(f'{out}/espn.json.gz', 'wt')); json.dump(sample, open(f'{out}/sample.json', 'w'))
    cnt = lambda bk, p, k: sum(1 for r in A if k in ((r['L'].get(bk) or {}).get(p) or {}))
    print(len(D), 'days;', len(A), 'AN games;', len(E), 'ESPN games; failed AN days', bad)
    for bk in BOOKS: print('book', bk, {p: (cnt(bk, p, 'sh'), cnt(bk, p, 'o')) for p in ('event', 'firsthalf', 'secondhalf')})
    print('with half scores', sum(r['h1h'] is not None and r['h2h'] is not None for r in A))
