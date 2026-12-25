"""Slow-book alert for college bowl spreads, PAPER ONLY (Aidan, Dec 21 2026: "Can you notice spread movement to get ahead of it?" /
"Yes and send discord").

Every ~4 minutes in bowl season (.github/workflows/cfb-slow-books.yml):
  1. Reads every bowl/CFP spread at the eight sportsbooks on Action Network's feed, Novig and Kalshi (tools/arb_scan.py does the reading).
  2. Market = the middle of the books' main spreads. Its changes are kept, so a move can be measured over the last 6 hours.
  3. Alert when the market moved 1.5+ points inside 6 hours AND one of his books still offers the side the money went to at 1+ point
     better than the middle of the OTHER books, at -120 or better, seen twice about 40 seconds apart, before kickoff.
  4. The alert says how much of the move since the opener the logged absences explain (absence_points on the cfb-optout-data branch).
  5. Every alert goes in a paper log and is graded: closing line value (alert line vs the market at kickoff) and the result.
Why: 516 bowls 2012-25, the side a 5+ point move went to was 39-13 at the opener but 33-20 at the close (30-25 at the same book's close).
There is no free history of lines between open and close, so this rule is NOT backtested; closing line value is the test.
Known trap: a lone lagging book is often Action Network's feed being old, not a real price (Dec 1 2026, Fanatics). So: Fanatics is logged
but never posted by itself, a book whose feed hasn't changed on any bowl for 12 hours is skipped, and the alert says to open the app.
Units only, no dollar amounts.

usage: python3 tools/cfb_slow_books.py STATE_JSON   (DISCORD_WEBHOOK env; unset or 'dry' prints)  |  --test (offline checks)
"""
import csv, io, json, os, statistics, sys, time
from datetime import timedelta

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import arb_scan as A
import cfb_optout_alerts as O

BOARD = f'{A.AN}/ncaaf?bookIds={",".join(A.BOOKS)}&periods=event&season={O.SEASON}&week=1&seasonType=post'
OPTOUT = 'https://raw.githubusercontent.com/23aatrain/prop-card/cfb-optout-data/state.json'
WINDOW = timedelta(hours=6)
MOVE = 1.5          # market move inside WINDOW
BEHIND = 1.0        # how much better the slow book's number is than the rest
MAX_COST = 120 / 220 + 1e-6   # -120 or better, fees in
MIN_OTHERS = 4      # other sources with a spread
OLD_FEED = timedelta(hours=12)
FEED_LAGS = {'Fanatics'}
RECHECK = 40


def main_lines(g):
    """{book: home spread}: each source's most even spread."""
    out = {}
    for bk in {o['bk'] for o in g['offers'] if o['mk'] == 'sp'}:
        o = min((o for o in g['offers'] if o['mk'] == 'sp' and o['bk'] == bk), key=lambda o: (abs(o['c'] - .515), abs(o['ln'])))
        if abs(o['c'] - .515) < .06: out[bk] = o['ln'] if o['sd'] == 'b' else -o['ln']
    return out


def collect(now):
    """{game id: game with offers}, errors. Bowl and CFP games that haven't started."""
    games, errs = {}, []
    for g in A.get(BOARD).get('games') or []:
        try:
            st = A.parse_t(g['start_time'])
            ta = next(t for t in g['teams'] if t['id'] == g['away_team_id']); tb = next(t for t in g['teams'] if t['id'] == g['home_team_id'])
        except Exception: continue
        if st <= now + A.MIN_LEAD or g.get('status') in ('complete', 'inprogress', 'cancelled', 'postponed'): continue
        gid = str(g['id']); games[gid] = {'id': gid, 'lg': 'ncaaf', 'st': st, 'ta': ta, 'tb': tb, 'offers': A.an_offers(dict(g, lg='ncaaf'))}
    try:
        for gid, eid in A.match_novig(games, A.novig_list('ncaaf')).items():
            try: games[gid]['offers'] += A.novig_offers(games[gid], A.novig_book(eid))
            except Exception: pass
    except Exception as e: errs.append(f'Novig: {e}')
    try:
        acc = {}
        for k in ('GAME', 'SPREAD'): A.kalshi_rows(A.kalshi_series('ncaaf', k), k, acc)
        for g in games.values():
            s = A.match_kalshi(g, acc)
            if s: g['offers'] += A.kalshi_offers(g, acc[s])
    except Exception as e: errs.append(f'Kalshi: {e}')
    for g in games.values(): A.drop_outliers(g)
    return games, errs


def note_feeds(feeds, gid, mains, now):
    """Remembers when each sportsbook's number last changed on any bowl."""
    for bk, v in mains.items():
        f = feeds.setdefault(bk, {'last': {}, 'changed': A.iso(now)})
        if gid in f['last'] and f['last'][gid] != v: f['changed'] = A.iso(now)
        f['last'][gid] = v


def biggest_move(hist, cur, now):
    """Largest move into today's market number inside WINDOW: (points, from). hist = [[iso, home spread], ...], changes only."""
    cut = now - WINDOW; inside = [v for t, v in hist if A.parse_t(t) >= cut]; before = [v for t, v in hist if A.parse_t(t) < cut]
    vals = before[-1:] + inside
    if not vals: return 0.0, cur
    frm = max(vals, key=lambda v: abs(cur - v))
    return cur - frm, frm


def slow_offers(g, mains, move, feeds, now):
    """His books still giving the side the money went to a better number than everyone else."""
    sd = 'a' if move > 0 else 'b'; out = []          # home spread going up = money on the away team
    ma = A.is_ma(g['ta']) or A.is_ma(g['tb'])        # Massachusetts teams: Novig only
    for bk in sorted(A.MINE & {o['bk'] for o in g['offers']}):
        if ma and bk != 'Novig': continue
        rest = [v for b, v in mains.items() if b != bk]
        if len(rest) < MIN_OTHERS: continue
        med = statistics.median(rest); fair = med if sd == 'b' else -med
        if sum(abs(v - med) <= .5 for v in rest) < len(rest) * .6: continue      # the others don't agree yet
        f = feeds.get(bk)
        if bk not in A.FEE and f and now - A.parse_t(f['changed']) > OLD_FEED: continue
        of = [o for o in g['offers'] if o['mk'] == 'sp' and o['bk'] == bk and o['sd'] == sd and o['ln'] >= fair + BEHIND and o['c'] <= MAX_COST]
        if of:
            o = max(of, key=lambda o: (o['ln'], -o['c']))
            out.append({'bk': bk, 'ln': o['ln'], 'am': o['am'] if 'am' in o else A.american(o['c']), 'fair': fair, 'gap': round(o['ln'] - fair, 2)})
    return sd, sorted(out, key=lambda x: (x['bk'] in FEED_LAGS, -x['gap']))


def pts(v): return 'PK' if v == 0 else f'{v:+g}'


def news_text(g, cur, opt):
    """How much of the move since the opener the logged absences explain."""
    for key, op in (opt.get('opens') or {}).items():
        _, aw, hm = key.split('|')
        if op is None: continue
        if O.team_match(g['tb'], hm) and O.team_match(g['ta'], aw): h = cur
        elif O.team_match(g['tb'], aw) and O.team_match(g['ta'], hm): h = -cur
        else: continue
        if key.split('|')[0] < (g['st'] - timedelta(days=2)).strftime('%Y-%m-%d'): continue
        p = ((opt.get('absence_points') or {}).get('games') or {}).get(f'{aw}|{hm}') or {}
        e = {s: float((p.get(s) or {}).get('est_points') or 0) for s in ('home', 'away')}
        total = h - op; expl = e['home'] - e['away']; left = round(total - expl, 1)
        who = '; '.join(f'{t}: {(p.get(s) or {}).get("counted")}' for s, t in (('home', hm), ('away', aw)) if (p.get(s) or {}).get('counted') not in (None, '', 'nan'))
        unc = [f'{x["player"]} ({x["team"]})' for x in opt.get('unconfirmed') or [] if x['team'] in (aw, hm)]
        t = f'Since the open: {hm} {pts(op)} to {pts(h)}. Logged absences are worth about {abs(expl):.1f} pts' + (f' toward {hm if expl < 0 else aw}' if abs(expl) >= .05 else '') + (f' ({who})' if who else '') + '.'
        if abs(left) >= 3: t += f' **About {abs(left):.1f} pts unexplained: check the news.**'
        if unc: t += f' Unconfirmed: {", ".join(unc[:4])}' + (f' +{len(unc) - 4} more' if len(unc) > 4 else '') + '.'
        ct = O.coach_text(aw, hm) if hasattr(O, 'coach_text') else ''
        return t + ('\n' + ct if ct else '')
    return 'No opener on file for this game.'


def record(log):
    d = [x for x in log if x.get('clv') is not None]
    if not d: return 'Paper record: none graded yet.'
    w, l = sum(x.get('result') == 'W' for x in d), sum(x.get('result') == 'L' for x in d)
    return f'Paper record: beat the close {sum(x["clv"] > 0 for x in d)} of {len(d)}, average {sum(x["clv"] for x in d) / len(d):+.1f} pts, {w}-{l}.'


def alert_text(g, sd, slow, move, frm, cur, news, log):
    side = A.long_name(g, g['ta'] if sd == 'a' else g['tb']); s = 1 if sd == 'b' else -1; b = slow[0]
    when = g['st'].astimezone(A.ET).strftime('%a %-m/%-d %-I:%M %p ET')
    t = f'🐢 **Slow book (paper only): {side} {pts(b["ln"])} at {b["bk"]}** {b["am"]:+d}\n{A.long_name(g, g["ta"])} vs {A.long_name(g, g["tb"])}, {when}\n'
    t += f'Market went from {side} {pts(s * frm)} to {pts(s * cur)} in the last 6 hours; the other books are around {pts(b["fair"])}.\n'
    if slow[1:]: t += 'Also behind: ' + ', '.join(f'{x["bk"]} {pts(x["ln"])} ({x["am"]:+d})' for x in slow[1:]) + '\n'
    return t + news + '\n' + f'Tracking only, not a proven bet. A lone lagging number is often an old feed, so check that {b["bk"]} really has it. ' + record(log)


def grade(st, now):
    todo = [x for x in st['log'] if not x.get('result') and A.parse_t(x['st']) < now - timedelta(hours=3)]
    if not todo: return
    rows = [r for r in csv.DictReader(io.StringIO(O.get(O.SCHED).decode())) if r['season_type'] != 'regular' and r['completed'].lower() == 'true' and r['home_points'] not in ('', 'NA')]
    for x in todo:
        for r in rows:
            if abs((A.parse_t(r['start_date']) - A.parse_t(x['st'])).total_seconds()) > 36 * 3600: continue
            h, a = r['home_team'], r['away_team']; m = float(r['home_points']) - float(r['away_points'])
            if O.team_match(x['side'], h) and O.team_match(x['opp'], a): pass
            elif O.team_match(x['side'], a) and O.team_match(x['opp'], h): m = -m
            else: continue
            x['margin'] = m; x['result'] = 'W' if m + x['line'] > 0 else 'L' if m + x['line'] < 0 else 'P'


def run(path):
    try: st = json.load(open(path))
    except Exception: st = {}
    for k, v in (('hist', {}), ('feeds', {}), ('log', []), ('close', {})): st.setdefault(k, v)
    hook = (os.environ.get('DISCORD_WEBHOOK') or 'dry').strip(); now = A.now_utc()
    games, errs = collect(now); cand = []
    for gid, g in games.items():
        mains = main_lines(g); note_feeds(st['feeds'], gid, {b: v for b, v in mains.items() if b not in A.FEE}, now)
        if len(mains) < MIN_OTHERS: continue
        cur = statistics.median(mains.values()); h = st['hist'].setdefault(gid, []); move, frm = biggest_move(h, cur, now)
        if not h or h[-1][1] != cur: h.append([A.iso(now), cur])
        st['close'][gid] = cur
        if abs(move) >= MOVE and slow_offers(g, mains, move, st['feeds'], now)[1]: cand.append((gid, move, frm))
    posted = 0
    if cand:
        time.sleep(RECHECK); now = A.now_utc(); fresh, e2 = collect(now); errs += e2
        try: opt = json.loads(O.get(OPTOUT + f'?t={int(time.time())}'))
        except Exception as e: opt = {}; errs.append(f'opt-out state: {e}')
        try: opt['unconfirmed'] = json.load(open(os.path.join(O.ROOT, 'cfb-data/cfb_absences.json'))).get('unconfirmed') or []
        except Exception: pass
        for gid, move, frm in cand:
            g = fresh.get(gid)
            if not g: continue
            first = {x['bk'] for x in slow_offers(games[gid], main_lines(games[gid]), move, st['feeds'], now)[1]}
            mains = main_lines(g)
            if len(mains) < MIN_OTHERS: continue
            cur = statistics.median(mains.values())
            if abs(cur - frm) < MOVE or (cur - frm) * move < 0: continue
            sd, slow = slow_offers(g, mains, move, st['feeds'], now); slow = [x for x in slow if x['bk'] in first]
            if not slow: continue
            prev = [x for x in st['log'] if x['gid'] == gid and x['sd'] == sd]
            real = [x for x in slow if x['bk'] not in FEED_LAGS]     # a lone Fanatics number is logged, not posted
            if prev and (abs(cur - prev[-1]['mkt']) < MOVE) and not (real and not prev[-1]['posted']): continue
            T = g['ta'] if sd == 'a' else g['tb']; U = g['tb'] if sd == 'a' else g['ta']; b = slow[0]
            keep = lambda t: {k: t.get(k) for k in ('location', 'display_name', 'full_name', 'abbr', 'short_name')}
            news = news_text(g, cur, opt)
            ok = bool(real) and A.post(hook, alert_text(g, sd, slow, move, frm, cur, news, st['log'])); posted += ok
            st['log'].append({'gid': gid, 'sd': sd, 'side': keep(T), 'opp': keep(U), 'st': A.iso(g['st']), 'at': A.iso(now), 'line': b['ln'], 'am': b['am'], 'bk': b['bk'],
                              'slow': slow, 'frm': frm, 'mkt': cur, 'news': news, 'posted': ok})
    for x in st['log']:                                       # closing line value once the game has started
        if x.get('clv') is None and A.parse_t(x['st']) <= now and x['gid'] in st['close']:
            c = st['close'][x['gid']]; x['close'] = c if x['sd'] == 'b' else -c; x['clv'] = round(x['line'] - x['close'], 2)
    try: grade(st, now)
    except Exception as e: errs.append(f'grading: {e}')
    if not st.get('hello') and games and A.post(hook, f'🐢 **Slow-book tracker is on (paper only).** Watching {len(games)} bowl spreads about every 4 minutes. '
                                                'It posts when the market moves 1.5+ points within 6 hours and one of your books is still 1+ point behind.'): st['hello'] = A.iso(now)
    st.update(updated=A.iso(now), games=len(games), errors=errs[:8], record=record(st['log']))
    st['market'] = {gid: {'game': f'{A.long_name(g, g["ta"])} vs {A.long_name(g, g["tb"])}', 'home': main_lines(g)} for gid, g in games.items()}
    json.dump(st, open(path, 'w'), separators=(',', ':'), ensure_ascii=False)
    print(f'{A.iso(now)}: {len(games)} games, {sum(len(v["home"]) for v in st["market"].values())} spreads, {len(cand)} candidates, {posted} posted, {len(st["log"])} logged, errors {errs[:4]}')


def test():
    T = lambda loc, nick, ab, i: {'id': i, 'location': loc, 'display_name': nick, 'full_name': f'{loc} {nick}', 'abbr': ab}
    now = A.now_utc()
    def game(lines, ta=T('Louisville', 'Cardinals', 'LOU', 1), tb=T('Auburn', 'Tigers', 'AUB', 2)):
        return {'id': '1', 'lg': 'ncaaf', 'st': now + timedelta(days=3), 'ta': ta, 'tb': tb,
                'offers': [x for b, (v, oh) in lines.items() for x in (A.offer_us(b, 'sp', 'b', v, oh), A.offer_us(b, 'sp', 'a', -v, -110))]}
    L = {'DraftKings': (-5, -110), 'bet365': (-5, -110), 'BetRivers': (-5, -110), 'Caesars': (-5, -110), 'FanDuel': (-3, -110), 'Fanatics': (-3, -110)}
    g = game(L); m = main_lines(g); assert m['FanDuel'] == -3 and statistics.median(m.values()) == -5
    h = [[A.iso(now - timedelta(hours=9)), -3], [A.iso(now - timedelta(hours=2)), -4]]
    assert biggest_move(h, -5, now) == (-2, -3)
    assert biggest_move([[A.iso(now - timedelta(hours=30)), -1], [A.iso(now - timedelta(hours=20)), -5]], -5, now)[0] == 0   # old news isn't a move
    sd, s = slow_offers(g, m, -2, {}, now); assert sd == 'b' and [x['bk'] for x in s] == ['FanDuel', 'Fanatics'] and s[0]['gap'] == 2
    assert not slow_offers(g, m, 2, {}, now)[1]                                                  # wrong direction
    assert not slow_offers(game({**L, 'FanDuel': (-3, -135), 'Fanatics': (-5, -110)}), m, -2, {}, now)[1]            # price too steep
    old = {'FanDuel': {'last': {}, 'changed': A.iso(now - timedelta(hours=13))}}; assert [x['bk'] for x in slow_offers(g, m, -2, old, now)[1]] == ['Fanatics']
    up = game({b: (-v, o) for b, (v, o) in L.items()}); sd, s = slow_offers(up, main_lines(up), 2, {}, now); assert sd == 'a' and s[0]['ln'] == -3 and s[0]['fair'] == -5
    bc = game(L, tb=T('Boston College', 'Eagles', 'BC', 3)); assert not slow_offers(bc, main_lines(bc), -2, {}, now)[1]
    opt = {'opens': {'2099-01-01|Louisville|Auburn': -1.5}, 'absence_points': {'games': {'Louisville|Auburn': {'away': {'est_points': '8.1', 'counted': 'Lincoln Kienholz'}}}}}
    n = news_text(g, -7.5, opt); assert 'unexplained' not in n and '8.1 pts toward Auburn' in n, n
    n2 = news_text(g, -7.5, {**opt, 'absence_points': {}}); assert '6.0 pts unexplained' in n2, n2
    print(alert_text(g, 'b', slow_offers(g, m, -2, {}, now)[1], -2, -3, -5, n, [])); print('all checks passed')


if __name__ == '__main__':
    test() if '--test' in sys.argv else run(sys.argv[1] if len(sys.argv) > 1 else 'slow.json')
