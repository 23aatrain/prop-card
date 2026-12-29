"""AAtrain 2027 mock draft (Dec 18 2026, Aidan: "add our own mock draft to GitHub with short writeups of each player ...
which updates once a week"). Builds draft-data/mock.json, which draft.html shows.

How the mock is made (same method as the Claude tracker page, backtested on the 2025 and 2026 drafts):
  1. Consensus board: every player in the first round of any mock in draft-data/mocks.json, ranked by his average
     pick across the mocks. A mock that leaves him out counts as pick 40 for him.
  2. Draft order: from the NFL playoff sim (nfl-sim.html, built by tools/nfl_sim.py). The 18 teams with the lowest
     playoff chance pick 1-18 by projected wins (fewest first); the other 14 pick 19-32 by Super Bowl win chance
     (lowest first). Traded picks (draft-data/traded.json) go to their new owner.
  3. Needs: each pick takes the highest board player who fills one of the team's needs (draft-data/needs.json), if he
     is within 4 spots of the best player left; otherwise the best player left. The 4-spot window tested best on the
     2025 and 2026 drafts (average miss 5.8 picks vs 6.7 for the plain board).
Write-ups come from draft-data/writeups.json (written by the weekly Claude run); a player without one gets a short
data-only line. Our own NFL player comps are in draft-data/comps.json, which draft.html reads directly; the printout
marks any first-rounder without one. Kalshi No. 1 pick prices come from draft-data/kalshi_log.csv when tools/draft_kalshi.py has run.

Usage: python3 tools/draft_mock.py            (run from the repo root)"""
import csv, json, os, re, statistics as st
from datetime import date

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
D = os.path.join(ROOT, 'draft-data')
WINDOW, ABSENT = 4, 40

ABBR = {'Cardinals': 'ARI', 'Falcons': 'ATL', 'Ravens': 'BAL', 'Bills': 'BUF', 'Panthers': 'CAR', 'Bears': 'CHI',
        'Bengals': 'CIN', 'Browns': 'CLE', 'Cowboys': 'DAL', 'Broncos': 'DEN', 'Lions': 'DET', 'Packers': 'GB',
        'Texans': 'HOU', 'Colts': 'IND', 'Jaguars': 'JAX', 'Chiefs': 'KC', 'Rams': 'LA', 'Chargers': 'LAC',
        'Raiders': 'LV', 'Dolphins': 'MIA', 'Vikings': 'MIN', 'Patriots': 'NE', 'Saints': 'NO', 'Giants': 'NYG',
        'Jets': 'NYJ', 'Eagles': 'PHI', 'Steelers': 'PIT', 'Seahawks': 'SEA', '49ers': 'SF', 'Buccaneers': 'TB',
        'Titans': 'TEN', 'Commanders': 'WAS'}
SCHOOL_ALIAS = {'Miami': 'Miami', 'Ole Miss': 'Ole Miss', 'Miami (FL)': 'Miami'}


def load(name, default=None):
    p = os.path.join(D, name)
    if not os.path.exists(p):
        return default
    with open(p) as f:
        return json.load(f)


def norm(s):
    s = s.lower().replace('.', '').replace("'", '')
    s = re.sub(r'\b(iv|iii|ii|jr|sr)\b', '', s)
    s = s.replace('gregory', 'greg')
    return re.sub(r'\s+', ' ', s).strip()


def team_of(label):
    # "Jets (via IND)", "Cowboys (via GB)" -> "Jets", "Cowboys"
    return re.sub(r'\s*\(.*\)', '', label).strip()


def sim_order():
    """Projected record, wins and odds per team from nfl-sim.html (AFC and NFC full-simulation tables)."""
    h = open(os.path.join(ROOT, 'nfl-sim.html')).read()
    txt = lambda x: re.sub(r'<[^>]+>', '', x).replace('&gt;', '>').replace('&lt;', '<').strip()
    pct = lambda x: float(re.sub(r'[^0-9.]', '', x) or 0)
    upd = re.search(r'updated ([A-Z][a-z]{2}\.? \d{1,2})', h)
    rows = {}
    for sec in ('Full simulation: AFC', 'Full simulation: NFC'):
        i = h.index(sec)
        j = h.index('</table>', i)
        for tr in re.findall(r'<tr>(.*?)</tr>', h[i:j])[1:]:
            c = [txt(x) for x in re.findall(r'<td[^>]*>(.*?)</td>', tr)]
            if len(c) < 11:
                continue
            rows[c[0]] = {'record': c[1], 'proj_w': float(c[2]), 'playoffs': pct(c[5]), 'sb': pct(c[9]), 'champ': pct(c[10])}
    if len(rows) != 32:
        raise SystemExit('nfl-sim.html: expected 32 teams, found %d' % len(rows))
    teams = sorted(rows, key=lambda t: rows[t]['playoffs'])
    out_ = sorted(teams[:18], key=lambda t: (rows[t]['proj_w'], rows[t]['playoffs']))
    in_ = sorted(teams[18:], key=lambda t: (rows[t]['champ'], rows[t]['sb'], rows[t]['proj_w']))
    return [(t, rows[t]) for t in out_ + in_], (upd.group(1) if upd else '')


def board(mocks):
    names = {}
    for m in mocks:
        seen = set()
        for p in m['picks']:
            k = norm(p['player'])
            if k in seen:          # an older page can repeat a player; keep his earliest pick
                continue
            seen.add(k)
            o = names.setdefault(k, {'name': re.sub(r' (IV|III|II)$', '', p['player']), 'pos': p['pos'], 'school': p['school'], 'at': {}})
            o['at'][m['key']] = p['pick']
    for o in names.values():
        picks = [o['at'].get(m['key'], ABSENT) for m in mocks]
        o['avg'] = round(st.mean(picks), 1)
        o['count'] = len(o['at'])
        o['best'] = min(o['at'].values())
        o['worst'] = max(o['at'].values())
    return sorted(names.values(), key=lambda o: (o['avg'], -o['count']))


def kalshi_no1():
    p = os.path.join(D, 'kalshi_log.csv')
    if not os.path.exists(p):
        return {}
    rows = [r for r in csv.DictReader(open(p)) if r.get('event', '').startswith('KXNFLDRAFTPICK-27-1')]
    if not rows:
        return {}
    last = max(r['date'] for r in rows)
    out = {}
    for r in rows:
        if r['date'] == last:
            try:
                bid, ask = float(r['yes_bid'] or 0), float(r['yes_ask'] or 0)
                mid = (bid + ask) / 2 if ask else float(r['last'] or 0)
            except ValueError:
                continue
            if mid >= 0.02:
                out[norm(r['player'])] = round(mid * 100)
    return {'date': last, 'prices': out}


def auto_writeup(o, n_mocks):
    rng = ('No. %d' % o['best']) if o['best'] == o['worst'] else ('Nos. %d to %d' % (o['best'], o['worst']))
    return '%s from %s. In the first round of %d of %d mocks, at %s.' % (o['pos'], o['school'], o['count'], n_mocks, rng)


def main():
    mk = load('mocks.json')
    mocks = mk['mocks']
    needs = load('needs.json')['teams']
    traded = load('traded.json')
    writeups = load('writeups.json', {'players': {}})['players']
    logos = load(os.path.join('..', 'cfb-data', 'logos.json'), {})
    owner = {t['from']: t['to'] for t in traded['picks']}
    deal = {t['from']: t['deal'] for t in traded['picks']}
    extra = traded.get('needs_for_extra_picks', {})

    order, sim_updated = sim_order()
    bd = board(mocks)
    left = list(bd)
    k1 = kalshi_no1()
    picks = []
    for i, (orig, r) in enumerate(order):
        own = owner.get(orig, orig)
        via = orig if own != orig else ''
        key = '%s via %s' % (own, via) if via else own
        nd = extra.get(key, needs.get(own, {}).get('needs', []))
        j = next((k for k, o in enumerate(left) if k <= WINDOW and o['pos'] in nd), None)
        fit = j is not None
        o = left.pop(j if fit else 0)
        school = SCHOOL_ALIAS.get(o['school'], o['school'])
        wu = writeups.get(norm(o['name']), {})
        picks.append({
            'pick': i + 1, 'team': own, 'via': via, 'deal': deal.get(orig, '') if via else '',
            'team_logo': 'logos/nfl/%s.png' % ABBR[own], 'record': r['record'], 'proj_w': r['proj_w'],
            'playoff_pct': r['playoffs'], 'needs': nd, 'need_note': needs.get(own, {}).get('note', ''),
            'fit': fit, 'player': o['name'], 'pos': o['pos'], 'school': o['school'],
            'school_logo': ('logos/' + logos[school]) if school in logos else '',
            'avg': o['avg'], 'in_mocks': o['count'], 'best': o['best'], 'worst': o['worst'],
            'by_mock': o['at'], 'writeup': wu.get('text') or auto_writeup(o, len(mocks)),
            'writeup_date': wu.get('date', ''), 'kalshi_no1': (k1.get('prices') or {}).get(norm(o['name']))})
    out = {
        'built': date.today().isoformat(), 'sim_updated': sim_updated, 'window': WINDOW, 'absent': ABSENT,
        'mocks': [{'key': m['key'], 'name': m['name'], 'date': m['date'], 'url': m['url']} for m in mocks],
        'picks': picks,
        'board': [{'rank': i + 1, 'player': o['name'], 'pos': o['pos'], 'school': o['school'], 'avg': o['avg'],
                   'in_mocks': o['count'], 'by_mock': o['at']} for i, o in enumerate(bd[:50])],
        'traded': traded['picks'], 'kalshi_no1': k1,
    }
    with open(os.path.join(D, 'mock.json'), 'w') as f:
        json.dump(out, f, indent=1)
    print('mock.json: %d picks, board %d players, %d mocks, sim %s' % (len(picks), len(bd), len(mocks), sim_updated))
    comps = load('comps.json', {'players': {}})['players']
    for p in picks:
        print('%2d %-18s %-24s %-5s %s%s%s' % (p['pick'], p['team'] + ('*' if p['via'] else ''), p['player'], p['pos'],
                                            'fit' if p['fit'] else 'BPA', '' if p['writeup_date'] else '  (no write-up)',
                                            '' if norm(p['player']) in comps else '  (no comp: add one to comps.json)'))


if __name__ == '__main__':
    main()
