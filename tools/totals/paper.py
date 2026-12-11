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
usage: python3 tools/totals/paper.py <model_totals.json> <data dir with an_games.json.gz> <cbb-data/paper_totals.json>"""
import json, gzip, sys, os
from datetime import datetime, timedelta, timezone
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
from cbb_bet_alerts import norm, team_is, get, AN_LINES, ET

EDGE = 3.0
V2 = json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'v2_coef.json')))
RULE = ("Totals model v2 (no player-absence inputs): pace, efficiency, 3-point rate and shooting, free-throw rate, recent results vs the close, rest and schedule, "
        "predicting where the opening total is off. Pick = 3+ points off the opener, December on, both teams 8+ games. Tested blind on 2024-25 and 2025-26: "
        "57.7% at the opener, 52.7% against the close, line moved its way 2.0 pts on average. Paper only, not a bet.")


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


def main(mp, dd, pp):
    try: P = json.load(open(pp))
    except Exception: P = {}
    bets = {b['key']: b for b in P.get('bets') or []}
    now = datetime.now(timezone.utc)
    try: MT = json.load(open(mp))
    except Exception as e: print('model totals unavailable', e); MT = {}
    rows = [m for m in MT.get('games') or [] if m.get('ok') and m.get('total') is not None and str(m.get('date', ''))[5:7] != '11'
            and m.get('start') and datetime.fromisoformat(m['start'].replace('Z', '+00:00')) > now]
    board = []
    for d in (0, 1, 2):
        try: board += get(AN_LINES.format((now.astimezone(ET) + timedelta(days=d)).strftime('%Y%m%d'))).get('games') or []
        except Exception as e: print('AN lines failed', d, e)
    added = 0
    for m in rows:
        k = f"{m['date']}|{m['away']}|{m['home']}"
        if k in bets: continue
        g = None
        for x in board:
            T = {t['id']: t for t in x.get('teams') or []}; h, a = T.get(x.get('home_team_id')), T.get(x.get('away_team_id'))
            if h and a and ((team_is(h, m['home']) and team_is(a, m['away'])) or (team_is(h, m['away']) and team_is(a, m['home']))): g = x; break
        if not g or g.get('status') not in (None, 'scheduled'): continue
        opn = tot(g, 30)
        if opn is None or not m.get('v2'): continue
        pr = v2_pred(m, opn)
        if abs(pr) < EDGE: continue
        sg = 1 if pr > 0 else -1
        bets[k] = dict(key=k, date=m['date'], start=m.get('start'), away=m['away'], home=m['home'], neutral=bool(m.get('neutral')), an_id=g['id'],
                       side='Over' if sg > 0 else 'Under', line=opn, model_total=round(opn + pr, 1), base_total=round(m['total'], 1), edge=round(abs(pr), 1), model='v2',
                       cons_at_log=tot(g, 15), logged=now.isoformat(), final=None, close=None, result='', result_close='', clv_pts=None)
        added += 1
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
    new = {'rule': RULE, 'record': R, 'bets': B}
    if new != {k: P.get(k) for k in ('rule', 'record', 'bets')}:
        new['updated'] = now.isoformat(); json.dump(new, open(pp, 'w'), indent=0)
    print('paper totals', len(B), 'tracked,', added, 'added today;', R)


if __name__ == '__main__':
    main(*sys.argv[1:4])
