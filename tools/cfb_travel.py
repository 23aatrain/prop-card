"""Distance edge for neutral-site CFB games (Dec 23 2026, Aidan: "some stadiums favor teams more than others. For instance
Georgia is playing in Atlanta").

edge(venue, away, home) -> dict(near_team, near_pts, near_mi, far_mi) or {} when the edge is under 0.5 points or a location is
unknown. points = 0.91 x ln((farther miles + 25) / (closer miles + 25)), capped at 3; numbers, locations and the backtest are in
cfb-data/travel.json. apply(game) puts the edge in a cfb_model.json game's model line once (projected score moves with it, total
doesn't) and is a no-op for games on a team's own field.
"""
import json, math, os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_J = None


def _data():
    global _J
    if _J is None: _J = json.load(open(os.path.join(ROOT, 'cfb-data/travel.json')))
    return _J


def miles(a, b):
    la, lo, lb, l2 = map(math.radians, (a[0], a[1], b[0], b[1]))
    return 3959 * 2 * math.asin(math.sqrt(math.sin((lb - la) / 2) ** 2 + math.cos(la) * math.cos(lb) * math.sin((l2 - lo) / 2) ** 2))


def edge(venue, away, home):
    J = _data(); v = J['venues'].get(venue); a = J['teams'].get(away); h = J['teams'].get(home)
    if not (v and a and h): return {}
    da, dh = miles(a, v), miles(h, v)
    p = round(min(J['cap'], J['coef'] * abs(math.log((da + J['pad_miles']) / (dh + J['pad_miles'])))), 1)
    if p < J['min']: return {}
    return dict(near_team=home if dh < da else away, near_pts=p, near_mi=round(min(da, dh)), far_mi=round(max(da, dh)))


def apply(g):
    s = g.get('site')
    if not s or not s.get('neutral') or s.get('near_pts') or g.get('model_home') is None: return g
    e = edge(s.get('venue'), g['away'], g['home'])
    if not e: return g
    d = e['near_pts'] if e['near_team'] == g['home'] else -e['near_pts']     # points toward the listed home team
    g['site'] = dict(s, **e)
    g['model_home'] = round(g['model_home'] - d, 1) + 0.0
    for k, sg in (('proj_home', 1), ('proj_away', -1)):
        if g.get(k) is not None: g[k] = round(g[k] + sg * d / 2, 1)
    return g
