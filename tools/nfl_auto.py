#!/usr/bin/env python3
"""Automatic NFL Team Grades refresh, run by .github/workflows/nfl-grades.yml.

  nfl_auto.py check   -> prints run=true/false (and writes it to $GITHUB_OUTPUT): true when nflverse has published a new
                         injury report or weekly roster file, or the saved Madden ratings changed, since the last refresh, or the spread/total moved on any game in the next 8 days, or once a day after 9 AM ET
  nfl_auto.py run     -> reruns the model (nfl-data/madden/nfl_weekly.py) and rewrites nfl-data/ grades, bets, tiers,
                         seasons, summary, inputs, totals, home field, injury_detail and meta.json, plus nfl_model.json (Line Shop). In bet_log.csv it regrades this week's unplayed entries and grades finished ones
                         but never adds a bet (the Tuesday and Sunday Claude runs do that). It never touches pregame.json or the Madden files.
State is kept in nfl-data/auto_state.json.
"""
import sys, os, json, shutil, subprocess, tempfile, datetime
from zoneinfo import ZoneInfo

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ND = os.path.join(ROOT, 'nfl-data')
STATE = os.path.join(ND, 'auto_state.json')
ET = ZoneInfo('America/New_York')
BU = 'https://github.com/nflverse/nflverse-data/releases/download/'
OUT = {'grades': 'nfl_grades.csv', 'bets': 'nfl_bets.csv', 'bet_log': 'nfl_bet_log.csv', 'tiers': 'nfl_tiers.csv', 'seasons': 'nfl_seasons.csv',
       'summary': 'nfl_summary.csv', 'inputs': 'nfl_inputs.csv', 'totals': 'nfl_totals.csv', 'total_tiers': 'nfl_total_tiers.csv',
       'total_summary': 'nfl_total_summary.csv', 'hfa': 'nfl_hfa.csv', 'hfa_seasons': 'nfl_hfa_seasons.csv',
       'injury_detail': 'nfl_injury_detail.csv',   # Nov 25 2026 (Aidan): this week's players behind each team's injury number
       'qb_starters_used': 'nfl_qb_starters.csv'}   # Dec 24 2026 (Aidan): this week's starting QB changes the grades use


def season(now):
    return now.year if now.month >= 8 else now.year - 1


def last_modified(url):
    try:
        r = subprocess.run(['curl', '-sIL', '--max-time', '30', url], capture_output=True, text=True).stdout
    except Exception:
        return ''
    v = [l.split(':', 1)[1].strip() for l in r.splitlines() if l.lower().startswith('last-modified:')]
    return v[-1] if v else ''


def madden_iteration():
    try:
        import csv
        r = csv.DictReader(open(os.path.join(ND, 'madden', 'current.csv'))); return next(r)['iteration']
    except Exception:
        return ''


def signature(now):
    s = season(now)
    return {'injuries': last_modified(f'{BU}injuries/injuries_{s}.parquet'),
            'rosters': last_modified(f'{BU}weekly_rosters/roster_weekly_{s}.parquet'),
            'madden': madden_iteration()}


GAMES = 'https://raw.githubusercontent.com/nflverse/nfldata/master/data/games.csv'
HIST = os.path.join(ND, 'line_history.csv')
HIST_F = ['at', 'week', 'date', 'matchup', 'market_home', 'model_home', 'market_total', 'model_total']


def market_lines(now):
    """Dec 9 2026 (Aidan: line movement through the week): spread and total for every unplayed game in the next 8 days, from
    nflverse games.csv (the same lines the model uses). {} if the download fails, so a hiccup never triggers a run."""
    import csv, urllib.request
    try:
        txt = urllib.request.urlopen(GAMES, timeout=30).read().decode('utf-8')
    except Exception:
        return {}
    lo, hi = now.strftime('%Y-%m-%d'), (now + datetime.timedelta(days=8)).strftime('%Y-%m-%d')
    try:     # only this week's games (the ones on the This week tab)
        wk = {r['matchup'] for r in csv.DictReader(open(os.path.join(ND, 'bets.csv')))}
    except Exception:
        wk = None
    return {f"{r['away_team']} @ {r['home_team']}": f"{r['spread_line']}|{r['total_line']}" for r in csv.DictReader(txt.splitlines())
            if lo <= r['gameday'] <= hi and r['result'] == '' and (not wk or f"{r['away_team']} @ {r['home_team']}" in wk)}


def log_lines(now):
    """Append this run's market and model numbers to nfl-data/line_history.csv, one row per game whose numbers changed
    since its last row. The This week tab draws each game's line movement from it."""
    import csv
    rd = lambda f: {r['matchup'] + '|' + r['week']: r for r in csv.DictReader(open(os.path.join(ND, f)))}
    B, T = rd('bets.csv'), rd('totals.csv')
    last = {}
    if os.path.exists(HIST):
        for r in csv.DictReader(open(HIST)): last[r['matchup'] + '|' + r['week']] = tuple(r[f] for f in HIST_F[4:])
    new = []
    for k in sorted(set(B) | set(T)):
        b, x = B.get(k, {}), T.get(k, {}); base = b or x
        row = dict(at=now.isoformat(timespec='minutes'), week=base['week'], date=base['date'], matchup=base['matchup'],
                   market_home=b.get('market_home', ''), model_home=b.get('model_home', ''), market_total=x.get('market_total', ''), model_total=x.get('model_total', ''))
        if last.get(k) != tuple(row[f] for f in HIST_F[4:]): new.append(row)
    if not new: return 0
    head = not os.path.exists(HIST)
    with open(HIST, 'a', newline='') as fh:
        w = csv.DictWriter(fh, fieldnames=HIST_F)
        if head: w.writeheader()
        w.writerows(new)
    return len(new)


def load():
    try:
        return json.load(open(STATE))
    except Exception:
        return {}


def qb_watch(now):
    """Dec 24 2026 (Aidan: "check injuries and update lines ... McKee at qb for phi"): which of the next 8 days' listed starting QBs
    ESPN has Out, Doubtful or on IR, plus nfl-data/qb_starters.csv, as one string. A change triggers a run ('starting QB out').
    '' if a download fails, so a hiccup never triggers a run."""
    import csv, urllib.request, hashlib, unicodedata, re
    nm = lambda x: re.sub(r'\s+', ' ', re.sub(r'\b(jr|sr|ii|iii|iv|v)\b', '', re.sub(r"[.'`,-]", '', unicodedata.normalize('NFKD', str(x)).encode('ascii', 'ignore').decode().lower()))).strip()
    try:
        g = list(csv.DictReader(urllib.request.urlopen(GAMES, timeout=30).read().decode('utf-8').splitlines()))
    except Exception:
        return ''
    try:
        inj = json.loads(urllib.request.urlopen('https://site.api.espn.com/apis/site/v2/sports/football/nfl/injuries', timeout=30).read())
    except Exception:
        try: inj = json.load(open(os.environ['NFL_ESPN_INJ']))   # saved copy (ESPN blocked here)
        except Exception: return ''
    fx = {'WSH': 'WAS', 'LAR': 'LA', 'JAC': 'JAX'}
    out = {}
    for t in inj.get('injuries', []):
        for i in t.get('injuries', []):
            a = i.get('athlete', {})
            if (a.get('position') or {}).get('abbreviation') == 'QB' and str(i.get('status', '')).lower() in ('out', 'doubtful', 'injured reserve', 'suspension', 'physically unable to perform'):
                tb = (a.get('team') or {}).get('abbreviation', ''); out[(fx.get(tb, tb), nm(a.get('displayName', '')))] = i.get('status')
    lo, hi = now.strftime('%Y-%m-%d'), (now + datetime.timedelta(days=8)).strftime('%Y-%m-%d')
    hit = sorted({f"{r[s + '_team']}:{r[s + '_qb_name']}:{out[(r[s + '_team'], nm(r[s + '_qb_name']))]}" for r in g if lo <= r['gameday'] <= hi and r['result'] == ''
                  for s in ('home', 'away') if (r[s + '_team'], nm(r[s + '_qb_name'])) in out})
    hs = os.path.join(ND, 'qb_starters.csv')
    h = hashlib.sha256(open(hs, 'rb').read()).hexdigest()[:12] if os.path.exists(hs) else ''
    return ';'.join(hit) + '|' + h


def decide(now, sig, st):
    why = []
    names = {'injuries': 'injury report', 'rosters': 'roster file', 'madden': 'Madden ratings'}
    for k in names:
        if sig[k] and sig[k] != st.get(k):
            why.append('new ' + names[k])
    lines = market_lines(now)
    if lines and lines != st.get('lines'):
        why.append('line move')
    qw = qb_watch(now)
    if qw and qw != st.get('qb_watch'):
        why.append('starting QB out')
    if st.get('day') != now.strftime('%Y-%m-%d') and now.hour >= 9:
        why.append('daily refresh')
    # weather: an outdoor game still has no forecast (retry every 2 hours), or it's a game day and the forecast is 3+ hours old
    try:
        import csv
        T = [r for r in csv.DictReader(open(os.path.join(ND, 'totals.csv'))) if r['date'] >= now.strftime('%Y-%m-%d')]
        last = datetime.datetime.fromisoformat(st['wx_at']) if st.get('wx_at') else None
        age = (now - last).total_seconds() / 3600 if last else 99
        if any(r['weather'] == 'no forecast yet' for r in T) and age >= 2: why.append('weather forecast missing')
        elif any(r['date'] == now.strftime('%Y-%m-%d') and r['weather'] not in ('indoors', 'no forecast yet') for r in T) and age >= 3: why.append('game-day weather')
    except Exception:
        pass
    return why


def merge_overrides(dest):
    """Hand-set player statuses -> one status_overrides.csv for the model (season,week,team,player,chance_to_play,note).
    Sources, oldest first: nfl-data/madden/status_overrides.csv, then nfl-data/madden/overrides/*.csv, which Aidan adds from the
    Injuries tab of nfl-grades.html (one small file per change, its name ending in the time it was made, so a later file wins).
    chance_to_play: 1 = confirmed playing, 0 = ruled out, 'clear' = drop the hand-set status and use the injury report again."""
    import csv, glob, re
    md = os.path.join(ND, 'madden')
    def stamp(f):
        m = re.search(r'-(\d{9,})\.csv$', f); return int(m.group(1)) if m else 0
    files = ([os.path.join(md, 'status_overrides.csv')] if os.path.exists(os.path.join(md, 'status_overrides.csv')) else []) + \
        sorted(glob.glob(os.path.join(md, 'overrides', '*.csv')), key=lambda f: (stamp(f), f))
    cur = {}
    for f in files:
        try:
            for r in csv.DictReader(open(f, encoding='utf-8')):
                k = (int(r['season']), int(r['week']), r['team'].strip().upper(), ' '.join(r['player'].split()).lower())
                c = str(r.get('chance_to_play', '')).strip().lower()
                if c in ('clear', ''): cur.pop(k, None); continue
                cur[k] = dict(season=k[0], week=k[1], team=k[2], player=' '.join(r['player'].split()), chance_to_play=min(1.0, max(0.0, float(c))), note=(r.get('note') or '')[:200])
        except Exception as e:
            print('hand-set status file skipped:', os.path.basename(f), e)
    w = csv.DictWriter(open(dest, 'w', newline='', encoding='utf-8'), fieldnames=['season', 'week', 'team', 'player', 'chance_to_play', 'note'])
    w.writeheader(); w.writerows(cur.values())
    return len(cur)


def main():
    mode = sys.argv[1] if len(sys.argv) > 1 else 'check'
    now = datetime.datetime.now(ET)
    sig = signature(now); st = load(); why = decide(now, sig, st)
    if mode == 'check':
        if os.environ.get('NFL_FORCE') == '1': why = why or ['run by hand']
        print('run=' + ('true' if why else 'false'), '|', ', '.join(why) or 'nothing new', '|', sig, '| qb_watch=' + qb_watch(now))
        if os.environ.get('GITHUB_OUTPUT'):
            open(os.environ['GITHUB_OUTPUT'], 'a').write('run=' + ('true' if why else 'false') + '\n')
        return
    if not why and '--force' not in sys.argv and os.environ.get('NFL_FORCE') != '1':
        print('nothing new'); return
    wd = tempfile.mkdtemp(prefix='nfl_auto_')
    shutil.copy(os.path.join(ND, 'madden', 'launch.csv'), os.path.join(wd, 'madden_launch.csv'))
    shutil.copy(os.path.join(ND, 'madden', 'current.csv'), os.path.join(wd, 'madden_current.csv'))
    shutil.copy(os.path.join(ND, 'bet_log.csv'), os.path.join(wd, 'nfl_bet_log.csv'))
    if os.environ.get('NFL_ESPN_INJ') and os.path.exists(os.environ['NFL_ESPN_INJ']): shutil.copy(os.environ['NFL_ESPN_INJ'], os.path.join(wd, 'espn_injuries.json'))   # ESPN injury list saved elsewhere (the pre-game board's browser read)
    if os.path.exists(os.path.join(ND, 'qb_starters.csv')): shutil.copy(os.path.join(ND, 'qb_starters.csv'), os.path.join(wd, 'qb_starters.csv'))   # hand-set starting QBs
    n_ov = merge_overrides(os.path.join(wd, 'status_overrides.csv'))   # hand-set player statuses (confirmed playing / ruled out)
    print('hand-set statuses in effect:', n_ov)
    env = dict(os.environ, TZ='America/New_York', NFL_NO_NEW_BETS='1')
    r = subprocess.run([sys.executable, os.path.join(ND, 'madden', 'nfl_weekly.py'), wd], capture_output=True, text=True, env=env)
    new = dict(st, day=now.strftime('%Y-%m-%d'), wx_at=now.isoformat(timespec='seconds'))
    for k in ('injuries', 'rosters', 'madden'):
        if sig[k]: new[k] = sig[k]
    ml = market_lines(now)
    if ml: new['lines'] = ml
    qw = qb_watch(now)
    if qw: new['qb_watch'] = qw
    if r.returncode:
        tail = (r.stdout + r.stderr)[-1500:]
        if 'No games left this season' in tail:
            print('No games left this season: nothing to update')
            json.dump(new, open(STATE, 'w')); return
        print(tail); raise SystemExit('model run failed')
    import csv
    rows = {k: list(csv.reader(open(os.path.join(wd, f)))) for k, f in OUT.items()}
    if len(rows['grades']) != 33: raise SystemExit('grades file does not have 32 teams')
    for k, f in OUT.items():
        if not os.path.exists(os.path.join(ND, k + '.csv')): continue
        old = open(os.path.join(ND, k + '.csv')).readline().strip(); nw = open(os.path.join(wd, f)).readline().strip()
        if old != nw: raise SystemExit(f'{k}.csv header changed: not copied')
    for k, f in OUT.items(): shutil.copy(os.path.join(wd, f), os.path.join(ND, k + '.csv'))
    mj = json.load(open(os.path.join(wd, 'nfl_model.json')))        # this week's games for the Line Shop (spread, total, home field)
    if mj.get('games'): json.dump(mj, open(os.path.join(ROOT, 'nfl_model.json'), 'w'), indent=1)
    # Line Shop "Matchup" panel for NFL (unit vs unit from this season's play-by-play). A failure here never blocks the grades.
    mu = subprocess.run([sys.executable, os.path.join(ROOT, 'tools', 'build_nfl_matchups.py'), wd, os.path.join(ROOT, 'nfl_model.json'), os.path.join(ROOT, 'nfl_matchups.json')], capture_output=True, text=True)
    print('matchups:', (mu.stdout + mu.stderr).strip()[-300:])
    # QBs coming back (nfl-data/returns.csv, returns_players.csv) for the playoff sim's later weeks. A failure here never blocks the grades.
    rt = subprocess.run([sys.executable, os.path.join(ROOT, 'tools', 'nfl_returns.py'), wd, ND], capture_output=True, text=True)
    print('qb returns:', (rt.stdout + rt.stderr).strip()[-400:])
    # NFL Playoff Simulator page (nfl-sim.html) from the new grades. A failure here never blocks the grades.
    sm = subprocess.run([sys.executable, os.path.join(ROOT, 'tools', 'nfl_sim.py'), os.path.join(wd, 'games.csv'), ND, os.path.join(ROOT, 'nfl-sim.html')], capture_output=True, text=True)
    print('playoff sim:', (sm.stdout + sm.stderr).strip()[-300:])
    try: print('line history rows added:', log_lines(now))
    except Exception as e: print('line history failed:', e)
    meta = json.load(open(os.path.join(ND, 'meta.json')))
    wk = rows['bets'][1][0] if len(rows['bets']) > 1 else None
    if wk: meta['label'] = f'Week {wk} grades'
    meta['run'] = now.strftime('%a %b ') + str(now.day) + now.strftime(' %Y, ') + now.strftime('%I:%M %p').lstrip('0') + ' ET, automatic: ' + ', '.join(why or ['forced'])
    json.dump(meta, open(os.path.join(ND, 'meta.json'), 'w'))
    new['last_run'] = now.isoformat(timespec='seconds'); new['why'] = why
    json.dump(new, open(STATE, 'w'))
    print('updated:', meta['run'])
    print(open(os.path.join(wd, 'madden_status.txt')).read().strip())


if __name__ == '__main__':
    main()
