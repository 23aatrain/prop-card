"""CBB model scorecard (Aidan, Dec 14 2026: "can you do this for CBB?" after Jasper Bell's "How to Use Statistics to Win on
Prediction Markets": grade the forecasts, check the edge against the closing line, count how many results it takes to prove it).

Every morning run saves cbb-data/model_lines.json (each game's model home line = -model_margin, the number cbb_bet_alerts.py
compares with the market; its home_line field is only that number rounded to the half point). This keeps the FIRST snapshot of every game (git history backfills the days before this script existed), grades it with
ESPN's final score, opening and closing line (DraftKings via ESPN, the same close as the bet history's CLV), and writes:
  cbb-data/scorecard_games.json  one row per game (model line, open, close, final margin)
  cbb-data/scorecard.json        the summary cbb-history.html shows ("Is the edge real?")
Covers are judged the way the bets are: home covers line X when home margin + X > 0. Model side = the side the model likes at the
opener (the bets' 4+ rule is measured from the opener too). "Moved toward the model" = the close moved from the opener toward the model's number (the all-games version of
CLV). Cover chance for the Brier score = normal with SD 11 points around the model margin (the 3%-a-point rule of thumb in
cbb_bet_alerts.py is the same curve near the middle).
Usage: python3 tools/cbb_scorecard.py            (needs git history of cbb-data/model_lines.json and access to ESPN)
"""
import json, math, os, subprocess, sys, time, urllib.request
from datetime import datetime, timezone, timedelta

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LINES = 'cbb-data/model_lines.json'
GAMES_OUT = os.path.join(ROOT, 'cbb-data/scorecard_games.json')
SUM_OUT = os.path.join(ROOT, 'cbb-data/scorecard.json')
ESPN_SB = 'https://site.api.espn.com/apis/site/v2/sports/basketball/mens-college-basketball/scoreboard?dates={}&groups=50&limit=400'
ESPN_SUM = 'https://site.api.espn.com/apis/site/v2/sports/basketball/mens-college-basketball/summary?event={}'
SD = 11.0
ET = timezone(timedelta(hours=-5))


def get(url):
    for i in range(3):
        try:
            req = urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0 (cbb-scorecard)'})
            return json.load(urllib.request.urlopen(req, timeout=30))
        except Exception as e:
            err = e; time.sleep(3 * (i + 1))
    raise err


def num(x):
    try: return float(str(x).replace('+', '').strip())
    except Exception: return None


def key(g):
    return f"{g['date']}|{g['away']}|{g['home']}"


def snapshots():
    """Every saved version of model_lines.json, oldest first: (commit time, games)."""
    out = []
    try:
        log = subprocess.run(['git', '-C', ROOT, 'log', '--reverse', '--format=%H %cI', '--', LINES], capture_output=True, text=True, check=True).stdout
        for ln in log.split('\n'):
            if not ln.strip(): continue
            h, t = ln.split()
            try:
                txt = subprocess.run(['git', '-C', ROOT, 'show', f'{h}:{LINES}'], capture_output=True, text=True, check=True).stdout
                out.append((datetime.fromisoformat(t), json.loads(txt)))
            except Exception:
                pass
    except Exception as e:
        print('git history not readable:', e)
    try:
        out.append((datetime.now(timezone.utc), json.load(open(os.path.join(ROOT, LINES)))))
    except Exception:
        pass
    return out


def norm(s):
    return ''.join(ch for ch in (s or '').lower() if ch.isalnum())


def espn_day(date):
    """{(away, home) normalized names: (final home margin, close home line or None, event id)} for finished games on date."""
    d = get(ESPN_SB.format(date.replace('-', '')))
    out = {}
    for ev in d.get('events') or []:
        comp = (ev.get('competitions') or [{}])[0]
        if not ((comp.get('status') or ev.get('status') or {}).get('type') or {}).get('completed'): continue
        cs = {c.get('homeAway'): c for c in comp.get('competitors') or []}
        if 'home' not in cs or 'away' not in cs: continue
        hs, as_ = num(cs['home'].get('score')), num(cs['away'].get('score'))
        if hs is None or as_ is None: continue
        close = opn = None
        for o in comp.get('odds') or []:
            ps = ((o.get('pointSpread') or {}).get('home') or {})
            close = num((ps.get('close') or {}).get('line')); opn = num((ps.get('open') or {}).get('line'))
            if close is None: close = num(o.get('spread'))
            if close is not None: break
        names = lambda c: {norm(c['team'].get(k)) for k in ('location', 'shortDisplayName', 'displayName', 'name') if c.get('team', {}).get(k)}
        out[ev.get('id')] = dict(home=names(cs['home']), away=names(cs['away']), margin=hs - as_, close=close, open=opn, id=ev.get('id'))
    return out


def lines_from_summary(eid):
    """(open, close) home lines from the game summary's pick center, when the scoreboard had none."""
    try:
        d = get(ESPN_SUM.format(eid))
        for p in d.get('pickcenter') or []:
            ps = (p.get('pointSpread') or {}).get('home') or {}
            c = num((ps.get('close') or {}).get('line')); o = num((ps.get('open') or {}).get('line'))
            if c is None: c = num(p.get('spread'))
            if c is not None: return o, c
    except Exception:
        pass
    return None, None


def build_rows():
    rows = {}
    try:
        for r in json.load(open(GAMES_OUT)).get('games', []): rows[r['key']] = r
    except Exception:
        pass
    for t, games in snapshots():
        for g in games:
            if g.get('model_margin') is None or not g.get('date'): continue
            try:
                st = datetime.fromisoformat(g['start'])
                if t >= st: continue            # snapshot taken after tip-off: not a pregame number
            except Exception:
                pass
            k = key(g)
            if k in rows: continue              # keep the first (morning) snapshot
            rows[k] = dict(key=k, date=g['date'], away=g['away'], home=g['home'], neutral=bool(g.get('neutral')),
                           model=round(-float(g['model_margin']), 2), torvik=g.get('tv_line') is not None, taken=t.isoformat(),
                           margin=None, open=None, close=None)
    return rows


def grade(rows):
    today = datetime.now(ET).strftime('%Y-%m-%d')
    pend = sorted({r['date'] for r in rows.values() if r['margin'] is None and r['date'] < today})
    miss = 0
    for date in pend:
        try:
            day = espn_day(date)
        except Exception as e:
            print('ESPN failed for', date, e); continue
        for r in rows.values():
            if r['date'] != date or r['margin'] is not None: continue
            h, a = norm(r['home']), norm(r['away'])
            ev = next((e for e in day.values() if h in e['home'] and a in e['away']), None)
            flip = False
            if ev is None:      # listed the other way round (neutral sites)
                ev = next((e for e in day.values() if h in e['away'] and a in e['home']), None); flip = ev is not None
            if ev is None:
                miss += 1; continue
            m, o, c = ev['margin'], ev['open'], ev['close']
            if c is None: o, c = lines_from_summary(ev['id'])
            if flip:
                m = -m; c = -c if c is not None else None; o = -o if o is not None else None
            if c is not None and abs(c - r['model']) > abs(-c - r['model']) + 8:
                c = -c; o = -o if o is not None else None          # ESPN gave the spread from the other side
            r['margin'], r['open'], r['close'] = m, o, c
    print(f'graded through {today}; unmatched games: {miss}')


def phi(x):
    return 0.5 * (1 + math.erf(x / math.sqrt(2)))


def tstat(xs):
    n = len(xs)
    if n < 3: return None
    m = sum(xs) / n; sd = math.sqrt(sum((x - m) ** 2 for x in xs) / (n - 1))
    return round(m / (sd / math.sqrt(n)), 2) if sd > 0 else None


def record(gs, against):
    w = l = p = 0
    for r in gs:
        side = 1 if r['open'] > r['model'] else -1     # +1 = model likes home at the opener
        x = r[against]
        if x is None: continue
        v = (r['margin'] + x) * side
        if v > 0: w += 1
        elif v < 0: l += 1
        else: p += 1
    pct = round(100 * w / (w + l), 1) if w + l else None
    return dict(w=w, l=l, p=p, pct=pct)


def summarize(rows):
    done = [r for r in rows.values() if r['margin'] is not None]
    withc = [r for r in done if r['close'] is not None and r['open'] is not None and r.get('torvik', True)]
    mae = lambda xs: round(sum(xs) / len(xs), 2) if xs else None
    out = dict(updated=datetime.now(timezone.utc).isoformat(timespec='seconds'), games=len(done), with_close=len(withc),
               first=min((r['date'] for r in done), default=None), last=max((r['date'] for r in done), default=None), sd=SD)
    out['mae'] = dict(model=mae([abs(r['margin'] + r['model']) for r in withc]), opener=mae([abs(r['margin'] + r['open']) for r in withc]),
                      close=mae([abs(r['margin'] + r['close']) for r in withc]))
    buckets = [('All games', 0, 99), ('Model 1-2 pts off the opener', 1, 2), ('2-4 pts off', 2, 4), ('4+ pts off (bet zone)', 4, 99)]
    bl = []
    for name, lo, hi in buckets:
        gs = [r for r in withc if lo <= abs(r['open'] - r['model']) < hi and r['open'] != r['model'] and abs(r['open']) < 20]
        mv = [(r['close'] - r['open']) * (1 if r['model'] > r['open'] else -1) for r in gs]
        bl.append(dict(name=name, n=len(gs), vs_open=record(gs, 'open'), vs_close=record(gs, 'close'),
                       move=round(sum(mv) / len(mv), 2) if mv else None, move_t=tstat(mv),
                       toward=sum(1 for x in mv if x > 0), away=sum(1 for x in mv if x < 0)))
    out['buckets'] = bl
    # Brier at the close: model's chance the home team covers the closing number vs a coin flip (0.25)
    br, bins = [], {}
    for r in withc:
        v = r['margin'] + r['close']
        if v == 0: continue
        p = phi((r['close'] - r['model']) / SD); o = 1.0 if v > 0 else 0.0
        q = max(p, 1 - p); oq = o if p >= 0.5 else 1 - o          # fold onto the side the model favours
        br.append((p - o) ** 2)
        b = min(int((q - 0.5) / 0.05), 3); bins.setdefault(b, []).append((q, oq))
    out['brier'] = dict(n=len(br), model=round(sum(br) / len(br), 4) if br else None, coin=0.25,
                        skill=round(1 - (sum(br) / len(br)) / 0.25, 4) if br else None)
    out['calibration'] = [dict(said=round(100 * sum(q for q, _ in v) / len(v), 1), hit=round(100 * sum(o for _, o in v) / len(v), 1), n=len(v),
                               band=f"{50 + 5 * b}-{55 + 5 * b if b < 3 else 100}%") for b, v in sorted(bins.items())]
    return out


def main():
    rows = build_rows()
    grade(rows)
    games = sorted(rows.values(), key=lambda r: (r['date'], r['home']))
    json.dump(dict(updated=datetime.now(timezone.utc).isoformat(timespec='seconds'), games=games), open(GAMES_OUT, 'w'), indent=0)
    s = summarize(rows)
    json.dump(s, open(SUM_OUT, 'w'), indent=1)
    print(json.dumps({k: s[k] for k in ('games', 'with_close', 'mae', 'brier')}))
    for b in s['buckets']: print(b)


if __name__ == '__main__':
    main()
