"""Log and grade spread model v2's paper picks (Aidan, Dec 23 2026: "look to improve the spread bets and track it like you do for model V2").
PAPER ONLY: no card entry, no change to his real spread bets. Four rules since the evening of Dec 23 2026 (field "rule": both4, both, v2, cur4;
see spread_v2_watch); both4 picks also go to Discord. A game can be in several rules, so the rules' records are never added together.

Like totals v2, only picks he could have bet are tracked: spread_v2_watch() in tools/cbb_bet_alerts.py (every 5 minutes) saves a pick once
one of his books or Novig has the opener's number or better at a price better than -115. Graded at that number and price, sized to win
1 unit, and also against the closing consensus spread at -110. Writes cbb-data/paper_spreads.json.
usage: python3 tools/spreads/paper.py <state.json> <data dir with an_games.json.gz> <model_spreads.json> <cbb-data/paper_spreads.json>"""
import gzip, json, os, sys
from datetime import datetime, timezone


def units(d, odds):
    if d == 0: return 'P', 0.0
    return ('W', 1.0) if d > 0 else ('L', round(-(100 / odds if odds > 0 else -odds / 100), 3))


def main(sp, dd, mp, pp):
    load = lambda p, d: json.load(open(p)) if os.path.exists(p) else d
    P = load(pp, {}); S = load(sp, {}); M = load(mp, {})
    bets = {b['key']: b for b in P.get('bets') or []}
    for a in S.get('spread_v2') or []:
        if a['key'] not in bets: bets[a['key']] = dict(a, result='')
    # which side the current spread model is on, at the pick's number: its first saved line for the game, kept once set (Dec 23 2026)
    here = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'cbb-data'); CM = {}
    for x in load(os.path.join(here, 'model_lines.json'), []): CM[f"{x['date']}|{x['away']}|{x['home']}"] = -float(x['model_margin'])
    for x in (load(os.path.join(here, 'scorecard_games.json'), {}).get('games') or []): CM[x['key']] = x['model']
    for b in bets.values():
        b.setdefault('rule', 'v2'); k = f"{b['date']}|{b['away']}|{b['home']}"
        if b.get('cur_line') is None and CM.get(k) is not None:
            c = CM[k] if b['side'] == b['home'] else -CM[k]      # the current model's line for our side
            b['cur_line'] = round(c, 1); b['agree'] = int(b['open_line'] - c > 0)
    bets = {k: b for k, b in bets.items() if not (b.get('rule') == 'both4' and abs(b['open_line']) >= 20)}   # under 20 only (Dec 23 2026)
    A = {g['id']: g for g in json.load(gzip.open(os.path.join(dd, 'an_games.json.gz'), 'rt'))}
    for b in bets.values():
        g = A.get(b['an_id'])
        if b['result'] or not g or g.get('status') != 'complete' or g.get('hp') is None or g.get('ap') is None: continue
        s = 1 if b['an_side'] == 'home' else -1; m = (g['hp'] - g['ap']) * s; b['margin'] = m
        b['result'], b['units'] = units(m + b['line'], b['odds'])
        c = g.get('sp_close')
        if c is None: c = (g.get('latest') or [None] * 4)[3]
        if c is not None: b['close'] = c * s; b['clv_pts'] = round(b['line'] - c * s, 1); b['result_close'], b['units_close'] = units(m + c * s, -110)
    B = sorted(bets.values(), key=lambda b: (b['start'], b['key'])); G = [b for b in B if b['result']]
    def rec(G):
        n = lambda k, v: sum(b.get(k) == v for b in G); C = [b for b in G if b.get('clv_pts') is not None]
        return dict(w=n('result', 'W'), l=n('result', 'L'), p=n('result', 'P'), units=round(sum(b['units'] for b in G), 2), close_w=n('result_close', 'W'), close_l=n('result_close', 'L'),
                    clv_avg=round(sum(b['clv_pts'] for b in C) / len(C), 2) if C else None)
    new = dict(edge=M.get('edge', 1.0), season_check=M.get('season_check') or P.get('season_check'), bets=B,
               records={r: dict(rec([b for b in G if b['rule'] == r]), open=sum(b['rule'] == r and not b['result'] for b in B)) for r in ('both4', 'both', 'v2', 'cur4')})
    if new != {k: v for k, v in P.items() if k != 'updated'}:
        json.dump(dict(new, updated=datetime.now(timezone.utc).isoformat()), open(pp, 'w'), indent=0)
    print('paper spreads', new['records'], 'season check', new['season_check'])


if __name__ == '__main__':
    main(*sys.argv[1:5])
