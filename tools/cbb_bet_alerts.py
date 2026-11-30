"""Discord alert when a college basketball model edge becomes a bet (Aidan, Nov 29 2026: "have it be in GitHub and send me an alert via
discord if a new bet is profitable").

A BET (CBB Team Grades rule, Nov 29 2026) = one of the morning run's model edges (cbb-data/edges.json: 4+ points off the opener or 5+ off
the current consensus, spread under 20) where at least one profitable CBB analyst (experts.json "cbb": Action Network and SportsLine,
up on 50+ CBB picks) has a spread pick on the same side and none is on the other side. Picks: Action Network's public picks (the same
feed the Line Shop reads) and, if the SL_URL and SL_KEY secrets are set, SportsLine picks from Aidan's private sheet through his Apps
Script. One Discord message per new bet, only before tip-off, never repeated. Units only, no dollars.
Run every 5 minutes by .github/workflows/cbb-alerts.yml.

usage: python3 tools/cbb_bet_alerts.py <state.json in> <state.json out>   (DRY_RUN=1 prints instead of posting)
       python3 tools/cbb_bet_alerts.py --test   posts one labelled test message with a live count of the analyst picks it can see"""
import json, os, re, sys, time, unicodedata, urllib.request, urllib.parse
from datetime import datetime, timezone, timedelta

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ET = timezone(timedelta(hours=-5))
AN_PICKS = 'https://api.actionnetwork.com/web/v2/scoreboard/picks/ncaab?date={}'
AN_BOARD = 'https://api.actionnetwork.com/web/v2/scoreboard/ncaab?bookIds=15,30&division=D1&date={}'   # full slate (the picks feed lists only games with AN picks)
PAGE = 'https://aatrain23.github.io/prop-card/cbb-grades.html#edges'
ALIAS = {'app state': 'appalachian state', 'ul monroe': 'louisiana monroe', 'uconn': 'connecticut', 'umass': 'massachusetts',
         'unc greensboro': 'north carolina greensboro', 'uic': 'illinois chicago', 'ole miss': 'mississippi', 'pitt': 'pittsburgh',
         'uncw': 'north carolina wilmington', 'utsa': 'texas san antonio', 'utep': 'texas el paso', 'fiu': 'florida international'}


def norm(s):
    s = unicodedata.normalize('NFKD', str(s or '').lower())
    s = ''.join(c for c in s if not unicodedata.combining(c)).replace('&', ' and ')
    s = re.sub(r'\s+', ' ', re.sub(r"[^a-z0-9 ]", ' ', re.sub(r"['’.]", '', s))).strip()
    s = ALIAS.get(s, s)
    return re.sub(r'\bsaint\b', 'st', re.sub(r'\bstate\b', 'st', s)).replace(' ', '')


def same(a, b):
    a, b = norm(a), norm(b)
    return bool(a) and bool(b) and (a == b or a.startswith(b) or b.startswith(a))


def team_is(t, name):
    # exact (normalized) names only, so 'Texas' never matches 'Texas State' or 'Texas Tech'
    x = norm(name)
    if not x or not t: return False
    fn, dn = str(t.get('full_name') or ''), str(t.get('display_name') or '')
    school = fn[:-len(dn)] if dn and fn.endswith(dn) else ''
    return any(norm(v) == x for v in (t.get('location'), t.get('display_name'), t.get('full_name'), t.get('abbr'), t.get('short_name'), school))


def get(url):
    for i in range(3):
        try:
            req = urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0 (cbb-alerts)'})
            with urllib.request.urlopen(req, timeout=40) as r:
                return json.loads(r.read())
        except Exception:
            if i == 2: raise
            time.sleep(3)


def post(hook, text):
    if hook == 'dry':
        print('----\n' + text); return True
    data = json.dumps({'content': text[:1990], 'allowed_mentions': {'parse': []}}).encode()
    req = urllib.request.Request(hook, data=data, headers={'Content-Type': 'application/json', 'User-Agent': 'cbb-alerts (prop-card, 1.0)'})
    for i in range(3):
        try:
            urllib.request.urlopen(req, timeout=30).read(); return True
        except urllib.error.HTTPError as e:
            if e.code == 429: time.sleep(float(json.loads(e.read() or b'{}').get('retry_after', 2)) + .5); continue
            print('discord error', e.code); return False
        except Exception as e:
            print('discord error', e); time.sleep(2)
    return False


def expert_names():
    E = json.load(open(os.path.join(ROOT, 'experts.json'))).get('cbb') or {}
    ok = {k: {n for n, v in E.get(k, {}).items() if v.get('ok')} for k in ('an', 'sl')}
    users = {u: n for u, n in E.get('an_users', {}).items()}
    return ok, users


def ekey(s):
    s = unicodedata.normalize('NFKD', str(s or '')).encode('ascii', 'ignore').decode()
    return re.sub(r'[^a-z0-9]', '', s.lower())


def fetch_picks(now):
    """Profitable analysts' spread picks for today and tomorrow: (games, picks, sl_status)."""
    ok, users = expert_names()
    sl_status = 'not set up'
    slc = {'rows': 0, 'ncaab_spread': 0, 'kept_expert': 0, 'parsed': 0, 'game_found': 0}
    games, picks = [], []
    for d in (0, 1):
        day = (now.astimezone(ET) + timedelta(days=d)).strftime('%Y%m%d')
        try: j = get(AN_PICKS.format(day))
        except Exception as e: print('AN picks failed', day, e); continue
        for g in j.get('games') or []:
            games.append(g)
            T = {t['id']: t for t in g.get('teams') or []}
            for e in g.get('experts') or []:
                name = (e.get('name') or e.get('username') or '').strip(); u = str(e.get('username') or '').lower()
                k = users.get(u) or ekey(name)
                if k not in ok['an']: continue
                for p in e.get('picks') or []:
                    if p.get('game_id') != g['id'] or p.get('is_live') or not str(p.get('type', '')).startswith('spread_'): continue
                    if p.get('period') and p['period'] != 'game': continue
                    if g.get('start_time') and p.get('created_at') and p['created_at'] > g['start_time']: continue
                    if T.get(p.get('side_id')): picks.append((g['id'], name + ' (AN)', T[p['side_id']]))
        # add the rest of the day's games, so SportsLine picks and model edges on games without AN picks can still be matched
        try:
            have = {g['id'] for g in games}; bj = get(AN_BOARD.format(day)); bg = bj.get('games') or []
            add = [g for g in bg if g.get('id') not in have and g.get('teams')]; games.extend(add)
            print('AN scoreboard', day, len(bg), 'games')
        except Exception as e: print('AN scoreboard failed', day, e)
    sl_url, sl_key = os.environ.get('SL_URL', '').strip(), os.environ.get('SL_KEY', '').strip()
    if sl_url and sl_key:
        try:
            j = get(sl_url + ('&' if '?' in sl_url else '?') + 'action=sl&key=' + urllib.parse.quote(sl_key))
            for p in j.get('picks') or []:
                slc['rows'] += 1
                if p.get('league') != 'ncaab' or p.get('market') != 'Point Spread': continue
                slc['ncaab_spread'] += 1
                if ekey(p.get('expert')) not in ok['sl']: continue
                slc['kept_expert'] += 1
                m = re.match(r'^(.*?)\s+([+-]\d+(?:\.\d+)?|PK)\s+[+-]\d{3,}$', p.get('pick') or '', re.I)
                if not m: continue
                slc['parsed'] += 1
                g = next((g for g in games if any(team_is(t, p.get('away_nick')) for t in g['teams']) and any(team_is(t, p.get('home_nick')) for t in g['teams'])), None)
                if g: slc['game_found'] += 1
                else: print('SL pick with no game:', p.get('away_nick'), '@', p.get('home_nick'))
                # pick labels are often abbreviated ("Montana St.", "N. Mex. St."): exact name first, then the looser match between this game's two teams
                side = g and (next((t for t in g['teams'] if team_is(t, m.group(1))), None)
                              or next((t for t in g['teams'] if any(same(t.get(k), m.group(1)) for k in ('location', 'short_name', 'abbr', 'full_name'))), None))
                if side: picks.append((g['id'], p['expert'] + ' (SL)', side))
            sl_status = 'ok'
        except Exception as e: print('SL picks failed', e); sl_status = f'failed ({type(e).__name__})'
    fetch_picks.sl_counts = slc
    return games, picks, sl_status


def main(sp, op):
    hook = 'dry' if os.environ.get('DRY_RUN') else os.environ.get('DISCORD_WEBHOOK', '').strip()
    try: state = json.load(open(sp))
    except Exception: state = {}
    state.setdefault('sent', {})
    try: edges = json.load(open(os.path.join(ROOT, 'cbb-data', 'edges.json')))
    except Exception: edges = []
    now = datetime.now(timezone.utc)
    today = now.astimezone(ET).strftime('%Y-%m-%d')
    # keep sent keys for a week
    state['sent'] = {k: v for k, v in state['sent'].items() if v >= (now - timedelta(days=7)).strftime('%Y-%m-%d')}
    if not hook:
        json.dump(state, open(op, 'w')); print('DISCORD_WEBHOOK secret is not set'); return
    if not edges:
        json.dump(state, open(op, 'w')); print('no model edges'); return
    games, picks, sl_status = fetch_picks(now)
    sent = 0
    for x in edges:
        g = next((g for g in games if (lambda T: T.get(g['away_team_id']) and T.get(g['home_team_id']) and (
            (team_is(T[g['away_team_id']], x['away']) and team_is(T[g['home_team_id']], x['home'])) or
            (team_is(T[g['away_team_id']], x['home']) and team_is(T[g['home_team_id']], x['away']))))({t['id']: t for t in g['teams']})), None)
        if not g or g.get('status') not in (None, 'scheduled'): continue
        if g.get('start_time') and g['start_time'] <= now.strftime('%Y-%m-%dT%H:%M:%S'): continue
        on = [(n, t) for gid, n, t in picks if gid == g['id']]
        with_ = sorted({n for n, t in on if team_is(t, x['side'])}); against = sorted({n for n, t in on if not team_is(t, x['side'])})
        if not with_ or against: continue
        key = f"{x.get('date') or today}|{x['away']}|{x['home']}|{x['kind']}"
        if key in state['sent']: continue
        ln = lambda v: 'PK' if v == 0 else f"{v:+g}"
        tip = datetime.fromisoformat(g['start_time'].replace('Z', '+00:00')).astimezone(ET).strftime('%-I:%M %p ET')
        text = (f"**CBB bet: {x['side']} {ln(x['side_line'])}** ({x['away']} {'vs' if x.get('neutral') else '@'} {x['home']}, {tip})\n"
                f"Model edge {x['edge']:.1f} pts vs the {'opener' if x['kind'] == 'open' else 'current line'}; blend line {x['home']} {ln(x['model_home_line'])} "
                f"(mine {ln(x['mine_line'])}, Torvik {ln(x['tv_line']) if x.get('tv_line') is not None else '-'}).\n"
                f"With it: {', '.join(with_)}. 1 unit. {PAGE}")
        if post(hook, text):
            state['sent'][key] = today; sent += 1
    state['updated'] = now.isoformat()
    json.dump(state, open(op, 'w'))
    print(f'{len(edges)} model edges; {len(picks)} profitable-analyst spread picks; {sent} alerts sent')


def test_alert():
    """Post one clearly-labelled test message, with a live count of the picks the alert job can see right now."""
    hook = 'dry' if os.environ.get('DRY_RUN') else os.environ.get('DISCORD_WEBHOOK', '').strip()
    if not hook: print('DISCORD_WEBHOOK secret is not set'); sys.exit(1)
    now = datetime.now(timezone.utc)
    try: edges = json.load(open(os.path.join(ROOT, 'cbb-data', 'edges.json')))
    except Exception: edges = []
    games, picks, sl_status = fetch_picks(now)
    an = [n for _, n, _ in picks if n.endswith('(AN)')]; sl = [n for _, n, _ in picks if n.endswith('(SL)')]
    who = sorted(set(an + sl))
    text = (f"**TEST: CBB bet alerts are connected** (not a bet)\n"
            f"Live check {now.astimezone(ET).strftime('%-I:%M %p ET')}: {len(games)} games in the Action Network feed today/tomorrow; "
            f"{len(an)} Action Network and {len(sl)} SportsLine spread picks by profitable analysts"
            f"{' (' + ', '.join(who[:8]) + ')' if who else ''}. SportsLine sheet: {sl_status}. "
            f"SportsLine funnel: {getattr(fetch_picks, 'sl_counts', {})}. Model edges today: {len(edges)}. {PAGE}")
    ok = post(hook, text)
    print(text); print('posted' if ok else 'POST FAILED')
    sys.exit(0 if ok else 1)


if __name__ == '__main__':
    if len(sys.argv) > 1 and sys.argv[1] == '--test':
        test_alert()
    else:
        main(sys.argv[1], sys.argv[2])
