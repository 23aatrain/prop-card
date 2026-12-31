"""OFF since Dec 31 2026 (Aidan: "Turn off alerts for 1h CBB bets and let's track it as paper for rest of season"). ON = False: nothing below is
sent (bets, check messages, early looks, Fanatics only, flat 48%). The paper records in halves.json go on as before.

Discord: moving-cutoff CBB 1H Unders when he can bet them (Aidan, Dec 23 2026: "Yes. Send bet in discord when bettable").

One message a game, sent in the last LEAD minutes before tip, because the backtest used the last pregame lines and openers lost. A play is
sent when FanDuel, BetMGM, Caesars or theScore passes the moving cutoff on its own lines and the best number is -130 or better. Those
went 267-169 (61.2%, +13.4%), 72-49 this season. Massachusetts teams only at Novig (Dec 1 2026). Units only, no dollars.
BETS ONLY since Dec 23 2026 (Aidan: "Can you only send what is profitable and is a bet"): EXTRAS = False turns off the two messages below.
Two more messages, neither called a bet (Aidan, Dec 23 2026, after Georgetown-UConn passed at Fanatics at 12:24 and was gone by 1:20:
"Yes. Can do fanatics only too"):
  early look      once a game, the first time it passes at any of his books before the LEAD window, 8 AM to midnight ET. Early numbers have
                  no backtest beyond the openers, which lost 4.1%.
  Fanatics only   once a game, in the LEAD window, when only Fanatics still passes. Its number went 84-80 (-4%) in the backtest.
Flat 48% too since Dec 29 2026 (Aidan: "Also turn on flat 48 betting"): when the moving cutoff has no bet on a game but FanDuel, BetMGM, Caesars
or theScore prices its first half at 48%+ of its own total, that Under is sent, marked "flat 48% only". One bet a game either way. The plays
this adds went only 243-215 (53.1%, -1.3%) in the backtest without stale-looking lines (252-212, +1.1% with them) and the message says so; plays both rules like went 188-125 (60.1%, +11.3%).
FLAT = False turns it off, and it has been off since that evening.
Stale lines (Aidan, Dec 29 2026: "Make sure the lines aren't stale"): the feed is taken to have no line age, so fresh() drops a book that sits alone
away from the rest, before anything is judged: 1H total OFF1+ points over the middle of 3+ other books with none within a point of it, or full-game
total OFFG+ away on the same terms. Novig is a live exchange price and isn't dropped. Messages give the time the lines were read.
Backtest with those lines out: moving cutoff 250-162 (60.7%, +12.5%), from 267-169.
Check this line (Aidan, Dec 29 2026, after NC State-Miami FL at theScore's 74.5: "Yes can you send that type of alert"): once a game, in the LEAD
window, when dropping a stale-looking book is the only thing that stopped a bet. Says to open that book's app, never calls it a bet. Not for
Fanatics or Massachusetts teams (Novig only). A real bet message still goes out if the game passes later. CHECKS = False turns it off.
Sent games are kept in halves.json "alerts" (bets), "check", "early" and "fan" so nothing posts twice.       python3 tools/cbb_1h_alerts.py --test"""
import sys, os, math, statistics, urllib.parse
from datetime import timedelta
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

LEAD, SKIP, UNITS = 45, 'Fanatics', '0.5 unit'
ON = False       # every 1H message: off for the rest of the 2026-27 season, paper only (Dec 31 2026)
EXTRAS = False   # early looks and Fanatics-only notices
CHECKS = True    # "check this line" messages for stale-looking books
FLAT = False     # flat 48% plays the moving cutoff doesn't send: off since the evening of Dec 29 2026 (-1.3% without stale-looking lines)


OFF1, OFFG = 1.5, 3.0


def alone(v, o, off, up=False):
    """True when v is off+ points from the middle of 3+ other books and no other book is within a point of it."""
    if len(o) < 3 or min(abs(v - x) for x in o) <= 1: return False
    d = v - statistics.median(o)
    return (d if up else abs(d)) >= off - 1e-9


def fresh(C, M, mk):
    """(markets without books that look stale, names dropped)."""
    L = {b: x for b in C.CLOSERS for x in [M.book_lines(C, mk or {}, b)] if x}; out = []
    for b, x in L.items():
        o = [y for c, y in L.items() if c != b]
        if alone(x['u'][0], [y['u'][0] for y in o], OFF1, True) or alone(x['fg'], [y['fg'] for y in o], OFFG): out.append(b)
    return {k: v for k, v in (mk or {}).items() if k not in out}, [C.BOOKS.get(b, b) for b in out]


def floor_line(M, q):
    """Lowest 1H number that still passes against the play's full-game total and spread (or the pick itself, when Novig's price made a lower one better)."""
    if q.get('flat'): return min(math.ceil(round(M.SHARE * q['fg'] * 2, 6)) / 2, q['l'])
    n = math.ceil(round((M.normal(q['sp']) + M.OVER) * q['fg'] * 2, 6)) / 2
    return min(n, q['l'])


def flat_pick(M, g):
    """Flat 48% play, or None. A book besides Fanatics has to pass at a playable price; the bet goes on the best number at any of his books or Novig."""
    import cbb_novig as V
    C = M_C(); ok = lambda o: C.cost(o) <= C.cost(M.MAXP) + 1e-9
    Q = [(n, L) for b, n in C.BOOKS.items() for L in [M.book_lines(C, g['mk'], b)] if L and L['sh'] >= M.SHARE - 1e-9 and ok(L['u'][1])]
    if not [n for n, _ in Q if n != SKIP]: return None
    v = lambda l, o: l * V.PT - V.be(o)
    n, L = max(Q, key=lambda x: (x[1]['u'][0], -C.cost(x[1]['u'][1])))
    q = dict(l=L['u'][0], od=L['u'][1], bk=n, by=n, fg=L['fg'], sh=L['sh'], sp=L['sp'], ok=True, trig=[x for x, _ in Q], flat=True)
    O = [(*B['u'], x) for b, x in C.BOOKS.items() for B in [M.book_lines(C, g['mk'], b)] if B and abs(B['u'][0] - q['l']) <= V.NEAR and ok(B['u'][1])]
    l, o, x = max(O, key=lambda y: v(y[0], y[1]))
    if v(l, o) > v(q['l'], q['od']) + 1e-9: q |= dict(l=l, od=o, bk=x)
    return V.better(q, g['mk'])


def playable(M, g, flat=False):
    import cbb_novig as V
    from cbb_bet_alerts import is_ma
    q = flat_pick(M, g) if flat else M.pick(M_C(), 'mv', g['mk'])
    if not q: return None
    ma = is_ma(*(t.get(k) for t in (g.get('th') or {}, g.get('ta') or {}) for k in ('location', 'full_name', 'short_name')))
    if ma and q['bk'] != 'Novig':
        O = [(l, o) for l, o in g['mk'].get(V.KEY) or [] if l >= floor_line(M, q) - 1e-9 and V.be(o) <= V.be(V.MAXP) + 1e-9]
        if not O: return None
        l, o = max(O, key=lambda x: x[0] * V.PT - V.be(x[1])); q = q | dict(l=l, od=o, bk='Novig', ok=True)
    return q | dict(ma=ma, fan=not [b for b in q['trig'] if b != SKIP]) if q['ok'] else None


def offers(C, M, g, q):
    """Every number that is still a bet at his books and Novig, best first (Aidan, Dec 23 2026: "give which book to bet it at similar to other messages")."""
    import cbb_novig as V
    f = floor_line(M, q); O = [] if q.get('ma') else [(*L['u'], n) for b, n in C.BOOKS.items() for L in [M.book_lines(C, g['mk'], b)] if L]
    O += [(l, o, 'Novig') for l, o in g['mk'].get(V.KEY) or [] if abs(l - q['l']) <= V.NEAR]
    O = sorted([o for o in O if o[0] >= f - 1e-9 and V.be(o[1]) <= V.be(M.MAXP) + 1e-9], key=lambda o: (o != (q['l'], q['od'], q['bk']), V.be(o[1]) - o[0] * V.PT)); seen = set(); out = []
    for o in O:
        if o[2] not in seen: seen.add(o[2]); out.append(o)
    return out[:5]


def add_link(C, g, q):
    """Opens Potential bets with the add-to-card form filled in. Everything it needs is in the link, so it works even after the play stops passing."""
    n = lambda t, full: (t or {}).get('location') or full
    v = [C.iso(g['t']), n(g.get('ta'), g['a']), n(g.get('th'), g['h']), f"{q['l']:g}", str(q['od']), q['bk'], f"{q['fg']:g}", f"{100 * q['sh']:.1f}"]
    if q.get('flat'): v.append('flat')
    return 'https://23aatrain.github.io/prop-card/cbb-bets.html#add1h=' + '~'.join(urllib.parse.quote(x, safe='') for x in v)


def books_line(q, games):
    """How many books pass, what that did in the backtest, and the live paper record of plays like it."""
    if q.get('flat'): return f"Books passing: {', '.join(q['trig'])} ({len(q['trig'])}). The moving cutoff doesn't like this one. Plays like it went 243-215 (53.1%, -1.3%) in the backtest, about break-even."
    P = q.get('ps') or q['trig']; many = len(P) > 1; D = [x for x in (games or {}).values() if x.get('r') and x.get('ps') and (len(x['ps']) > 1) == many]; c = lambda r: sum(x['r'] == r for x in D)
    return (f"Books passing: {', '.join(P)} ({len(P)}). " + ('Plays with 2+ books went 110-54 (67.1%)' if many else 'Plays with only one book went 149-109 (57.8%)')
            + f" in the backtest, {c('W')}-{c('L')} live on paper.")


def M_C():
    import cbb_halves as C
    return C


def text(C, M, g, q, rec, kind='bet', now=None, games=None):
    n = lambda v: f'{v:g}'; od = f"{q['od']:+d}"; tip = g['t'].astimezone(C.ET).strftime('%I:%M %p').lstrip('0')
    f = floor_line(M, q); r = rec or {}; d = (g['t'].astimezone(C.ET).date() - now.astimezone(C.ET).date()).days if now else 0
    from cbb_bet_alerts import risk
    if kind != 'bet':
        mid = M.middle(C, 'mv', g['mk']); fan = q['fan']
        head = 'Early look, not a bet yet' if kind == 'early' else 'Fanatics only, not a regular bet'
        why = [f"Passing at {' and '.join(q['trig'])}" + (f". Middle of the books: {n(mid)}." if mid is not None else '.')]
        if kind == 'early': why.append('Early numbers are untested. You get another message near tip if it still passes.')
        if fan: why.append("Fanatics' number lost about 4% in the backtest (84-80).")
        return (f"**{head}: 1st half Under {n(q['l'])} ({od}) at {q['bk']}**\n{g['a']} @ {g['h']}, tip {'tomorrow ' if d == 1 else ''}{tip} ET\n" + '\n'.join(why)
                + f"\nIt stops passing below {n(f)}." + ("\nMassachusetts team: Novig only." if q.get('ma') else ''))
    return (f"**CBB bet{' (flat 48% only)' if q.get('flat') else ''}: 1st half Under {n(q['l'])} ({od}) at {q['bk']}**\n{g['a']} @ {g['h']}, tip {tip} ET\n"
            f"Best now: {' · '.join(f'{b} {n(l)} ({o:+d})' for l, o, b in offers(C, M, g, q))}.\n"
            f"Risk {risk(.5, q['od']):.2f}u to win 0.5u at {q['bk']}'s {od}. Take it at {n(f)} or higher, -130 or better.\n"
            f"Why: {q.get('by') or q['trig'][0]} prices the first half at {100 * q['sh']:.1f}% of its {n(q['fg'])} total. "
            + ('The flat rule plays 48% or more.' if q.get('flat') else f"Normal for a {n(abs(q['sp']))}-point spread is {100 * M.normal(q['sp']):.1f}%.")
            + ("\nMassachusetts team: Novig only." if q.get('ma') else '')
            + ("\nCheck that Novig has enough available at that price." if q['bk'] == 'Novig' else '')
            + (f"\nLines read {now.astimezone(C.ET).strftime('%I:%M %p').lstrip('0')} ET. Check the number is still up before betting." if now else '')
            + f"\n{books_line(q, games)}\n{'Flat 48%' if q.get('flat') else 'Moving cutoff'} paper record: {r.get('w', 0)}-{r.get('l', 0)}\n[Add to bet card](<{add_link(C, g, q)}>)")


def suspect(C, M, g, old):
    """The play a stale-looking book would have made (g has every book's lines), at that book's own number, or None."""
    q = playable(M, g)
    if not q or q['fan'] or q.get('ma'): return None
    O = [(L['u'][0], -C.cost(L['u'][1]), n, L) for b, n in C.BOOKS.items() if n in old and n in q['trig'] and n != SKIP
         for L in [M.book_lines(C, g['mk'], b)] if L and C.cost(L['u'][1]) <= C.cost(M.MAXP) + 1e-9]
    if not O: return None
    l, _, n, L = max(O, key=lambda x: x[:2])
    return q | dict(l=l, od=L['u'][1], bk=n, by=n, fg=L['fg'], sh=L['sh'], sp=q['sp'] if L['sp'] is None else L['sp'])


def check_text(C, M, g, q, now):
    from cbb_bet_alerts import risk
    n = lambda v: f'{v:g}'; t = lambda d: d.astimezone(C.ET).strftime('%I:%M %p').lstrip('0')
    X = [L for b in C.CLOSERS if C.BOOKS.get(b, b) != q['bk'] for L in [M.book_lines(C, g['mk'], b)] if L]
    h, f = (statistics.median(x['u'][0] for x in X), statistics.median(x['fg'] for x in X))
    return (f"**Check {q['bk']}, may be an old line: 1st half Under {n(q['l'])} ({q['od']:+d})**\n{g['a']} @ {g['h']}, tip {t(g['t'])} ET\n"
            f"{q['bk']} shows {n(q['l'])} for the first half and {n(q['fg'])} for the game. The middle of the other books is {n(h)} and {n(f)}.\n"
            f"Bet it only if {q['bk']}'s app really has 1st half Under {n(floor_line(M, q))} or higher at -130 or better, with the full game at {n(q['fg'])} or lower. If not, skip it.\n"
            f"If it's there: risk {risk(.5, q['od']):.2f}u to win 0.5u at {q['od']:+d}.\n"
            f"Lines read {t(now)} ET. No other book makes this a bet.\n[Add to bet card](<{add_link(C, g, q)}>)")


def run(C, S, games, now, hook=None):
    if not ON: return 0
    import cbb_halves_more as M
    from cbb_bet_alerts import post
    hook = hook or ('dry' if os.environ.get('DRY_RUN') else os.environ.get('DISCORD_WEBHOOK', '').strip()); A = S.setdefault('alerts', {}); n = 0
    for D in (A, S.setdefault('early', {}), S.setdefault('fan', {}), S.setdefault('check', {})):
        for i in [i for i, x in D.items() if now - C.parse_t(x['t']) > timedelta(days=3)]: del D[i]
    if not hook: print('DISCORD_WEBHOOK is not set'); return 0
    for g in games:
        i, left = g['id'], g['t'] - now
        if i in A or g['status'] not in ('scheduled', 'time-tbd') or left <= timedelta(0): continue
        near = left <= timedelta(minutes=LEAD)
        if not near and (i in S['early'] or now.astimezone(C.ET).hour < 8): continue
        mk, old = fresh(C, M, g['mk'])
        if old: print('looks stale, ignored:', ', '.join(old), g['a'], '@', g['h'])
        g0 = g; g = g | dict(mk=mk); q = playable(M, g)
        if FLAT and near and (not q or q['fan']): q = playable(M, g, True) or q          # moving cutoff first; one bet a game
        if CHECKS and near and old and (not q or q['fan']) and i not in S['check']:
            try:
                x = suspect(C, M, g0, old)
                if x and post(hook, check_text(C, M, g0, x, now)): S['check'][i] = dict(t=C.iso(g['t']), at=C.iso(now), l=x['l'], od=x['od'], bk=x['bk']); n += 1
            except Exception as e: print('check message failed', g['a'], repr(e))   # never stops the real bets
        if not q: continue
        kind = 'early' if not near else 'fan' if q['fan'] else 'bet'; log = {'early': S['early'], 'fan': S['fan'], 'bet': A}[kind]
        if i in log or (kind != 'bet' and not EXTRAS): continue
        if post(hook, text(C, M, g, q, S.get('rec') if q.get('flat') else (S.get('mv') or {}).get('rec'), kind, now, (S.get('mv') or {}).get('games'))): log[i] = dict(t=C.iso(g['t']), at=C.iso(now), l=q['l'], od=q['od'], bk=q['bk'], **(dict(flat=1) if q.get('flat') else {})); n += 1
    return n


def test():
    global EXTRAS, FLAT, ON
    live, ON = ON, True
    EXTRAS = FLAT = True
    import cbb_halves as C, cbb_halves_more as M, cbb_novig as V, io, contextlib
    from datetime import datetime, timezone
    def bk(fg, h1, sp, u=-110): return {'event': dict(total=[dict(side='over', value=fg, odds=-110, is_live=False)], spread=[dict(side='home', value=sp, is_live=False)]), 'firsthalf': dict(total=[dict(side='under', value=h1, odds=u, is_live=False)])}
    gm = lambda mk, h='Duke', st='scheduled': C.read(dict(games=[dict(id=1, start_time='2026-12-24T00:00:00Z', status=st, home_team_id=1, away_team_id=2, teams=[dict(id=1, full_name=h, location=h), dict(id=2, full_name='UNC', location='UNC')], boxscore={}, markets=mk)]))
    tip = datetime(2026, 12, 24, tzinfo=timezone.utc); near = tip - timedelta(minutes=30)
    def go(G, now=near, S=None):
        S = {} if S is None else S; f = io.StringIO()
        with contextlib.redirect_stdout(f): n = C_run(C, S, G, now)
        return n, f.getvalue(), S
    C_run = lambda *a: run(*a, hook='dry')
    ts = {'4620': bk(150, 73, -3)}; n, t, S = go(gm(ts)); assert n == 1 and 'Under 73 (-110) at theScore' in t and '72 or higher' in t and 'Best now: theScore 73 (-110).' in t and 'Risk 0.55u to win 0.5u' in t and '#add1h=2026-12-24T00%3A00%3A00Z~UNC~Duke~73~-110~theScore~150~48.7>)' in t and '$' not in t and 'tip 7:00 PM ET' in t
    assert go(gm(ts), near, S)[0] == 0 and go(gm(ts), tip + timedelta(minutes=1))[0] == 0 and go(gm(ts, st='inprogress'))[0] == 0   # once; not early; not after tip
    fa = {'2988': bk(150, 73, -3), '69': bk(150, 71, -3)}; n, t, S = go(gm(fa), tip - timedelta(hours=3)); assert n == 1 and 'Early look, not a bet yet' in t and 'at Fanatics' in t and '84-80' in t and 'Middle of the books: 72' in t and 'below 72' in t
    assert go(gm(fa), tip - timedelta(hours=2), S)[0] == 0; n, t, _ = go(gm(fa), near, S); assert n == 1 and 'Fanatics only, not a regular bet' in t and 'CBB bet' not in t and go(gm(fa), near, S)[0] == 0
    n, t, _ = go(gm(ts), near, S); assert n == 1 and '**CBB bet' in t                                                    # another book passes later: the real bet still goes out
    assert go(gm(ts), tip - timedelta(hours=14))[0] == 0 and 'tip tomorrow 7:00 PM' in go(gm(ts), tip - timedelta(hours=20))[1]   # 5 AM is quiet; 11 PM the night before isn't
    assert go(gm({'4620': bk(150, 73, -3, -140)}))[0] == 0 and go(gm({'4620': bk(150, 71, -3)}))[0] == 0                      # Fanatics alone; price; doesn't pass
    assert 'at Fanatics' in go(gm({'4620': bk(150, 73, -3), '2988': bk(150, 74, -3)}))[1]                                                                                        # its number is fine once another book passes
    assert go(gm(ts, 'Boston College'))[0] == 0; G = gm(ts, 'Boston College'); G[0]['mk'][V.KEY] = [(73.0, -112)]; n, t, _ = go(G); assert n == 1 and 'at Novig' in t and 'Novig only' in t
    EXTRAS = False                                                                                                           # what runs live: bets only
    assert go(gm(ts), tip - timedelta(hours=3))[0] == 0 and go(gm(fa), tip - timedelta(hours=3))[0] == 0 and go(gm(fa))[0] == 0
    n, t, _ = go(gm(ts)); assert n == 1 and '**CBB bet' in t
    n, t, _ = go(gm({'4620': bk(150, 73, -3), '69': bk(150, 72, -3, -105), '75': bk(150, 71, -3), '49': bk(150, 73, -3, -150)})); assert 'Best now: theScore 73 (-110) · FanDuel 72 (-105).' in t, t   # below the cutoff or too expensive: left out
    n, t, _ = go(gm({'4620': bk(150, 73, -3), '69': bk(150, 70, -3)}))
    assert 'Books passing: theScore (1). Plays with only one book went 149-109' in t, t
    n, t, _ = go(gm({'4620': bk(150, 73, -3), '68': bk(150, 73, -3)}), near, {'mv': {'games': {'a': dict(r='W', ps=['x', 'y']), 'b': dict(r='L', ps=['x']), 'c': dict(r='L')}}})
    assert 'Books passing: theScore, DraftKings (2). Plays with 2+ books went 110-54 (67.1%) in the backtest, 1-0 live on paper.' in t and 'DraftKings 73' not in t, t
    # flat 48% (Dec 29 2026): 73.5/150.5 = 48.8% passes flat at a 25-point spread but not the moving cutoff (49.0%)
    fl = {'4620': bk(150.5, 73.5, -25)}; n, t, S = go(gm(fl)); assert n == 1 and '**CBB bet (flat 48% only): 1st half Under 73.5 (-110) at theScore**' in t and 'Take it at 72.5 or higher' in t and '243-215' in t and '~flat>)' in t and 'Flat 48% paper record' in t, t
    assert S['alerts']['1']['flat'] == 1 and go(gm(fl), near, S)[0] == 0 and go(gm(fl), tip - timedelta(hours=3))[0] == 0
    assert go(gm({'2988': bk(150.5, 73.5, -25)}))[0] == 0 and go(gm({'4620': bk(150.5, 73.5, -25, -140)}))[0] == 0      # Fanatics alone; price
    assert 'flat' not in go(gm(ts))[1] and go(gm(fl, 'Boston College'))[0] == 0                                         # moving cutoff wins; Massachusetts only at Novig
    n, t, _ = go(gm(fl | {'69': bk(151.5, 74, -25)})); assert n == 1 and 'Under 74 (-110) at FanDuel' in t, t
    # stale: theScore alone at 74.5 with three others at 71.5 is ignored; two books at 74.5, or only two others, count as real
    o3 = {b: bk(153.5, 71.5, -10.5) for b in ('69', '68', '79')}; st = {'4620': bk(153.5, 74.5, -10.5)}
    n, t, S = go(gm(st | o3)); assert n == 1 and 'looks stale, ignored: theScore' in t and '**CBB bet' not in t and not S['alerts'], t
    assert '**Check theScore, may be an old line: 1st half Under 74.5 (-110)**' in t and 'middle of the other books is 71.5 and 153.5' in t and 'Under 74.5 or higher' in t and '153.5 or lower' in t and '$' not in t, t

    assert go(gm(st | o3), near, S)[0] == 0 and go(gm(st | o3), tip - timedelta(hours=3))[0] == 0                          # once; only near tip
    n, t, _ = go(gm(st | o3 | {'75': bk(153.5, 74.5, -10.5)}), near, S); assert n == 1 and '**CBB bet' in t                  # another book passes later: the real bet goes out
    assert go(gm({'2988': bk(153.5, 74.5, -10.5)} | o3))[0] == 0 and go(gm(st | o3, 'Boston College'))[0] == 0 and go(gm({'4620': bk(153.5, 74.5, -10.5, -140)} | o3))[0] == 0   # Fanatics; Massachusetts; price
    assert go(gm(st | o3 | {'75': bk(153.5, 74.5, -10.5)}))[0] == 1 and go(gm(st | {b: o3[b] for b in ('69', '68')}))[0] == 1
    n, t, _ = go(gm({'4620': bk(147, 71.5, -10.5)} | o3)); assert n == 1 and '**Check theScore' in t and '147 or lower' in t; assert 'Lines read 6:30 PM ET' in go(gm(ts))[1]               # old full-game total
    FLAT = False; assert go(gm(fl))[0] == 0; FLAT = True
    ON = False; assert go(gm(ts))[:2] == (0, '') and go(gm(st | o3))[:2] == (0, ''); ON = live                                 # switched off: no bets, no check messages
    print('cbb_1h_alerts: all checks passed')


if __name__ == '__main__': test()
