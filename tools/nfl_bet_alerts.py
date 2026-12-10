"""Discord alert when a new profitable NFL bet shows up on the pre-game board (Aidan, Nov 29 2026: an NFL version of the CBB
"new bet is profitable" alert).

Reads nfl-data/pregame.json (written by the NFL props pre-game check before each window) and posts each play that the board's
"Profitable only" view counts, once, before kickoff:
  - player props marked "bet" or "profitable" (analysts up on that prop type, priced -150 or better, backtested markets only)
  - game lines (spread / moneyline) and other props whose grade has a positive edge; never game totals or team totals (not bet,
    Nov 26 2026), never anytime TD, never over the -150 limit.
  - Aidan, Dec 10 2026: also plays in a "No backtested edge" market when the model edge is positive and a (profitable) analyst
    is on it. Those are tagged "No backtested edge" in the message so they read apart from backtested plays. Anytime TD stays out.
Dec 10 2026 (Aidan: "make sure bets in pregame board lines are up to date"): player props are re-priced live before each alert
(Action Network odds at his books + Novig, at the lines the model graded, -150 or better) and only sent while the edge at the
current price is still positive; the message shows the current price. Game lines use the board's prices. Units / odds only, no dollars.
Run every 5 minutes by .github/workflows/nfl-bet-alerts.yml.

usage: python3 tools/nfl_bet_alerts.py <state.json in> <state.json out>   (DRY_RUN=1 prints instead of posting)"""
import json, os, re, sys, time, urllib.request
from datetime import datetime, timezone, timedelta

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ET = timezone(timedelta(hours=-5))
PAGE = 'https://23aatrain.github.io/prop-card/nfl.html'


def post(hook, text):
    if hook == 'dry':
        print('----\n' + text); return True
    data = json.dumps({'content': text[:1990], 'allowed_mentions': {'parse': []}}).encode()
    req = urllib.request.Request(hook, data=data, headers={'Content-Type': 'application/json', 'User-Agent': 'nfl-alerts (prop-card, 1.0)'})
    for i in range(3):
        try:
            urllib.request.urlopen(req, timeout=30).read(); return True
        except urllib.error.HTTPError as e:
            if e.code == 429: time.sleep(float(json.loads(e.read() or b'{}').get('retry_after', 2)) + .5); continue
            print('discord error', e.code); return False
        except Exception as e:
            print('discord error', e); time.sleep(2)
    return False


BOOKS = {69: 'FanDuel', 75: 'BetMGM', 49: 'Caesars', 2988: 'Fanatics', 4620: 'theScore Bet'}
AN = 'https://api.actionnetwork.com/web/v2/scoreboard/nfl'
NV = 'https://api.novig.us'
TYPES = [(r'tackle', 'core_bet_type_70_tackles_assists', 'TACKLES_ASSISTS'), (r'completion', 'core_bet_type_10_pass_completions', 'PASSING_COMPLETIONS'),
         (r'pass(ing)? att', 'core_bet_type_30_passing_attempts', 'PASSING_ATTEMPTS'), (r'pass(ing)? (yd|yard)', 'core_bet_type_9_passing_yards', 'PASSING_YARDS'),
         (r'pass(ing)? td', 'core_bet_type_11_passing_tds', 'PASSING_TOUCHDOWNS'), (r'anytime|touchdown|\btds?\b', None, None),
         (r'rush(ing)? att|carries', 'core_bet_type_18_rushing_attempts', 'RUSHING_ATTEMPTS'),
         (r'rush(ing)? (\+|and|&) ?rec', 'core_bet_type_66_rushing_receiving_yards', 'RUSHING_AND_RECEIVING_YARDS'),
         (r'rush', 'core_bet_type_12_rushing_yards', 'RUSHING_YARDS'), (r'reception', 'core_bet_type_15_receptions', 'RECEPTIONS'),
         (r'rec', 'core_bet_type_16_receiving_yards', 'RECEIVING_YARDS')]
NVC = {'JAC': 'JAX', 'LAR': 'LA', 'WSH': 'WAS', 'LVR': 'LV'}


def mtype(stat):
    st = str(stat).lower()
    for rx, an, nv in TYPES:
        if re.search(rx, st): return an, nv
    return None, None


def norm(x):
    import unicodedata
    x = unicodedata.normalize('NFD', str(x or '')); x = ''.join(c for c in x if not unicodedata.combining(c)).lower()
    x = re.sub(r"[.'’`-]", ' ', x); x = re.sub(r'\b(jr|sr|ii|iii|iv|v)\b', '', x)
    return re.sub(r'\s+', ' ', x).strip()


def getj(url):
    req = urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0 (prop-card nfl alerts)', 'Accept': 'application/json'})
    return json.loads(urllib.request.urlopen(req, timeout=30).read())


def brk(o):
    o = float(o); return -o / (100 - o) if o < 0 else 100 / (o + 100)


def nv_am(p):
    return round(-100 * p / (1 - p)) if p >= 0.5 else round(100 * (1 - p) / p)


class Live:
    """Current prices for the board's player props (same sources and rules as the board page's live prices)."""
    def __init__(self, d):
        self.d, self.an, self.players, self.ok, self.nv, self.nv_ev = d, {}, {}, set(), {}, None

    def an_type(self, t):
        if t in self.ok or t in self.an: return
        try:
            j = getj(f"{AN}/markets?customPickTypes={t}&season={self.d.get('season')}&week={self.d.get('week')}&bookIds={','.join(map(str, BOOKS))}")
            arr = []
            for bk, m in (j.get('markets') or {}).items():
                if int(bk) in BOOKS:
                    arr += [dict(o, book=BOOKS[int(bk)]) for o in ((m.get('event') or {}).get(t) or [])]
            self.an[t] = arr; self.ok.add(t)
            for pl in j.get('players') or []: self.players.setdefault(norm(pl.get('full_name')), set()).add(pl['id'])
        except Exception as e:
            print('action network error', t, e); self.an[t] = []

    def novig(self, g):
        if g['id'] in self.nv: return self.nv[g['id']]
        out = []
        try:
            if self.nv_ev is None: self.nv_ev = getj(NV + '/nbx/v1/events/league-list?league=NFL&displayUnseededMarkets=true').get('events') or []
            st = datetime.fromisoformat(str(g['start']).replace('Z', '+00:00'))
            ev = next((e for e in self.nv_ev if NVC.get(e['homeTeam']['symbol'], e['homeTeam']['symbol']) == g.get('home')
                       and NVC.get(e['awayTeam']['symbol'], e['awayTeam']['symbol']) == g.get('away')
                       and abs((datetime.fromisoformat(e['scheduledStart'].replace('Z', '+00:00')) - st).total_seconds()) < 6 * 3600), None)
            if ev:
                M = getj(f"{NV}/nbx/v1/event-details/{ev['eventId']}/markets?displayUnseededMarkets=true")
                pn = lambda i: norm(((M.get('players') or {}).get(i) or {}).get('fullName'))
                want = [(norm(p['player']), mtype(p['stat'])[1], {float(l) for l, _ in p.get('p_lines') or []}, p.get('side')) for p in g.get('props') or []]
                for m in M.get('markets') or []:
                    oc = m.get('outcomes') or []
                    if not m.get('playerId') or len(oc) != 2: continue
                    k = float(m['strike'])
                    if not any(w[0] == pn(m['playerId']) and w[1] == m['type'] and w[2] and (k <= max(w[2]) if w[3] == 'Over' else k >= min(w[2])) for w in want): continue
                    c = getj(f"{NV}/v3/public/catalog/markets/{m['id']}")
                    if c.get('status') != 'OPEN': continue
                    bid = {o['outcomeId']: float(o['bid']['price']) if o.get('bid') else 0 for o in c.get('outcomes') or []}
                    for i, o in enumerate(oc):
                        ob = bid.get(oc[1 - i]['id'])
                        if not ob: continue
                        ask = round(1 - ob, 3)
                        if .05 <= ask <= .95:
                            out.append({'player': pn(m['playerId']), 'type': m['type'], 'line': k, 'odds': nv_am(ask),
                                        'side': 'over' if str(o.get('description', '')).lower().startswith('over') else 'under'})
        except Exception as e:
            print('novig error', e)
        self.nv[g['id']] = out
        return out

    def best(self, g, p):
        """best price now {book, line, odds, p, edge}, {} if nothing at -150 or better, None if prices couldn't be read"""
        an, nv = mtype(p.get('stat'))
        if not an or not p.get('p_lines'): return None
        self.an_type(an)
        if an not in self.ok: return None
        G = [(float(l), float(q)) for l, q in p['p_lines']]
        sd, n = ('over' if p.get('side') == 'Over' else 'under'), norm(p['player'])
        ids, out = self.players.get(n, set()), []

        def add(book, line, odds):   # model chance at the line: exact, or the nearest harder graded line (same as the board page)
            c = sorted([x for x in G if (x[0] >= line if sd == 'over' else x[0] <= line)], key=lambda x: x[0] if sd == 'over' else -x[0])
            if c and odds >= -150: out.append({'book': book, 'line': line, 'odds': odds, 'p': c[0][1], 'at': c[0][0]})
        for x in self.an.get(an) or []:
            if x.get('player_id') in ids and x.get('event_id') == g.get('id') and not x.get('is_live') and x.get('side') == sd and x.get('odds') is not None:
                add(x['book'], float(x['value']), float(x['odds']))
        for x in self.novig(g):
            if x['player'] == n and x['type'] == nv and x['side'] == sd: add('Novig', x['line'], float(x['odds']))
        for x in out: x['edge'] = x['p'] - brk(x['odds'])
        return max(out, key=lambda x: x['edge']) if out else {}


def odds_txt(o):
    try: o = float(o)
    except (TypeError, ValueError): return ''
    return f"{o:+.0f}"


def is_td(x):
    b = x.get('bet') or {}; g = x.get('grade') or {}
    return bool(g.get('td_bt')) or str(b.get('stat', '')) in ('Anytime TD', 'Touchdowns') or 'anytime' in str(x.get('stat', '')).lower()


def good_x(x):   # the board's goodX at the board's built prices, but no-backtest markets allowed (Dec 10 2026)
    g = x.get('grade') or {}
    if x.get('market') in ('total', 'teamtotal') or is_td(x) or g.get('over_limit'): return False
    return g.get('edge') is not None and g['edge'] > 0


NOBT = '\n⚠️ No backtested edge (market lost or was flat in the every-prop backtest)'


def prop_ok(p):
    if not p.get('price_ok', True) or not p.get('experts') or is_td(p): return False
    if p.get('status') in ('bet', 'profitable'): return True
    e = (p.get('best') or {}).get('edge')
    return bool(p.get('no_bt')) and e is not None and e > 0


def plays(g, live=None):
    """[(key, text)] for this game's profitable plays."""
    out = []
    for p in g.get('props') or []:
        if not prop_ok(p): continue
        b = p.get('best') or {}
        if live:
            now = live.best(g, p)
            if now == {} or (now and now['edge'] <= 0):
                print(f"skip {p['player']} {p.get('side')} {p.get('stat')}: no edge at current prices ({now or 'no price at -150 or better'})"); continue
            if now: b = dict(now, book=now['book'] + ' (now)')
        if b.get('line') is not None: b = dict(b, line=f"{float(b['line']):g}")
        ex = ', '.join(re.sub(r'\s*\((Action Network|SportsLine)\)$', '', e) for e in p.get('experts') or [])
        stat = str(p.get('stat', '')).title()
        txt = (f"**{p['player']} ({p.get('team', '')}) {p.get('side', '')} {b.get('line', p.get('expert_line', ''))} {stat}** "
               f"{odds_txt(b.get('odds'))} at {b.get('book', '?')}")
        if b.get('edge') is not None: txt += f", edge {b['edge'] * 100:.1f}%"
        if p.get('model_proj') is not None: txt += f", model {p['model_proj']:g}"
        if ex: txt += f". Analysts: {ex}"
        if p.get('status') not in ('bet', 'profitable'): txt += NOBT
        out.append((f"prop|{p['player']}|{p.get('stat')}|{p.get('side')}", txt))
    seen = set()
    for l in g.get('lines') or []:
        if not good_x(l): continue
        k = f"line|{l.get('market')}|{l.get('side')}"
        if k in seen: continue
        seen.add(k)
        grp = [x for x in g['lines'] if x.get('market') == l.get('market') and x.get('side') == l.get('side')]
        who = sorted({x.get('expert', '') for x in grp if x.get('expert')})
        gr = l['grade']
        txt = f"**{l.get('play')}** {odds_txt(gr.get('odds', l.get('odds')))}, edge {gr['edge'] * 100:.1f}%"
        if l.get('tier'): txt += f" (model grade {l['tier']})"
        txt += f". With it: {', '.join(who)}"
        if gr.get('no_bt'): txt += NOBT
        out.append((k, txt))
    for o in g.get('other_props') or []:
        if not good_x(o): continue
        k = f"other|{o.get('play')}"
        if k in seen: continue
        seen.add(k)
        gr = o['grade']
        if not o.get('expert'): continue
        out.append((k, f"**{o.get('play')}** {odds_txt(gr.get('odds', o.get('odds')))}, edge {gr['edge'] * 100:.1f}%. Analyst: {o.get('expert', '')}"
                       + (NOBT if gr.get('no_bt') else '')))
    return out


def main(sp, op):
    hook = 'dry' if os.environ.get('DRY_RUN') else os.environ.get('DISCORD_WEBHOOK', '').strip()
    try: state = json.load(open(sp))
    except Exception: state = {}
    state.setdefault('sent', {})
    now = datetime.now(timezone.utc)
    today = now.astimezone(ET).strftime('%Y-%m-%d')
    state['sent'] = {k: v for k, v in state['sent'].items() if v >= (now - timedelta(days=10)).strftime('%Y-%m-%d')}
    if not hook:
        json.dump(state, open(op, 'w')); print('DISCORD_WEBHOOK secret is not set'); return
    try: d = json.load(open(os.path.join(ROOT, 'nfl-data', 'pregame.json')))
    except Exception as e:
        json.dump(state, open(op, 'w')); print('no pre-game board', e); return
    sent = n = 0
    live = Live(d)
    for g in d.get('games') or []:
        try: start = datetime.fromisoformat(str(g['start']).replace('Z', '+00:00'))
        except Exception: continue
        if start <= now: continue   # only before kickoff
        kick = start.astimezone(ET).strftime('%a %-I:%M %p ET')
        for k, txt in plays(g, live):
            n += 1
            key = f"{g.get('id')}|{k}"
            if key in state['sent']: continue
            if post(hook, f"🏈 **New NFL bet** ({g['game']}, {kick})\n{txt}\n{PAGE}"):
                state['sent'][key] = today; sent += 1
    state['updated'] = now.isoformat()
    json.dump(state, open(op, 'w'))
    print(f'{n} profitable plays before kickoff; {sent} alerts sent')


if __name__ == '__main__':
    main(sys.argv[1], sys.argv[2])
