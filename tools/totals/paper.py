"""Paper totals from the totals model (Aidan, Dec 10 2026: "Can we track over/unders regularly on there based on your model? Not just
players sitting out"). PAPER ONLY, NOT BETS: totals stay information only (Dec 4 2026), no Discord alerts, nothing on the card.

Model v2 (Aidan, Dec 11 2026: "build and use a model based on things other than players sitting out"): a ridge model
(tools/totals/v2_coef.json) predicts the final total minus Action Network's opening total (book 30) from the tempo x efficiency
model's total and pace, both teams' 3-point attempt rate, 3-point % for and against (and last-3-game luck), free-throw rate, pace
mismatch, recent overs/unders against the close, rest, games played, season day and neutral site. Pick = 3+ points predicted off
the opener, December on, both teams 8+ games ("ok"). Tested blind (fit on one season, tested on the other, 2024-25 and 2025-26):
550-404 (57.7%) at the opener, 501-449 (52.7%) against the close, average CLV +2.0 points. Logged once, the first run that sees it,
on the predicted side, at the opener's number, with the consensus total at the time. Graded two ways once final: at the opener's number
(what the rule was built on) and against the closing consensus total (the honest test: the backtest went ~49-50% there).
Units only, at -110. Writes cbb-data/paper_totals.json.

ONLY BETTABLE PICKS (Aidan, Dec 18 2026: "I don't want you to have bets in the tracked totals unless I could have bet them"): a pick is
tracked only once the cbb-alerts Action found one of his books (or Novig) at the opener's number or better at a price better than -115
and sent the Discord alert (state.json "total_alerts", model "v2"). It is logged at the alert's number, price and book, and graded there.
Picks that never reached a bettable number are not tracked; earlier ones were moved to "excluded" (kept for reference, never counted).
usage: python3 tools/totals/paper.py <model_totals.json> <data dir with an_games.json.gz> <cbb-data/paper_totals.json> [state.json]"""
import json, gzip, sys, os
from datetime import datetime, timedelta, timezone
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
from cbb_bet_alerts import norm, team_is, get, AN_LINES, ET

EDGE = 3.0
V2 = json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'v2_coef.json')))
RULE = ("Totals model v2 (no player-absence inputs): pace, efficiency, 3-point rate and shooting, free-throw rate, recent results vs the close, rest and schedule, "
        "predicting where the opening total is off. Pick = 3+ points off the opener, December on, both teams 8+ games. Tested blind on 2024-25 and 2025-26: "
        "57.7% at the opener, 52.7% against the close, line moved its way 2.0 pts on average. Tracked only when one of your books had the opener's number or better "
        "at a price better than -115 (the Discord alert), at that number and price. Paper only, not a bet.")


def v2_pred(m, opn):
    x = dict(m.get('v2') or {}); x['diff'] = (x.get('raw_total') if x.get('raw_total') is not None else m['total']) - opn; x['open'] = opn
    return V2['intercept'] + sum(c * (((x.get(f) if x.get(f) is not None else md)) - mu) / sd
                                 for f, c, mu, sd, md in zip(V2['features'], V2['coef'], V2['mu'], V2['sd'], V2['median']))


def tot(g, book, side='over'):
    ev = ((g.get('markets') or {}).get(str(book)) or {}).get('event') or {}
    o = next((o for o in ev.get('total') or [] if not o.get('is_live') and o.get('side') == side and o.get('value') is not None), None)
    return None if o is None else float(o['value'])


def grade(final, line, sg):
    if final is None or line is None: return ''
    d = (final - line) * sg
    return 'Win' if d > 0 else 'Loss' if d < 0 else 'Push'


def rec(G, k):
    w = sum(b.get(k) == 'Win' for b in G); l = sum(b.get(k) == 'Loss' for b in G); p = sum(b.get(k) == 'Push' for b in G)
    return dict(w=w, l=l, p=p, units=round(w - 1.1 * l, 2))


# Picks with no Discord alert that he still got at the opener's number at a price better than -115 (from his CBB bet card): bettable.
# Akron @ Buffalo was logged 3 minutes before the v2 alerts started on Dec 15 2026; he bet Over 140.5 -110 at Caesars.
BET_ANYWAY = {'2026-12-16|Akron|Buffalo': dict(line=140.5, odds=-110, book='Caesars')}


def alert_key(a):
    return (a.get('date'), frozenset((norm(a.get('away')), norm(a.get('home')))))


def main(mp, dd, pp, sp=None):
    try: P = json.load(open(pp))
    except Exception: P = {}
    bets = {b['key']: b for b in P.get('bets') or []}
    excluded = {b['key']: b for b in P.get('excluded') or []}
    now = datetime.now(timezone.utc)
    # ONLY BETTABLE PICKS (Dec 18 2026): the v2 Discord alerts are the picks he could have bet
    try: S = json.load(open(sp)) if sp else None
    except Exception as e: print('state unavailable', e); S = None
    if S is None:   # without the alert state nothing can be checked: keep the file as it is (grading still runs below)
        print('no alert state: no new picks this run'); ALERTS = None
    else:
        ALERTS = {}
        for a in S.get('total_alerts') or []:
            if a.get('model') == 'v2' and a.get('market', 'total') == 'total': ALERTS.setdefault(alert_key(a), a)
        for k, b in list(bets.items()):   # drop tracked picks that never got an alert (never at a bettable number)
            a = ALERTS.get(alert_key(b))
            if a is None and k in BET_ANYWAY:
                a = dict(side_line=BET_ANYWAY[k]['line'], best_odds=BET_ANYWAY[k]['odds'], best_book=BET_ANYWAY[k]['book'], at='on his bet card')
            if a is None:
                b['excluded_reason'] = ('before the v2 alerts started (Dec 15 2026): bettability unknown' if b['date'] < '2026-12-16'
                                        else 'never at a bettable number (no book at the opener or better at a price better than -115)')
                excluded[k] = bets.pop(k)
            elif b.get('alert_at') is None:   # re-log at the alert's number and price, and grade it there
                b.update(open_total=b['line'], line=float(a['side_line']), odds=a.get('best_odds'), book=a.get('best_book'), alert_at=a.get('at'))
                if b.get('final') is not None:
                    sg = 1 if b['side'] == 'Over' else -1; b['result'] = grade(b['final'], b['line'], sg)
                    if b.get('close') is not None: b['clv_pts'] = round((b['close'] - b['line']) * sg, 1)
        for a in ALERTS.values():   # every v2 alert is tracked, from the alert itself (also after tip-off)
            k = f"{a['date']}|{a['away']}|{a['home']}"
            if k in bets or any(alert_key(b) == alert_key(a) for b in bets.values()): continue
            sg = 1 if a['side'].lower() == 'over' else -1
            bets[k] = dict(key=k, date=a['date'], start=a.get('start'), away=a['away'], home=a['home'], neutral=bool(a.get('neutral')), an_id=a.get('an_id'),
                           side=a['side'].capitalize(), line=float(a['side_line']), odds=a.get('best_odds'), book=a.get('best_book'), open_total=a.get('open_total'),
                           model_total=a.get('model_total'), edge=a.get('edge'), model='v2', alert_at=a.get('at'), logged=now.isoformat(),
                           final=None, close=None, result='', result_close='', clv_pts=None)
    # (Dec 18 2026) the old logging, every v2 pick at Action Network's opener whether or not a book had it, is gone
    # grade from Action Network's finals and closing consensus totals (this run's an_games pull)
    try: A = json.load(gzip.open(os.path.join(dd, 'an_games.json.gz'), 'rt'))
    except Exception as e: print('an_games unavailable', e); A = []
    byid = {g['id']: g for g in A}
    for b in bets.values():
        if b['result']: continue
        g = byid.get(b.get('an_id'))
        if g is None:
            c = [g for g in A if g['day'] == b['date'] and {norm(g.get('home')), norm(g.get('away'))} == {norm(b['home']), norm(b['away'])}]
            g = c[0] if len(c) == 1 else None
        if not g or g.get('status') != 'complete' or g.get('hp') is None or g.get('ap') is None: continue
        sg = 1 if b['side'] == 'Over' else -1
        cl = (g.get('close') or {}).get('over'); close = cl[0] if cl else (g.get('latest') or [None])[0]
        b['final'] = g['hp'] + g['ap']; b['result'] = grade(b['final'], b['line'], sg)
        if close is not None:
            b['close'] = close; b['result_close'] = grade(b['final'], close, sg); b['clv_pts'] = round((close - b['line']) * sg, 1)
    B = sorted(bets.values(), key=lambda b: (b['date'], b.get('start') or '', b['key']))
    G = [b for b in B if b['result']]; C = [b for b in G if b.get('clv_pts') is not None]
    R = dict(at_open=rec(G, 'result'), vs_close=rec([b for b in G if b.get('result_close')], 'result_close'), open=len(B) - len(G),
             clv_n=len(C), clv_avg=round(sum(b['clv_pts'] for b in C) / len(C), 2) if C else None, clv_beat=sum(b['clv_pts'] > 0 for b in C),
             overs=rec([b for b in G if b['side'] == 'Over'], 'result'), unders=rec([b for b in G if b['side'] == 'Under'], 'result'))
    X = sorted(excluded.values(), key=lambda b: (b['date'], b.get('start') or '', b['key']))
    new = {'rule': RULE, 'record': R, 'bets': B, 'excluded': X}
    if new != {k: P.get(k) for k in ('rule', 'record', 'bets', 'excluded')}:
        new['updated'] = now.isoformat(); json.dump(new, open(pp, 'w'), indent=0)
    print('paper totals', len(B), 'tracked (bettable only),', len(X), 'excluded;', R)


if __name__ == '__main__':
    main(*sys.argv[1:5])
