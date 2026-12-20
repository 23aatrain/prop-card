"""NBA player-prop model shared by the paper board (tools/nba_props_paper.py) and the Dec 20 2026 backtest.

Projection (games before the day only): per-minute rate over a player's last 25 games (weights 0.92^age, games within 250 days, 8+ games
needed) x his average minutes over the last 5 games. Miss bands: standardized misses z = (actual - projection) / sqrt(projection + 1),
per stat, from the season before. P(pick wins) comes from that band at the pick's line; EV at the pick's price.

Backtest (Action Network NBA prop picks 2023-24 to Dec 19 2026, walk-forward): picks from analysts already up on 50+ graded NBA props,
priced -150 or better, where this model's EV was above 0, went 3,200-2,747, +4.2% a pick (+2.8% 2024-25, +5.6% 2025-26, +8.1% 2026-27 so far).
Analysts' picks the model disagreed with: +1.0%. All analysts, no filter: +1.6%."""
import bisect, math, re, unicodedata
from collections import defaultdict

STATS = {'points': ('pts',), 'rebounds': ('reb',), 'assists': ('ast',), '3fgm': ('fg3',), 'threes_made': ('fg3',), 'threes': ('fg3',),
         'three_point_field_goals_made': ('fg3',), 'steals': ('stl',), 'blocks': ('blk',), 'turnovers': ('tov',),
         'points_rebounds': ('pts', 'reb'), 'points_assists': ('pts', 'ast'), 'rebounds_assists': ('reb', 'ast'),
         'points_rebounds_assists': ('pts', 'reb', 'ast'), 'steals_blocks': ('stl', 'blk')}
NAME = {('pts',): 'Points', ('reb',): 'Rebounds', ('ast',): 'Assists', ('fg3',): 'Threes', ('stl',): 'Steals', ('blk',): 'Blocks',
        ('tov',): 'Turnovers', ('pts', 'reb'): 'Pts+Reb', ('pts', 'ast'): 'Pts+Ast', ('reb', 'ast'): 'Reb+Ast',
        ('pts', 'reb', 'ast'): 'PRA', ('stl', 'blk'): 'Stl+Blk'}
TEAM = {'Los Angeles Clippers': 'LA Clippers'}


def norm(s):
    s = unicodedata.normalize('NFKD', str(s or '')).encode('ascii', 'ignore').decode().lower()
    s = re.sub(r"[.'’`]", '', s); s = re.sub(r'\b(jr|sr|ii|iii|iv|v)\b', '', s)
    return re.sub(r'[^a-z]', '', s)


def short_key(full):
    p = re.sub(r"['’`]", '', unicodedata.normalize('NFKD', str(full or '')).encode('ascii', 'ignore').decode()).replace('.', ' ')
    p = p.split()
    p = p[:2] + [x for x in p[2:] if x not in ('Jr', 'Sr', 'II', 'III', 'IV', 'V')]   # suffixes only after the first two names ('V. Wembanyama')
    return (p[0][0] + ''.join(p[1:])).lower() if len(p) > 1 else norm(full)


def ptype(t, play):
    """Action Network prop type -> (stat tuple or None, fixed line or None, fixed side or None)."""
    c = re.sub(r'^core_bet_type_\d+_(\d+_)?', '', t or '')
    m = re.match(r'player_(\w+?)_milestones_(\d+)_or_more$', c)
    if m:
        s = STATS.get(m.group(1))
        return (s, int(m.group(2)) - 0.5, 'Under' if re.search(r'\bNo\b', play or '') else 'Over') if s else (None, None, None)
    return (STATS.get(c), None, None)


def is_player_prop(t):
    return str(t or '').startswith('core_bet_type') and not re.search(r'team_score|first_basket|first_fg', t)


def season(d):
    y = d.year if d.month >= 9 else d.year - 1
    return f'{y}-{str(y + 1)[2:]}'


class Model:
    def __init__(self, rows):
        """rows: dicts with d (date), name, team, opp, min, pts, reb, ast, fg3, stl, blk, tov (played games only)."""
        self.log = defaultdict(list)
        for r in rows: self.log[r['name']].append(r)
        for v in self.log.values(): v.sort(key=lambda r: r['d'])
        self.dates = {n: [r['d'] for r in v] for n, v in self.log.items()}
        self.by_game = defaultdict(set)
        for r in rows: self.by_game[(r['d'], frozenset((r['team'], r['opp'])))].add(r['name'])
        self.team_of = {}
        for n, v in self.log.items(): self.team_of[n] = v[-1]['team']
        self.resid = defaultdict(list)
        for n, v in self.log.items():
            for j in range(8, len(v)):
                r = v[j]
                for stat in NAME:
                    pr = self.project(n, r['d'], stat)
                    if pr: self.resid[(season(r['d']), stat)].append((sum(r[s] for s in stat) - pr[0]) / math.sqrt(pr[0] + 1))
        for k in self.resid: self.resid[k].sort()
        self.seasons = sorted({k[0] for k in self.resid})

    def project(self, name, d, stat):
        v = self.log.get(name)
        if not v: return None
        i = bisect.bisect_left(self.dates[name], d)
        prior = [r for r in v[max(0, i - 25):i] if (d - r['d']).days < 250]
        if len(prior) < 8: return None
        w = [0.92 ** (len(prior) - 1 - j) for j in range(len(prior))]
        mins = sum(wj * r['min'] for wj, r in zip(w, prior))
        if mins <= 0: return None
        rate = sum(wj * sum(r[s] for s in stat) for wj, r in zip(w, prior)) / mins
        em = sum(r['min'] for r in prior[-5:]) / 5
        return rate * em, em

    def band(self, d, stat):
        s = season(d)
        prev = [x for x in self.seasons if x < s]
        return self.resid.get((prev[-1], stat)) if prev else None

    def find(self, play, teams, d):
        """Player named in an Action Network play ('M.Williams o19.5 Pts+Rebs') among the two teams' players."""
        nm = re.sub(r'\s[ou]\d.*$|\s(Over|Under|Yes|No)\b.*$', '', play or '').strip()
        k, n = short_key(nm.replace('.', '. ')), norm(nm)
        cand = {p for p, t in self.team_of.items() if t in teams and (short_key(p) == k or norm(p) == n)}
        return cand.pop() if len(cand) == 1 else None

    @staticmethod
    def p_side(p, line, side, z):
        sd = math.sqrt(p + 1); n = len(z)
        if line == int(line):
            lo = bisect.bisect_left(z, (line - 0.5 - p) / sd); hi = bisect.bisect_right(z, (line + 0.5 - p) / sd)
            under, push = lo / n, (hi - lo) / n; over = 1 - under - push
        else:
            k = bisect.bisect_left(z, (line - p) / sd); under, push = k / n, 0.0; over = 1 - under
        return (over if side == 'Over' else under), push

    def grade(self, name, d, stat, line, side, odds):
        pr = self.project(name, d, stat); z = self.band(d, stat)
        if not pr or not z: return None
        pw, pp = self.p_side(pr[0], line, side, z)
        pay = odds / 100 if odds > 0 else 100 / -odds
        return dict(proj=round(pr[0], 1), min=round(pr[1], 1), p=round(pw, 3), push=round(pp, 3), ev=round(pw * pay - (1 - pw - pp), 3))
