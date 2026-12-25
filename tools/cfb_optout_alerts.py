"""Discord alerts for bowl opt-out edges, plus the first-half-unders paper tracker (Aidan, Dec 4 2026: "take advantage of
the opt outs"; "Can we set it up on GitHub?").

Every 10 minutes in bowl season (.github/workflows/cfb-optout-alerts.yml):
  1. cfb-data/cfb_absences.json lists players who won't play in their bowl/CFP game (added by the Claude news check or by hand:
     {"absences": [{"team": schedule name, "player", "reason", "source", "first_seen": ISO time}]}).
  2. tools/cfb_optouts.py turns each team's absences into points (est_points = 7.0 x rushing+receiving share + 5.2 x tackle
     share + 3.8 if the starting QB; fit to how 2024-25 bowl lines moved).
  3. Action Network's opener (book 30) and consensus (book 15) for every postseason game: value_left = (home est_points -
     away est_points) - (consensus home spread - opener home spread). If the healthier side still has 3+ points the line
     hasn't given yet, the two teams' est_points differ by 2.5+, and at least one absence is under 24 hours old, post once
     (again only if a later absence adds 2+ points). "Fresh" means a COUNTED player (a regular who played the team's last game)
     was first reported in the last 24 hours; players already out before the last game count 0, and alerts value only absences
     first reported after the bowl line opened (news before the opener is already priced) (Dec 9 2026). Backtest 2024-25: the healthier side went 19-6 at the open, 13-12 at the
     close, so the edge is speed. 1 unit max. Units only, no dollar amounts (GitHub/Discord rule, Nov 30 2026).
  4. Paper only: logs each game's consensus first-half total until kickoff (the last number = the close) and grades it from
     ESPN first-half scores; the paper bet is the 1H Under, to win 1 unit at -110 (Aidan, Dec 4 2026: "track, no bets").

usage: python3 tools/cfb_optout_alerts.py <state.json in> <state.json out>    (DISCORD_WEBHOOK env; 'dry' prints)
"""
import json, math, os, re, sys, subprocess, unicodedata, urllib.request, time
from datetime import datetime, timezone, timedelta

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SEASON = int(os.environ.get('CFB_SEASON', '2026'))
AN = f'https://api.actionnetwork.com/web/v2/scoreboard/ncaaf?bookIds=15,30&periods=event,firsthalf&season={SEASON}&week=1&seasonType=post'
ESPN = 'https://site.api.espn.com/apis/site/v2/sports/football/college-football/scoreboard?dates={}&groups=80&limit=300'
SCHED = f'https://raw.githubusercontent.com/sportsdataverse/cfbfastR-data/main/schedules/csv/cfb_schedules_{SEASON}.csv'
ET = timezone(timedelta(hours=-5))
PAGE = 'https://23aatrain.github.io/prop-card/cfb-grades.html'
SELECTION = os.environ.get('CFB_SELECTION', '2026-12-06T17:00:00+00:00')   # 2026 bowl selection day (matchups set Dec 6)


def get(url):
    for i in range(3):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0 (cfb-optout-alerts)'}), timeout=40) as r:
                return r.read()
        except Exception:
            if i == 2: raise
            time.sleep(3)


def post(hook, text):
    if not hook or hook == 'dry':
        print('----\n' + text); return True
    data = json.dumps({'content': text[:1990], 'allowed_mentions': {'parse': []}}).encode()
    for i in range(3):
        try:
            urllib.request.urlopen(urllib.request.Request(hook, data=data, headers={'Content-Type': 'application/json', 'User-Agent': 'cfb-optout-alerts (prop-card, 1.0)'}), timeout=30).read(); return True
        except Exception as e:
            print('discord error', e); time.sleep(2)
    return False


def half_over(stt):
    """ESPN status: the 1st half is over at halftime, in the 3rd quarter or later, or at the final (Aidan, Dec 19 2026)."""
    ty = stt.get('type') or {}; per = int(stt.get('period') or 0); d = str(ty.get('shortDetail') or ty.get('detail') or '')
    return bool(ty.get('completed')) or per >= 3 or 'HALFTIME' in str(ty.get('name') or '').upper() or (per == 2 and re.match(r'(half|end of (the )?2nd)', d, re.I) is not None)


def norm(s):
    s = unicodedata.normalize('NFKD', str(s or '').lower()); s = ''.join(c for c in s if not unicodedata.combining(c))
    s = re.sub(r"[^a-z0-9 ]", ' ', s.replace('&', ' and ')); s = re.sub(r'\bstate\b', 'st', re.sub(r'\s+', ' ', s)).strip()
    return {'ole miss': 'mississippi', 'app st': 'appalachian st', 'uconn': 'connecticut', 'ul monroe': 'louisiana monroe'}.get(s, s).replace(' ', '')


def team_match(t, name):
    x = norm(name)
    return any(norm(v) == x for v in (t.get('location'), t.get('display_name'), t.get('full_name'), t.get('abbr'), t.get('short_name')))


def line(markets, book, period, typ, side):
    o = [m for m in (((markets or {}).get(book) or {}).get(period) or {}).get(typ, []) if not m.get('is_live') and m.get('side') == side]
    return o[0].get('value') if o else None


def coach_text(*teams):
    """Coach news line for a Discord alert (Dec 24 2026, after UTSA/Traylor): who is gone and who coaches the bowl. '' if none."""
    try: C = json.load(open(os.path.join(ROOT, 'cfb-data/cfb_coaches.json'))).get('coaches') or []
    except Exception as e: print('cfb_coaches.json not read:', e); return ''
    C = sorted((c for c in C if c.get('team') in teams), key=lambda c: c.get('role') != 'HC')
    one = lambda c: f"{c['team']} {c['role']} {c['out']} {c.get('why', 'is gone')}" + (f" ({c['interim']} in the bowl)" if c.get('interim') else '') + (', since midseason' if c.get('since_midseason') else '')
    return '**Coach news:** ' + '; '.join(map(one, C)) + '. Not in the points.' if C else ''


def main(sin, sout):
    st = json.load(open(sin)) if os.path.exists(sin) else {}
    st.setdefault('alerts', []); st.setdefault('paper_1h', {}); st.setdefault('opens', {}); st.setdefault('open_at', {})
    now = datetime.fromisoformat(os.environ['NOW']) if os.environ.get('NOW') else datetime.now(timezone.utc)   # NOW / AN_FILE: testing only
    import csv, io
    sched = list(csv.DictReader(io.StringIO(get(SCHED).decode())))
    post_games = [r for r in sched if r['season_type'] != 'regular' and r['home_division'] == 'fbs' and r['away_division'] == 'fbs']
    upcoming = [r for r in post_games if r['completed'].lower() != 'true']
    hook = os.environ.get('DISCORD_WEBHOOK', 'dry')
    # ---- lines
    board = json.loads(open(os.environ['AN_FILE']).read() if os.environ.get('AN_FILE') else get(AN)).get('games') or []
    games = []
    for g in board:
        T = {t['id']: t for t in g.get('teams', [])}; h, a = T.get(g['home_team_id'], {}), T.get(g['away_team_id'], {})
        ko = datetime.fromisoformat(g['start_time'].replace('Z', '+00:00'))
        row = next((r for r in post_games if team_match(h, r['home_team']) and team_match(a, r['away_team'])), None) or \
              next((r for r in post_games if team_match(h, r['away_team']) and team_match(a, r['home_team'])), None)
        if not row: continue
        flip = not team_match(h, row['home_team'])   # AN lists the other team as home
        M = g.get('markets') or {}
        op, cs = line(M, '30', 'event', 'spread', 'home'), line(M, '15', 'event', 'spread', 'home')
        if flip:
            op, cs = (-op if op is not None else None), (-cs if cs is not None else None)
        key = f"{row['start_date'][:10]}|{row['away_team']}|{row['home_team']}"
        if op is None and key in st['opens']: op = st['opens'][key]
        if op is not None:
            # when the bowl line opened: first time this script saw an opener; games already open before Dec 9 2026 opened at or
            # after bowl selection day (no bowl line exists before the matchup), so they get SELECTION.
            st['open_at'].setdefault(key, SELECTION if key in st['opens'] else now.isoformat(timespec='minutes'))
            st['opens'].setdefault(key, op)
        games.append(dict(key=key, row=row, ko=ko, open=op, cur=cs, h1=line(M, '15', 'firsthalf', 'total', 'over'), fg=line(M, '15', 'event', 'total', 'over'),
                          notes=row.get('notes', '')))
    # ---- paper: first-half unders (log until kickoff, grade from ESPN)
    for g in games:
        p = st['paper_1h'].setdefault(g['key'], {'kickoff': g['ko'].isoformat(), 'open_1h': g['h1'], 'line_1h': None, 'line_fg': None, 'h1': None, 'result': None})
        if g['ko'] > now and g['h1'] is not None:
            p['line_1h'], p['line_fg'] = g['h1'], g['fg']
            if p.get('open_1h') is None: p['open_1h'] = g['h1']
    for key, p in st['paper_1h'].items():
        if p.get('result') or p.get('line_1h') is None: continue
        ko = datetime.fromisoformat(p['kickoff'])
        if now - ko < timedelta(minutes=75): continue   # Dec 19 2026: graded at halftime, not the final (a 1st half takes ~1.5 hours)
        d, away, home = key.split('|')
        try:
            ev = json.loads(get(ESPN.format(ko.astimezone(ET).strftime('%Y%m%d')))).get('events', [])
        except Exception:
            continue
        for e in ev:
            c = e['competitions'][0]; tm = {x['homeAway']: x for x in c['competitors']}
            names = lambda x: {norm(x['team'].get(k)) for k in ('location', 'displayName', 'shortDisplayName', 'abbreviation')}
            if norm(home) in names(tm['home']) | names(tm['away']) and norm(away) in names(tm['home']) | names(tm['away']) and half_over(c['status']):
                h1 = sum(sum(float(q.get('value', 0)) for q in (x.get('linescores') or [])[:2]) for x in c['competitors'])
                p['h1'] = h1; p['result'] = 'Under' if h1 < p['line_1h'] else 'Over' if h1 > p['line_1h'] else 'Push'
    done = [p for p in st['paper_1h'].values() if p.get('result')]
    u = sum(p['result'] == 'Under' for p in done); o = sum(p['result'] == 'Over' for p in done)
    st['paper_1h_record'] = dict(under=u, over=o, push=len(done) - u - o, units=round(u - 1.1 * o, 2))
    # ---- absences -> points
    # Dec 21 2026: teams with reported but unconfirmed departures ("unconfirmed" in the file) are never the side an alert backs.
    af = os.path.join(ROOT, 'cfb-data/cfb_absences.json')
    unsure = {x['team'] for x in (json.load(open(af)).get('unconfirmed') or [])} if os.path.exists(af) else set()
    ab = json.load(open(os.path.join(ROOT, 'cfb-data/cfb_absences.json'))).get('absences', []) if os.path.exists(os.path.join(ROOT, 'cfb-data/cfb_absences.json')) else []
    # an injured player with a "back_for" CFP round (first round, quarterfinal, semifinal, title game) only counts for games before it
    RND = ['first round', 'quarterfinal', 'semifinal', 'title game']
    def rnd_of(notes):
        n_ = str(notes or '').lower()
        return 3 if 'national championship' in n_ else 2 if 'semifinal' in n_ else 1 if 'quarterfinal' in n_ else 0
    nxt_r = {}
    for g in sorted(games, key=lambda g: g['ko']):
        if g['ko'] <= now: continue
        for t in (g['row']['home_team'], g['row']['away_team']): nxt_r.setdefault(t, rnd_of(g['notes']))
    def plays(x):
        b = str(x.get('back_for') or '').strip().lower()
        return b in RND and RND.index(b) <= nxt_r.get(x['team'], 0)
    ab = [x for x in ab if not plays(x)]
    # Aidan, Dec 7 2026: "Don't do opt-outs for the playoff games". A team whose next game is a CFP game gets no absences
    # (no Line Shop model move, no opt-out list, no opt-out alert), even if the file lists a player for it.
    cfp_next = {}
    for r in sorted(upcoming, key=lambda r: r['start_date']):
        is_cfp = bool(re.search('Playoff|CFP', r.get('notes', '') or ''))
        for t in (r['home_team'], r['away_team']): cfp_next.setdefault(t, is_cfp)
    ab = [x for x in ab if not cfp_next.get(x['team'])]
    est = {}
    if ab:
        with open('/tmp/oo_in.txt', 'w') as f:
            for x in ab: f.write(f"{x['team']}|{x['player']}|{x.get('reason', '')}\n")
        subprocess.run([sys.executable, os.path.join(ROOT, 'tools/cfb_optouts.py'), str(SEASON), '/tmp/oo_in.txt', '/tmp/oo_out.csv'], check=True, stdout=subprocess.DEVNULL)
        for r in csv.DictReader(open('/tmp/oo_out.csv')): est[r['team']] = r
    # Dec 9 2026 (Aidan: yes, count news that broke before the bowl line opened as already priced). For ALERTS only, value just the
    # absences first reported after the team's bowl line opened (est_new). The Line Shop model move above still uses every absence,
    # because the ratings model itself knows nothing about them. Note: the 2024-25 backtest (19-6 at the open) did not use this filter.
    open_of = {}
    for g in games:
        oa = st['open_at'].get(g['key'])
        if oa:
            for t in (g['row']['home_team'], g['row']['away_team']): open_of.setdefault(t, datetime.fromisoformat(oa))
    seen = lambda x: datetime.fromisoformat(x['first_seen'].replace('Z', '+00:00')) if x.get('first_seen') else now
    ab_new = [x for x in ab if x['team'] in open_of and seen(x) >= open_of[x['team']]]
    est_new = {}
    if ab_new:
        with open('/tmp/oo_new.txt', 'w') as f:
            for x in ab_new: f.write(f"{x['team']}|{x['player']}|{x.get('reason', '')}\n")
        subprocess.run([sys.executable, os.path.join(ROOT, 'tools/cfb_optouts.py'), str(SEASON), '/tmp/oo_new.txt', '/tmp/oo_new.csv'], check=True, stdout=subprocess.DEVNULL)
        for r in csv.DictReader(open('/tmp/oo_new.csv')): est_new[r['team']] = r
    # Dec 9 2026 (Aidan: "check if the news is new"): a team is fresh only if a player who actually COUNTS (a regular who played
    # the team's last game, i.e. in est[team]['counted']) was first reported in the last 24 hours. A newly logged 0-point player, or an
    # old injury (already out before the last game, so already in the opener) can no longer trigger an alert.
    nn = lambda x: re.sub(r'(jr|sr|iii|ii|iv)$', '', norm(x))
    def counted_names(t): return {nn(n) for n in str(est_new.get(t, {}).get('counted') or '').split(', ') if n and n != 'nan'}
    fresh_teams = {x['team'] for x in ab if x.get('first_seen') and now - datetime.fromisoformat(x['first_seen'].replace('Z', '+00:00')) < timedelta(hours=24)
                   and nn(x['player']) in counted_names(x['team'])}
    # ---- Line Shop feed (Aidan, Dec 7 2026: link the opt-out news check to the Line Shop's model lines). For each team's next
    # postseason game: the absences' point value (est_points, same numbers the alerts use) and who is counted. lines.html reads this
    # from the cfb-optout-data branch and moves the CFB model's spread by home est_points - away est_points.
    nxt_game = {}
    for r in sorted(upcoming, key=lambda r: r['start_date']):
        for t in (r['home_team'], r['away_team']): nxt_game.setdefault(t, f"{r['away_team']}|{r['home_team']}")
    keep = ('est_points', 'off_share', 'def_share', 'qb_out', 'counted', 'not_regulars', 'already_out')
    feed = {}
    for t, k in nxt_game.items():
        if t in est:
            side = 'home' if k.split('|')[1] == t else 'away'
            feed.setdefault(k, {})[side] = {f: est[t].get(f) for f in keep}
    st['absence_points'] = dict(updated=now.isoformat(timespec='minutes'), n_absences=len(ab), games=feed)
    # Dec 23 2026 (Aidan): where every remaining bowl/CFP game is played, so the Line Shop can show it before the weekly CFB run
    # has a model line for the game (cfb_model.json only holds that week's games). Same shape as cfb_model.json's `site`.
    try:
        SJ = json.load(open(os.path.join(ROOT, 'cfb-data/sites.json')))
    except Exception as e:
        print('sites.json not read:', e); SJ = {}
    try:
        sys.path.insert(0, os.path.join(ROOT, 'tools')); import cfb_travel; travel = cfb_travel.edge   # distance edge at neutral sites
    except Exception as e:
        print('cfb_travel not loaded:', e); travel = lambda *a: {}
    st['sites'] = {}
    for r in upcoming:
        k = f"{r['away_team']}|{r['home_team']}"
        s = SJ.get('games', {}).get(k) or dict(venue=r.get('venue') or '', event=r.get('notes') or '', neutral=(r.get('neutral_site') or '').lower() == 'true')
        st['sites'][k] = dict(venue=s['venue'], city=s.get('city') or SJ.get('venues', {}).get(s['venue'], ''), event=s.get('event', ''),
                              neutral=bool(s['neutral']), edge_team=None if s['neutral'] else r['home_team'], edge_pts=None,
                              **(travel(s['venue'], r['away_team'], r['home_team']) if s['neutral'] else {}))
    # ---- edges
    for g in games:
        if g['ko'] <= now or g['open'] is None or g['cur'] is None: continue
        hm, aw = g['row']['home_team'], g['row']['away_team']
        eh, ea = float(est_new.get(hm, {}).get('est_points', 0) or 0), float(est_new.get(aw, {}).get('est_points', 0) or 0)
        net = eh - ea; move = g['cur'] - g['open']; left = net - move
        # only the healthier side, only when the market has moved LESS than the absences are worth (under-reaction; the backtest
        # edge). A line that already moved more than est_points is not a bet on the depleted team.
        if abs(eh - ea) < 2.5 or abs(left) < 3.0 or (left > 0) != (net > 0) or not ({hm, aw} & fresh_teams): continue
        side = aw if left > 0 else hm
        if side in unsure: continue
        side_line = -g['cur'] if side == aw else g['cur']
        worst = side_line - (abs(left) - 3.0)   # line at which 3 points of value are left
        prev = [x for x in st['alerts'] if x['key'] == g['key'] and x['side'] == side]
        if prev and abs(left) < max(abs(x['left']) for x in prev) + 2.0: continue
        fmt = lambda v: 'PK' if v == 0 else f'{v:+g}'
        who = lambda t: est_new.get(t, {}).get('counted') or 'none'
        kick = g['ko'].astimezone(ET).strftime('%a %-m/%-d %-I:%M %p ET')
        text = (f"**Opt-out edge: {side} {fmt(side_line)}** ({aw} at {hm}, {g['notes'] or 'bowl'}, {kick})\n"
                f"Out for {hm}: {who(hm)} (~{eh:.1f} pts). Out for {aw}: {who(aw)} (~{ea:.1f} pts).\n"
                f"All reported after the line opened. Line moved {fmt(round(move, 1))} since the {fmt(g['open'])} open (home spread); about {abs(left):.1f} pts not priced yet. "
                f"Bet {side} at {fmt(math.ceil(worst * 2) / 2)} or better, 1 unit.\n"
                f"Small backtest: healthier side 19-6 at the open in 2024-25 bowls (13-12 at the close); speed is the edge. {PAGE}")
        ct = coach_text(hm, aw)
        if post(hook, text + ('\n' + ct if ct else '')):
            st['alerts'].append(dict(key=g['key'], side=side, line=side_line, left=round(left, 1), est_home=eh, est_away=ea, at=now.isoformat(timespec='minutes')))
    # ---- closing lines (last pre-kickoff consensus), alert grading, CFP trend paper tracks
    st.setdefault('close', {}); st.setdefault('cfp_trends', {})
    for g in games:
        if g['ko'] > now and g['cur'] is not None: st['close'][g['key']] = g['cur']
    final = {f"{r['start_date'][:10]}|{r['away_team']}|{r['home_team']}": float(r['home_points']) - float(r['away_points'])
             for r in post_games if r['completed'].lower() == 'true' and r['home_points'] not in ('', 'NA')}
    # Alerts sent before the Dec 9 2026 last-game check, built only on players already out before the team's last regular-season
    # game (already priced in the opener). Kept in the log, marked void, left out of the alert record.
    VOID = {'2026-12-29|Oklahoma State|Clemson': 'Tait Reynolds out since Nov 14 (already priced)',
            '2026-12-26|Virginia|Northwestern': 'Aidan Chiles out since Week 10 (already priced)',
            '2026-12-15|Kennesaw State|Tulsa': 'Baylor Hayes portal plan reported Dec 1, before the bowl line opened',
            '2027-01-02|Memphis|Louisiana Tech': 'Marcus Stokes portal plan reported Dec 1, before the bowl line opened; bowl absence unconfirmed'}
    for a in st['alerts']:
        if a['key'] in VOID and a.get('at', '') < '2026-12-09T23:00': a['result'] = 'void'; a['void_reason'] = VOID[a['key']]
        if a.get('result') or a['key'] not in final: continue
        d, aw, hm = a['key'].split('|'); m = final[a['key']] if a['side'] == hm else -final[a['key']]
        a['result'] = 'W' if m + a['line'] > 0 else 'L' if m + a['line'] < 0 else 'P'
        c = st['close'].get(a['key'])
        if c is not None: a['close'] = c if a['side'] == hm else -c; a['clv'] = round(a['line'] - a['close'], 1)
    gr = [a for a in st['alerts'] if a.get('result') in ('W', 'L', 'P')]
    st['alert_record'] = dict(w=sum(a['result'] == 'W' for a in gr), l=sum(a['result'] == 'L' for a in gr), p=sum(a['result'] == 'P' for a in gr),
                              avg_clv=round(sum(a.get('clv', 0) for a in gr) / len(gr), 2) if gr else None)
    r1 = {r['home_team'] for r in post_games if 'First Round' in (r.get('notes') or '')} | {r['away_team'] for r in post_games if 'First Round' in (r.get('notes') or '')}
    for r in post_games:
        notes = r.get('notes') or ''
        if not re.search('Playoff|CFP', notes): continue
        k = f"{r['start_date'][:10]}|{r['away_team']}|{r['home_team']}"; c = st['close'].get(k)
        if c is None: continue
        bets = []
        if 'Quarterfinal' in notes:
            bye = [x for x in (r['home_team'], r['away_team']) if x not in r1]
            if len(bye) == 1: bets.append(('fade bye team', r['away_team'] if bye[0] == r['home_team'] else r['home_team']))
        if abs(c) >= 7: bets.append(('favorite 7+ (alerted, 1u)', r['home_team'] if c < 0 else r['away_team']))
        for trend, side in bets:
            e = st['cfp_trends'].setdefault(f'{k}|{trend}', dict(trend=trend, side=side, line=(c if side == r['home_team'] else -c)))
            if k in final and not e.get('result'):
                m = final[k] if side == r['home_team'] else -final[k]; e['result'] = 'W' if m + e['line'] > 0 else 'L' if m + e['line'] < 0 else 'P'
    # ---- CFP big-favorite alert (Dec 4 2026 backtest: in CFP games the favorite of 7+ covered 16-9 since 2014, and in conference
    # title games 8-3 since 2022, 24-12 together; final margins in these games run about 1.4-1.6x the closing line, every season
    # tested, while regular-season margins track the line 1:1). Small sample: 1 unit, posted once per game.
    st.setdefault('bigfav_sent', [])
    for g in games:
        if g['ko'] <= now or g['cur'] is None or abs(g['cur']) < 7 or not re.search('Playoff|CFP', g['notes'] or ''): continue
        if g['key'] in st['bigfav_sent']: continue
        hm, aw = g['row']['home_team'], g['row']['away_team']; fav = hm if g['cur'] < 0 else aw; ln = -abs(g['cur'])
        kick = g['ko'].astimezone(ET).strftime('%a %-m/%-d %-I:%M %p ET')
        if post(hook, f"**CFP big favorite: {fav} {ln:g}** ({aw} at {hm}, {g['notes']}, {kick})\n"
                      f"Favorites of 7+ covered 16-9 in CFP games since 2014 and 8-3 in conference title games since 2022 (24-12); "
                      f"big-game margins run about 1.5x the line. Small sample: 1 unit, at -{abs(g['cur']):g} or better (lower number). {PAGE}" + (lambda c: '\n' + c if c else '')(coach_text(hm, aw))):
            st['bigfav_sent'].append(g['key'])
    st['updated'] = now.isoformat(timespec='minutes')
    json.dump(st, open(sout, 'w'), indent=1)
    print(f"{len(games)} postseason games on the board, {len(upcoming)} not played, {len(ab)} absences, {len(st['alerts'])} alerts so far; 1H paper {st['paper_1h_record']}")


if __name__ == '__main__':
    main(sys.argv[1], sys.argv[2])
