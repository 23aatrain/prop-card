"""Discord: moving-cutoff CBB 1H Unders when he can bet them (Aidan, Dec 23 2026: "Yes. Send bet in discord when bettable").

One message a game, sent in the last LEAD minutes before tip, because the backtest used the last pregame lines and openers lost. A play is
sent when FanDuel, BetMGM, Caesars or theScore passes the moving cutoff on its own lines and the best number is -130 or better. Those
went 267-169 (61.2%, +13.4%), 72-49 this season. Plays only Fanatics starts stay on the page but aren't sent: at Fanatics' number they
lost (he only wants bets that look profitable). Massachusetts teams only at Novig (Dec 1 2026). Units only, no dollars.
Sent games are kept in halves.json "alerts" so nothing posts twice.       python3 tools/cbb_1h_alerts.py --test"""
import sys, os, math
from datetime import timedelta
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

LEAD, SKIP, UNITS = 45, 'Fanatics', '0.5 unit'


def floor_line(M, q):
    """Lowest 1H number that still passes against the play's full-game total and spread (or the pick itself, when Novig's price made a lower one better)."""
    n = math.ceil(round((M.normal(q['sp']) + M.OVER) * q['fg'] * 2, 6)) / 2
    return min(n, q['l'])


def bettable(M, g):
    import cbb_novig as V
    from cbb_bet_alerts import is_ma
    q = M.pick(M_C(), 'mv', g['mk'])
    if not q or not [b for b in q['trig'] if b != SKIP]: return None
    ma = is_ma(*(t.get(k) for t in (g.get('th') or {}, g.get('ta') or {}) for k in ('location', 'full_name', 'short_name')))
    if ma and q['bk'] != 'Novig':
        O = [(l, o) for l, o in g['mk'].get(V.KEY) or [] if l >= floor_line(M, q) - 1e-9 and V.be(o) <= V.be(V.MAXP) + 1e-9]
        if not O: return None
        l, o = max(O, key=lambda x: x[0] * V.PT - V.be(x[1])); q = q | dict(l=l, od=o, bk='Novig', ok=True)
    return q | dict(ma=ma) if q['ok'] else None


def M_C():
    import cbb_halves as C
    return C


def text(C, M, g, q, rec):
    n = lambda v: f'{v:g}'; od = f"{q['od']:+d}"; tip = g['t'].astimezone(C.ET).strftime('%I:%M %p').lstrip('0')
    f = floor_line(M, q); r = rec or {}
    return (f"**CBB bet: 1st half Under {n(q['l'])} ({od}) at {q['bk']}**\n{g['a']} @ {g['h']}, tip {tip} ET\n"
            f"Take it at {n(f)} or higher, -130 or better. Size: {UNITS}.\n"
            f"Why: the first half is priced at {100 * q['sh']:.1f}% of the {n(q['fg'])} total. Normal for a {n(abs(q['sp']))}-point spread is {100 * M.normal(q['sp']):.1f}%."
            + ("\nMassachusetts team: Novig only." if q.get('ma') else '')
            + ("\nCheck that Novig has enough available at that price." if q['bk'] == 'Novig' else '')
            + f"\nMoving cutoff paper record: {r.get('w', 0)}-{r.get('l', 0)}")


def run(C, S, games, now, hook=None):
    import cbb_halves_more as M
    from cbb_bet_alerts import post
    hook = hook or ('dry' if os.environ.get('DRY_RUN') else os.environ.get('DISCORD_WEBHOOK', '').strip()); A = S.setdefault('alerts', {}); n = 0
    for i in [i for i, x in A.items() if now - C.parse_t(x['t']) > timedelta(days=3)]: del A[i]
    if not hook: print('DISCORD_WEBHOOK is not set'); return 0
    for g in games:
        if g['id'] in A or g['status'] not in ('scheduled', 'time-tbd') or not timedelta(0) < g['t'] - now <= timedelta(minutes=LEAD): continue
        q = bettable(M, g)
        if q and post(hook, text(C, M, g, q, (S.get('mv') or {}).get('rec'))): A[g['id']] = dict(t=C.iso(g['t']), at=C.iso(now), l=q['l'], od=q['od'], bk=q['bk']); n += 1
    return n


def test():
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
    ts = {'4620': bk(150, 73, -3)}; n, t, S = go(gm(ts)); assert n == 1 and 'Under 73 (-110) at theScore' in t and '72 or higher' in t and '$' not in t and 'tip 7:00 PM ET' in t
    assert go(gm(ts), near, S)[0] == 0 and go(gm(ts), tip - timedelta(hours=2))[0] == 0 and go(gm(ts), tip + timedelta(minutes=1))[0] == 0 and go(gm(ts, st='inprogress'))[0] == 0   # once; not early; not after tip
    assert go(gm({'2988': bk(150, 73, -3)}))[0] == 0 and go(gm({'4620': bk(150, 73, -3, -140)}))[0] == 0 and go(gm({'4620': bk(150, 71, -3)}))[0] == 0                      # Fanatics alone; price; doesn't pass
    assert 'at Fanatics' in go(gm({'4620': bk(150, 73, -3), '2988': bk(150, 74, -3)}))[1]                                                                                        # its number is fine once another book passes
    assert go(gm(ts, 'Boston College'))[0] == 0; G = gm(ts, 'Boston College'); G[0]['mk'][V.KEY] = [(73.0, -112)]; n, t, _ = go(G); assert n == 1 and 'at Novig' in t and 'Novig only' in t
    print('cbb_1h_alerts: all checks passed')


if __name__ == '__main__': test()
