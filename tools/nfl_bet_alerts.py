"""Discord alert when a new profitable NFL bet shows up on the pre-game board (Aidan, Nov 29 2026: an NFL version of the CBB
"new bet is profitable" alert).

Reads nfl-data/pregame.json (written by the NFL props pre-game check before each window) and posts each play that the board's
"Profitable only" view counts, once, before kickoff:
  - player props marked "bet" or "profitable" (analysts up on that prop type, priced -150 or better, backtested markets only)
  - game lines (spread / moneyline) and other props whose grade has a positive edge; never game totals or team totals (not bet,
    Nov 26 2026), never anytime TD, never over the -150 limit.
  - Aidan, Dec 10 2026: also plays in a "No backtested edge" market when the model edge is positive and a (profitable) analyst
    is on it. Those are tagged "No backtested edge" in the message so they read apart from backtested plays. Anytime TD stays out.
The board page also re-prices plays live; this job uses the prices the board was built with. Units / odds only, no dollars.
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


def plays(g):
    """[(key, text)] for this game's profitable plays."""
    out = []
    for p in g.get('props') or []:
        if not prop_ok(p): continue
        b = p.get('best') or {}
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
    for g in d.get('games') or []:
        try: start = datetime.fromisoformat(str(g['start']).replace('Z', '+00:00'))
        except Exception: continue
        if start <= now: continue   # only before kickoff
        kick = start.astimezone(ET).strftime('%a %-I:%M %p ET')
        for k, txt in plays(g):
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
