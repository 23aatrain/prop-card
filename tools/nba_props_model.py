"""NBA player-prop model for the paper board (tools/nba_props_paper.py). Version 2, Dec 25 2026.

Projection (games before the day only): per-minute rate over a player's last 25 games (weights 0.97^age, games within 250 days, 8+ games
needed), moved halfway toward what tonight's opponent has allowed over its last 20 games, x expected minutes. Expected minutes = a
regression on his last 3, last 5 and weighted 25-game minutes, days of rest and home/away (MINW: fit on 2022-23 to 2025-26, frozen).
Miss bands: standardized misses z = (actual - projection) / sqrt(projection + 1), per stat, from the season before.
P(pick wins) comes from that band at the line; EV at the price.

Version 1 (Dec 20-25 2026) used 0.92^age, plain last-5 minutes and no opponent. Backtest of both rules: nba-data/props/backtest.json."""
import bisect, math, re, unicodedata
from collections import defaultdict
from datetime import date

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


def loose_key(full):
    """'P.J. Washington' -> 'pwashington' (first letter + the name after any extra initials)."""
    p = [x for x in re.sub(r"['’`]", '', unicodedata.normalize('NFKD', str(full or '')).encode('ascii', 'ignore').decode()).replace('.', ' ').split()
         if x not in ('Jr', 'Sr', 'II', 'III', 'IV', 'V')]
    return (p[0][0] + ''.join([x for x in p[1:] if len(x) > 1])).lower() if len(p) > 1 else norm(full)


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


MINW = dict(m3=0.386, m5=0.065, mw=0.484, msd=-0.008, rest=-0.169, home=-0.116, b=2.177)
BASE = ('pts', 'reb', 'ast', 'fg3', 'stl', 'blk', 'tov')


class Model:
    def __init__(self, rows):
        """rows: dicts with d (date), name, team, opp, home (bool), min, pts, reb, ast, fg3, stl, blk, tov (played games only)."""
        self.log = defaultdict(list)
        for r in rows: self.log[r['name']].append(r)
        for v in self.log.values(): v.sort(key=lambda r: r['d'])
        self.dates = {n: [r['d'] for r in v] for n, v in self.log.items()}
        self.team_of = {n: v[-1]['team'] for n, v in self.log.items()}
        tot = defaultdict(lambda: [0.0] * 7)
        for r in rows:
            t = tot[(r['d'], r['opp'])]                       # what r['opp'] allowed that day
            for i, s in enumerate(BASE): t[i] += r[s]
        self.allowed, lg = defaultdict(list), defaultdict(list)
        for (d, o), t in sorted(tot.items(), key=lambda x: x[0]): self.allowed[(season(d), o)].append((d, t)); lg[season(d)].append((d, t))
        self.lg = {}
        for sn, v in lg.items():                              # league average per team-game before each date
            run, k, out = [0.0] * 7, 0, []
            for d, t in v:
                if not out or out[-1][0] != d: out.append((d, k, list(run)))
                run = [a + b for a, b in zip(run, t)]; k += 1
            out.append((date.max, k, run)); self.lg[sn] = out
        self._opp, self._base = {}, {}
        self.resid = defaultdict(list)
        for n, v in self.log.items():
            for j in range(8, len(v)):
                r = v[j]
                for stat in NAME:
                    pr = self.project(n, r['d'], stat, r['opp'], r['home'])
                    if pr: self.resid[(season(r['d']), stat)].append((sum(r[s] for s in stat) - pr[0]) / math.sqrt(pr[0] + 1))
        for k in self.resid: self.resid[k].sort()
        self.seasons = sorted({k[0] for k in self.resid})
        self._base = {}

    def opp_factor(self, opp, d):
        """per base stat: 1 + half of (allowed over the last 20 games / league average - 1), capped; 1 before 8 games."""
        k = (opp, d)
        if k in self._opp: return self._opp[k]
        g = [t for x, t in self.allowed.get((season(d), opp), []) if x < d][-20:]
        L = self.lg.get(season(d)) or []
        i = bisect.bisect_left([x[0] for x in L], d) if L else 0
        f = [1.0] * 7
        if len(g) >= 8 and i < len(L) and L[i][1] >= 100:
            _, n, run = L[i]
            f = [1 + .5 * (min(1.25, max(.8, (sum(t[j] for t in g) / len(g)) / (run[j] / n))) - 1) if run[j] else 1.0 for j in range(7)]
        self._opp[k] = f
        return f

    def base(self, name, d, opp, home):
        k = (name, d)
        if k in self._base: return self._base[k]
        out, v = None, self.log.get(name)
        if v:
            i = bisect.bisect_left(self.dates[name], d)
            prior = [r for r in v[max(0, i - 25):i] if (d - r['d']).days < 250]
            if len(prior) >= 8:
                M = [r['min'] for r in prior]; L = len(prior)
                w = [0.97 ** (L - 1 - j) for j in range(L)]; mins = sum(a * b for a, b in zip(w, M))
                w9 = [0.92 ** (L - 1 - j) for j in range(L)]; mw = sum(a * b for a, b in zip(w9, M)) / sum(w9)
                t = M[-10:]; mu = sum(t) / len(t); msd = math.sqrt(sum((x - mu) ** 2 for x in t) / len(t))
                em = (MINW['b'] + MINW['m3'] * sum(M[-3:]) / 3 + MINW['m5'] * sum(M[-5:]) / 5 + MINW['mw'] * mw + MINW['msd'] * msd
                      + MINW['rest'] * min(30, (d - prior[-1]['d']).days) + MINW['home'] * bool(home))
                f = self.opp_factor(opp, d)
                out = {s: sum(wj * r[s] for wj, r in zip(w, prior)) / mins * f[j] for j, s in enumerate(BASE)}, min(42.0, max(0.0, em))
        self._base[k] = out
        return out

    def project(self, name, d, stat, opp=None, home=False):
        b = self.base(name, d, opp, home)
        return (sum(b[0][s] for s in stat) * b[1], b[1]) if b else None

    def band(self, d, stat):
        s = season(d)
        prev = [x for x in self.seasons if x < s]
        return self.resid.get((prev[-1], stat)) if prev else None

    def find(self, play, teams, d=None, full=None):
        """The player among the two teams' players: by full name when the feed gives one, else from the play text ('M.Williams o19.5 Pts').
        Initials like P.J. or T.J. are shown as one letter in play text ('P.Washington'), so those match on first letter + last name too."""
        pool = [p for p, t in self.team_of.items() if t in teams]
        if full:
            c = [p for p in pool if norm(p) == norm(full)]
            if len(c) == 1: return c[0]
            k = short_key(full); c = [p for p in pool if short_key(p) == k]
            if len(c) == 1: return c[0]
        nm = re.sub(r'\s[ou]\d.*$|\s(Over|Under|Yes|No)\b.*$', '', play or '').strip()
        if not nm: return None
        k, n = short_key(nm.replace('.', '. ')), norm(nm)
        for test in (lambda p: short_key(p) == k or norm(p) == n, lambda p: loose_key(p) == k):
            c = [p for p in pool if test(p)]
            if c: return c[0] if len(c) == 1 else None
        return None

    @staticmethod
    def p_side(p, line, side, z):
        sd = math.sqrt(p + 1); n = len(z)
        if line == int(line):
            lo = bisect.bisect_left(z, (line - 0.5 - p) / sd); hi = bisect.bisect_right(z, (line + 0.5 - p) / sd)
            under, push = lo / n, (hi - lo) / n; over = 1 - under - push
        else:
            k = bisect.bisect_left(z, (line - p) / sd); under, push = k / n, 0.0; over = 1 - under
        return (over if side == 'Over' else under), push

    def grade(self, name, d, stat, line, side, odds, opp=None, home=False):
        pr = self.project(name, d, stat, opp, home); z = self.band(d, stat)
        if not pr or not z: return None
        pw, pp = self.p_side(pr[0], line, side, z)
        pay = odds / 100 if odds > 0 else 100 / -odds
        return dict(proj=round(pr[0], 1), min=round(pr[1], 1), p=round(pw, 3), push=round(pp, 3), ev=round(pw * pay - (1 - pw - pp), 3))
