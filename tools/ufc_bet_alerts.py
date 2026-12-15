"""Discord alerts for UFC fights Aidan has bet (Dec 5 2026).
For every fight with one of his bets on the UFC Bet Card feed (bets he placed himself, incl. parlay legs):
  * UP NEXT   when the fight before it on the card ends (walkouts are next), so he can tune in. If that moment was missed
              (job started late), a "starting now" ping goes out when ESPN shows the fight live instead.
  * ROUND     (Dec 12 2026, Aidan: "send discord messages with your round score after each round") after each round of a fight
              he bet on: the Edge Sheet's round model score for that round (stats call, same weights as ufc-edge.html), its
              confidence, the main reason, and the running card. Round stats come from ufc-rounds.json (tools/ufc_live_rounds.py).
  * FOUL      (Dec 12 2026, Aidan: "send discord message if I maybe need to deduct point") when ESPN's play-by-play logs a low-blow or
              eye-poke pause in any fight on the card: round, clock and fight, so he can tap -1 on the Edge Sheet if the referee took
              a point (ESPN doesn't say whether a point was taken or who fouled).
  * FINAL     when the fight ends: winner, method (KO/TKO, submission, decision with scorecards) and each bet's result in
              units (never dollars). Parlays show the leg result and, once settled, the parlay result; a dead parlay is
              dropped from later alerts.
Reads the feed sheet (published CSV) and ESPN's public MMA scoreboard. A bet row with "off" in an "alerts" column, or with
a result already filled in, is skipped. Posts to the DISCORD_WEBHOOK_UFC secret (falls back to DISCORD_WEBHOOK).
Run by .github/workflows/ufc-bet-alerts.yml. usage: python3 tools/ufc_bet_alerts.py <state in> <state out> [dry]
Test hooks: UFC_FEED_FILE / UFC_ESPN_FILE (local files instead of the web), UFC_NOW (ISO time)."""
import csv, io, json, math, os, re, sys, time, unicodedata, urllib.request
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo

FEED = 'https://docs.google.com/spreadsheets/d/e/2PACX-1vRh_THlcmqAy7wyBjr-m4bEveLMNB-vbmKJfgzxejyBgaFZz-w15E8mFYWXNQ3pNZ7bBf0AGYq1ny_l/pub?output=csv'
ESPN = 'https://site.api.espn.com/apis/site/v2/sports/mma/ufc/scoreboard'
ETZ = ZoneInfo('America/New_York')
ICON = {'W': '✅', 'L': '❌', 'V': '➖', 'P': '⏳'}


def norm(s):
    s = unicodedata.normalize('NFKD', str(s or '').lower())
    return re.sub(r'\s+', ' ', re.sub(r'[^a-z ]', ' ', ''.join(c for c in s if not unicodedata.combining(c)))).strip()


def last(s): return (norm(s).split() or [''])[-1]


def now():
    return datetime.fromisoformat(os.environ['UFC_NOW']) if os.environ.get('UFC_NOW') else datetime.now(timezone.utc)


def get(url, js=True):
    for i in range(3):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0 (ufc-bet-alerts)'}), timeout=30) as r:
                b = r.read(); return json.loads(b) if js else b.decode('utf-8')
        except Exception:
            if i == 2: raise
            time.sleep(3)


def post(hook, text):
    if hook == 'dry': print('----\n' + text); return True
    data = json.dumps({'content': text[:1990], 'allowed_mentions': {'parse': []}}).encode()
    req = urllib.request.Request(hook, data=data, headers={'Content-Type': 'application/json', 'User-Agent': 'ufc-bet-alerts (prop-card, 1.0)'})
    for i in range(3):
        try: urllib.request.urlopen(req, timeout=30).read(); return True
        except urllib.error.HTTPError as e:
            if e.code == 429: time.sleep(float(json.loads(e.read() or b'{}').get('retry_after', 2)) + .5); continue
            print('discord error', e.code); return False
        except Exception as e: print('discord error', e); time.sleep(2)
    return False


# ---------- bets ----------
def market(t):   # same reading of a leg as the UFC card page (ufc.html legMarket)
    t = str(t or '')
    if re.search(r"doesn.?t go|not go|ends inside", t, re.I): return {'m': 'NOT_GTD'}
    if re.search(r'goes? (to )?the distance|goes to decision|\bGTD\b', t, re.I): return {'m': 'GTD'}
    ou = re.search(r'\b(over|under)\s*(\d\.5)', t, re.I)
    if ou: return {'m': ou.group(1).upper(), 'line': float(ou.group(2))}
    if re.search(r'inside the distance|\bITD\b|by finish', t, re.I): return {'m': 'ITD'}
    if re.search(r'decision|\bdec\b', t, re.I): return {'m': 'DEC'}
    if re.search(r'\bsub(mission)?\b', t, re.I): return {'m': 'SUB'}
    if re.search(r'\bt?ko\b', t, re.I): return {'m': 'KO'}
    return {'m': 'ML'}


def load_bets():
    txt = open(os.environ['UFC_FEED_FILE'], encoding='utf-8').read() if os.environ.get('UFC_FEED_FILE') else get(FEED, js=False)
    out = []
    for r in csv.DictReader(io.StringIO(txt)):
        r = {k.strip(): (v or '').strip() for k, v in r.items() if k}
        if not r.get('bet') or not r.get('fight') or r.get('result') or r.get('alerts', '').lower() == 'off': continue
        fs, ps = re.split(r'\s+\+\s+', r['fight']), re.split(r'\s*,\s*', r.get('pick', ''))
        texts = re.split(r'\s+\+\s+', re.sub(r'^[^:]*:\s*', '', r['bet']) if len(fs) > 1 else r['bet'])
        if len(fs) < 2: legs = [dict(fight=r['fight'], pick=r.get('pick', ''), text=r['bet'], **market(r.get('type', '') + ' ' + r['bet']))]
        else: legs = [dict(fight=f, pick=ps[i] if i < len(ps) else '', text=texts[i] if i < len(texts) else '', **market(texts[i] if i < len(texts) else '')) for i, f in enumerate(fs)]
        out.append(dict(key='|'.join([r['fight'], r['bet'], r.get('book', ''), r.get('odds', '')]), bet=r['bet'], odds=r.get('odds', ''),
                        book=r.get('book', ''), units=r.get('units', ''), legs=legs, parlay=len(legs) > 1))
    return out


def units_won(b):
    try:
        o, u = float(re.sub(r'[^0-9.+-]', '', b['odds'])), float(b['units'] or 1)
        return u * (o / 100 if o > 0 else 100 / -o)
    except ValueError: return None


def ufmt(x): return ('+' if x >= 0 else '−') + f'{abs(x):.2f}'.rstrip('0').rstrip('.') + 'u'


# ---------- ESPN ----------
def load_fights():
    if os.environ.get('UFC_ESPN_FILE'): evs = json.load(open(os.environ['UFC_ESPN_FILE'])).get('events', [])
    else:
        t = now().astimezone(ETZ); evs = []
        for d in (t.strftime('%Y%m%d'), (t - timedelta(days=1)).strftime('%Y%m%d')):   # late cards run past midnight ET
            try: evs += (get(ESPN + '?dates=' + d) or {}).get('events', [])
            except Exception as e: print('espn', d, e)
    fights, seen = [], set()
    for ev in evs:
        if ev.get('id') in seen: continue
        seen.add(ev.get('id'))
        for i, c in enumerate(ev.get('competitions', [])):
            cs = c.get('competitors', [])
            if len(cs) != 2: continue
            st = c.get('status') or {}
            how = next((d['type']['text'][len('Unofficial Winner'):].strip() for d in c.get('details', []) if str((d.get('type') or {}).get('text', '')).startswith('Unofficial Winner')), '')
            fights.append(dict(event=ev.get('id'), name=ev.get('shortName') or ev.get('name', ''), idx=i, id=c.get('id'), start=c.get('date', ''),
                               state=(st.get('type') or {}).get('state'), period=st.get('period') or 0, clock=st.get('displayClock') or '',
                               rounds=((c.get('format') or {}).get('regulation') or {}).get('periods') or 3, how=how,
                               cs=[dict(name=(x.get('athlete') or {}).get('displayName', ''), winner=bool(x.get('winner')),
                                        judges=[l.get('value') for l in ((x.get('linescores') or [{}])[0].get('linescores') or [])]) for x in cs],
                               link=f"https://www.espn.com/mma/fightcenter/_/id/{ev.get('id')}"))
    return fights


def fight_for(leg, fights):
    raw = re.split(r'\s+vs\.?\s+', leg['fight'], flags=re.I)
    if len(raw) != 2: return None
    names = [(norm(n), bool(re.search(r'(\.\.\.|…)\s*$', n))) for n in raw]   # Slip Drop can save cut-off names ("Rodrig...")
    def hit(nt, c):
        n, cut = nt
        if not n: return False
        if not cut: return norm(c['name']) == n or last(c['name']) == n.split(' ')[-1]
        return any(w.startswith(n.split(' ')[-1]) for w in norm(c['name']).split())
    return next((f for f in fights if all(any(hit(n, c) for c in f['cs']) for n in names)), None)


def is_dec(f): return (f['how'].lower().startswith('decision') if f['how'] else f['period'] >= f['rounds'] and f['clock'] == '5:00')


def method(f):
    w = next((c for c in f['cs'] if c['winner']), None)
    if is_dec(f):
        a, b = (f['cs'] if not w or w is f['cs'][0] else f['cs'][::-1])
        sc = [f'{int(x)}-{int(y)}' for x, y in zip(a['judges'], b['judges']) if x is not None and y is not None]
        if not w: kind = 'Draw'
        else:
            n = sum(1 for x, y in zip(a['judges'], b['judges']) if x is not None and y is not None and x > y)
            d = sum(1 for x, y in zip(a['judges'], b['judges']) if x is not None and x == y)
            kind = 'Decision' if not sc else 'Unanimous decision' if n == len(sc) else 'Majority decision' if n + d == len(sc) else 'Split decision'
        return kind + (' (' + ', '.join(sc) + ')' if sc else '')
    h = {'kotko': 'KO/TKO', 'submission': 'Submission'}.get(f['how'].lower(), f['how'] or 'Finish')
    return f"{h} · R{f['period']} {f['clock']}"


def grade(leg, f):
    if not f or f['state'] != 'post': return 'P'
    w = next((c for c in f['cs'] if c['winner']), None)
    mine = bool(w and leg['pick'] and (norm(w['name']) == norm(leg['pick']) or last(w['name']) == last(leg['pick'])))
    dec = is_dec(f)
    mins = (f['period'] - 1) * 5 + (int(f['clock'].split(':')[0]) + int(f['clock'].split(':')[1]) / 60 if ':' in f['clock'] else 5)
    m = leg['m']
    if m == 'ML': return 'V' if not w else 'W' if mine else 'L'
    if m == 'GTD': return 'W' if dec else 'L'
    if m == 'NOT_GTD': return 'L' if dec else 'W'
    if m in ('OVER', 'UNDER'):
        if abs(mins - leg['line'] * 5) < 1e-6: return 'V'
        return 'W' if (mins > leg['line'] * 5) == (m == 'OVER') else 'L'
    if m == 'DEC': return 'W' if mine and dec else 'L'
    if m == 'ITD': return 'W' if mine and not dec else 'L'
    if not mine or dec: return 'L'
    if not f['how']: return 'P'   # KO vs submission not posted yet
    return 'W' if (m == 'KO') == (f['how'].lower() == 'kotko') else 'L'


def bet_grade(b, fights):
    gs = [grade(l, fight_for(l, fights)) for l in b['legs']]
    if 'L' in gs: return 'L', gs
    if all(g in 'WV' for g in gs): return ('V' if all(g == 'V' for g in gs) else 'W'), gs
    return 'P', gs


def short_fight(f): return ' vs '.join(c['name'] for c in f['cs'])


def bet_line(b):
    return f"{b['bet']} ({b['odds']}{', ' + b['book'] if b['book'] else ''})" + (f" · {b['units']}u" if b['units'] else '')


CORE = 'https://sports.core.api.espn.com/v2/sports/mma/leagues/ufc/events/{e}/competitions/{c}/plays?limit=1000'
FOULR = {'Low Blow': 'Low blow', 'Eye Poke': 'Eye poke'}
NOTES_API = 'https://api.github.com/repos/23aatrain/prop-card/contents/ufc-live-notes.json?ref=main'


def gh_json(url, env_file):
    if os.environ.get(env_file): return json.load(open(os.environ[env_file]))
    h = {'Accept': 'application/vnd.github.raw', 'User-Agent': 'ufc-bet-alerts (prop-card, 1.0)'}
    if os.environ.get('GH_TOKEN'): h['Authorization'] = 'Bearer ' + os.environ['GH_TOKEN']
    try: return json.loads(urllib.request.urlopen(urllib.request.Request(url, headers=h), timeout=30).read())
    except Exception as e: print('gh', url, e); return {}


def foul_alerts(S, fights, hook, t):
    """A Discord note for every low-blow / eye-poke pause ESPN logs in a fight on the card (live, or ended in the last 10 minutes)."""
    S.setdefault('fouls', {}); S.setdefault('foul_seen_post', {})
    for f in fights:
        k = f"{f['event']}|{f['id']}"
        if f['state'] == 'pre': continue
        quiet = False
        if f['state'] == 'post':
            if k not in S['foul_seen_post'] and k not in S['fouls']: quiet = True   # already over when first seen: record its fouls, don't post them
            first = S['foul_seen_post'].setdefault(k, t.isoformat())
            if not quiet and (t - datetime.fromisoformat(first)).total_seconds() > 600: continue
        try:
            if os.environ.get('UFC_PLAYS_FILE'): items = json.load(open(os.environ['UFC_PLAYS_FILE'])).get(k, [])
            else: items = (get(CORE.format(e=f['event'], c=f['id'])) or {}).get('items', [])
        except Exception as e: print('plays', k, e); continue
        done = S['fouls'].setdefault(k, [])
        for p in items:
            m = re.match(r'^Pause Reason (.*)$', (p.get('type') or {}).get('text', ''))
            if not m or m.group(1) not in FOULR: continue
            r, clk = (p.get('period') or {}).get('number'), (p.get('clock') or {}).get('displayValue', '')
            fid = str(p.get('id') or f"{r}|{clk}|{m.group(1)}")
            if fid in done: continue
            msg = (f"⚠️ **{FOULR[m.group(1)]} pause: {short_fight(f)}** · R{r} {clk}\n"
                   "ESPN doesn't say who fouled or if a point was taken. If the ref takes a point, tap **−1** for that fighter in this round on the Edge Sheet "
                   "so my round score counts it: <https://23aatrain.github.io/prop-card/ufc.html#edge>")
            if quiet or post(hook, msg): done.append(fid)


# ---------- round scores (same stats model as ufc-edge.html roundProb / roundWhy) ----------
RW = {"sig": 0.04438, "head": 0.05796, "tot": 0.00314, "kd": 2.09019, "td": 0.36351, "ctrl": 0.51407, "sub": 0.88042, "sigatt": -0.00025,
      "lr_sig": 0.83678, "lr_tot": 0.65511, "tdfail": -0.10725}
ROUNDS_API = 'https://api.github.com/repos/23aatrain/prop-card/contents/ufc-rounds.json?ref=main'


def load_rounds():
    if os.environ.get('UFC_ROUNDS_FILE'): return json.load(open(os.environ['UFC_ROUNDS_FILE']))
    h = {'Accept': 'application/vnd.github.raw', 'User-Agent': 'ufc-bet-alerts (prop-card, 1.0)'}
    if os.environ.get('GH_TOKEN'): h['Authorization'] = 'Bearer ' + os.environ['GH_TOKEN']
    try: return json.loads(urllib.request.urlopen(urllib.request.Request(ROUNDS_API, headers=h), timeout=30).read())
    except Exception as e: print('rounds', e); return {}


def round_prob(a, b):   # P(fighter a wins the round)
    lr = lambda x, y: math.log(((x or 0) + 2) / ((y or 0) + 2))
    d = {'lr_sig': lr(a.get('sig'), b.get('sig')), 'lr_tot': lr(a.get('tot'), b.get('tot')),
         'tdfail': ((a.get('tdatt') or 0) - (a.get('td') or 0)) - ((b.get('tdatt') or 0) - (b.get('td') or 0))}
    z = sum(w * (d[k] if k in d else (a.get(k) or 0) - (b.get(k) or 0)) for k, w in RW.items())
    return 1 / (1 + math.exp(-z))


def round_why(ra, rb, a_win, nw, nl):
    W, Lr, s = (ra, rb, 1) if a_win else (rb, ra, -1)
    g = lambda k: (ra.get(k) or 0) - (rb.get(k) or 0)
    lr = lambda x, y: math.log(((x or 0) + 2) / ((y or 0) + 2))
    parts = {'strikes': s * (RW['sig'] * g('sig') + RW['head'] * g('head') + RW['tot'] * g('tot') + RW['sigatt'] * g('sigatt') + RW['lr_sig'] * lr(ra.get('sig'), rb.get('sig')) + RW['lr_tot'] * lr(ra.get('tot'), rb.get('tot'))),
             'kd': s * RW['kd'] * g('kd'), 'td': s * (RW['td'] * g('td') + RW['tdfail'] * (((ra.get('tdatt') or 0) - (ra.get('td') or 0)) - ((rb.get('tdatt') or 0) - (rb.get('td') or 0)))),
             'ctrl': s * RW['ctrl'] * g('ctrl'), 'sub': s * RW['sub'] * g('sub')}
    i = lambda x: int(round(x or 0))
    say = {'strikes': lambda: (f"out-landed {nl} {i(W.get('sig'))}-{i(Lr.get('sig'))} in significant strikes" if (W.get('sig') or 0) > (Lr.get('sig') or 0)
                                else f"landed more total strikes, {i(W.get('tot'))}-{i(Lr.get('tot'))}" if (W.get('tot') or 0) > (Lr.get('tot') or 0) else 'edged the striking'),
           'kd': lambda: 'scored a knockdown' if i(W.get('kd')) == 1 else f"scored {i(W.get('kd'))} knockdowns",
           'td': lambda: f"landed {i(W.get('td'))} takedown{'s' if i(W.get('td')) != 1 else ''}" if (W.get('td') or 0) > (Lr.get('td') or 0) else f"{nl} went {i(Lr.get('td'))} for {i(Lr.get('tdatt'))} on takedowns",
           'ctrl': lambda: f"had {(W.get('ctrl') or 0):.1f} min of control time", 'sub': lambda: 'threatened with a submission'}
    order = [k for k in sorted(parts, key=lambda k: -parts[k]) if parts[k] > 0.15][:2] or [max(parts, key=parts.get)]
    return '; '.join(say[k]() for k in order)


NOTES = {}


def rounds_key(R, f, fights):
    """The ufc-rounds.json entry (fighter A's name) for this fight. Full name first; a last name alone counts only when no other fight
    on the card has it (Dec 15 2026: Yair and Daniel Rodriguez are both on the Jan 16 card)."""
    key = next((n for n in R if norm(n) in {norm(c['name']) for c in f['cs']}), None)
    if key: return key
    taken = {last(c['name']) for x in fights if x['id'] != f['id'] and x['event'] == f['event'] for c in x['cs']}
    return next((n for n in R if last(n) in {last(c['name']) for c in f['cs']} and last(n) not in taken), None)


def round_alerts(S, per, fights, hook, t):
    """One Discord message per finished round of each fight he bet on (straight bets and parlay legs)."""
    R = (load_rounds() or {}).get('fights') or {}
    global NOTES
    nj = gh_json(NOTES_API, 'UFC_NOTES_FILE') or {}
    NOTES = (nj.get('fights') or {}) if str(nj.get('date', '')) in {(now().astimezone(ETZ) - timedelta(days=d)).strftime('%Y%m%d') for d in (0, 1)} or os.environ.get('UFC_NOTES_FILE') else {}
    if not R: return
    S.setdefault('rounds', {})
    for fid, (f, items) in sorted(per.items(), key=lambda x: (x[1][0]['event'], x[1][0]['idx'])):
        k = f"{f['event']}|{fid}"
        if f['state'] == 'pre': continue
        fin = S['final'].get(k)
        if fin and (t - datetime.fromisoformat(fin)).total_seconds() > 20 * 60: continue   # long over: don't replay old rounds
        key = rounds_key(R, f, fights)
        if not key: continue
        a = next((c['name'] for c in f['cs'] if norm(c['name']) == norm(key)), None) or next(c['name'] for c in f['cs'] if last(c['name']) == last(key))
        b = next(c['name'] for c in f['cs'] if c['name'] != a)
        rounds = R[key]; done = S['rounds'].setdefault(k, [])
        DED = ((NOTES.get(key) or {}).get('ded') or {})
        new = sorted((n for n in rounds if n not in done and isinstance(rounds[n], dict) and 'a' in rounds[n]), key=int)
        if f['state'] == 'post' and not f['how'] and str(f['period']) in new and not fin: new = [n for n in new if n != str(f['period'])]   # wait for the method
        if not new: continue
        # skip a round with no recorded action yet (ESPN lag): it is posted on a later check
        tally = {'a': 0, 'b': 0}
        for n in sorted(rounds, key=int):
            ra, rb = rounds[n]['a'], rounds[n]['b']
            if not any((ra.get(x) or 0) + (rb.get(x) or 0) for x in ('sig', 'tot', 'td', 'ctrl')): break
            p = round_prob(ra, rb); aw = p >= 0.5
            ten8 = abs((ra.get('kd') or 0) - (rb.get('kd') or 0)) >= 2 or abs((ra.get('sig') or 0) - (rb.get('sig') or 0)) >= 40
            sa, sb = (10, 9) if aw else (9, 10)
            da, db = int((DED.get('a') or {}).get(str(n), 0) or 0), int((DED.get('b') or {}).get(str(n), 0) or 0)
            sa -= da; sb -= db
            tally['a'] += sa; tally['b'] += sb
            if n not in new: continue
            if f['state'] == 'post' and not is_dec(f) and int(n) >= (f['period'] or 0):   # the round that ended in a finish: no round score
                done.append(n); continue
            c = max(p, 1 - p); conf = 'High' if c >= 0.85 else 'Medium' if c >= 0.65 else 'Toss-up'
            win, lose = (a, b) if aw else (b, a)
            sl = lambda x: x.split(' ')[-1]
            bets = []
            for bb, i in items:
                bets.append(f"parlay leg {bb['legs'][i]['text']}" if bb['parlay'] else bb['bet'])
            dtxt = (f" (after −{da} {sl(a)}" if da else '') + (f"{', ' if da else ' ('}−{db} {sl(b)}" if db else '') + (')' if da or db else '')
            msg = (f"🥊 **R{n}: {win} 10-9{(' → ' + sl(a) + ' ' + str(sa) + '-' + str(sb) + ' ' + sl(b) + dtxt) if da or db else ''}** ({conf}, {round(c * 100)}%) · {sl(a)} vs {sl(b)}\n"
                   f"{sl(win)} {round_why(ra, rb, aw, sl(win), sl(lose))}." + (" Could be a 10-8." if ten8 else '') + "\n"
                   f"My card after R{n}: {sl(a)} {tally['a']}-{tally['b']} {sl(b)}" + (f" · your bet: {'; '.join(bets)}" if bets else ''))
            if post(hook, msg): done.append(n)
            else: break


# ---------- main ----------
def main(sin, sout, hook):
    S = json.load(open(sin)) if os.path.exists(sin) else {}
    for k in ('up', 'final', 'post_seen', 'dead'): S.setdefault(k, {})
    bets, fights = load_bets(), load_fights()
    t = now()
    # running order per event (ESPN lists the card in order: first prelim ... main event)
    by_ev = {}
    for f in fights: by_ev.setdefault(f['event'], []).append(f)
    on_deck = set()
    for ev, fs in by_ev.items():
        fs.sort(key=lambda f: f['idx'])
        if any(f['state'] == 'in' for f in fs): continue          # the next fight is on deck only once the current one ends
        done = [i for i, f in enumerate(fs) if f['state'] in ('in', 'post')]
        nxt = next((f for i, f in enumerate(fs) if f['state'] == 'pre' and i > (max(done) if done else -1)), None)
        if nxt:
            try: st = datetime.fromisoformat(nxt['start'].replace('Z', '+00:00'))
            except ValueError: st = t
            if t >= st - timedelta(minutes=20): on_deck.add(nxt['id'])

    # bets per fight
    per = {}
    for b in bets:
        if S['dead'].get(b['key']): continue
        for i, l in enumerate(b['legs']):
            f = fight_for(l, fights)
            if f: per.setdefault(f['id'], (f, []))[1].append((b, i))

    for fid, (f, items) in sorted(per.items(), key=lambda x: (x[1][0]['event'], x[1][0]['idx'])):
        k = f"{f['event']}|{fid}"
        # ---- up next / starting now ----
        if not S['up'].get(k) and not S['final'].get(k) and (fid in on_deck or f['state'] == 'in'):
            head = (f"🔔 **Up next: {short_fight(f)}**" if f['state'] == 'pre' else f"🟢 **Starting now: {short_fight(f)}**") + f" · {f['rounds']} rounds"
            lines = []
            for b, i in items:
                if b['parlay']:
                    g, gs = bet_grade(b, fights)
                    lines.append(f"• Parlay leg: **{b['legs'][i]['text']}** — {len(b['legs'])}-leg parlay {b['odds']}" +
                                 (f" ({gs.count('W')} of {len(gs)} won so far)" if gs.count('W') else ''))
                else: lines.append('• ' + bet_line(b))
            if post(hook, '\n'.join([head] + lines + [f"<{f['link']}>"])): S['up'][k] = t.isoformat()
        # ---- final ----
        if f['state'] == 'post' and not S['final'].get(k):
            S['post_seen'].setdefault(k, t.isoformat())
            waited = (t - datetime.fromisoformat(S['post_seen'][k])).total_seconds()
            if not f['how'] and waited < 240: continue           # give ESPN a few minutes to post the method
            w = next((c for c in f['cs'] if c['winner']), None)
            loser = next((c for c in f['cs'] if c is not w), None)
            head = (f"🏁 **Final: {w['name']} def. {loser['name']}**" if w else f"🏁 **Final: {short_fight(f)} — no winner**") + f" — {method(f)}"
            lines = []
            for b, i in items:
                g, gs = bet_grade(b, fights)
                if not b['parlay']:
                    u = units_won(b); res = {'W': f"won {ufmt(u)}" if u is not None else 'won', 'L': f"lost −{b['units'] or 1}u", 'V': 'void (stake back)', 'P': 'waiting on the official method'}[g]
                    lines.append(f"{ICON[g]} {b['bet']} ({b['odds']}) — {res}")
                else:
                    lg = gs[i]
                    s = f"{ICON[lg]} Parlay leg **{b['legs'][i]['text']}** — {'hit' if lg == 'W' else 'missed' if lg == 'L' else 'void' if lg == 'V' else 'pending'}"
                    if g == 'L': s += ' · ❌ parlay lost'; S['dead'][b['key']] = 1
                    elif g == 'W': u = units_won(b); s += f" · 🎉 **parlay won {ufmt(u) if u is not None else ''}**"; S['dead'][b['key']] = 1
                    elif g == 'V': s += ' · parlay void'; S['dead'][b['key']] = 1
                    else:
                        left = [b['legs'][j]['text'] for j, x in enumerate(gs) if x == 'P']
                        s += f" · {gs.count('W')} of {len(gs)} won, still need: {', '.join(left)}"
                    lines.append(s)
            if post(hook, '\n'.join([head] + lines)): S['final'][k] = t.isoformat()

    try: foul_alerts(S, fights, hook, t)
    except Exception as e: print('foul alerts failed', e)
    try: round_alerts(S, per, fights, hook, t)
    except Exception as e: print('round alerts failed', e)
    S['debug'] = {'bets': [[l['fight'] for l in b['legs']] for b in bets], 'fights': [f"{short_fight(f)}: {f['state']}" for f in fights],
                  'matched': [f"{x[0]['cs'][0]['name']}: {[b['bet'] for b, _ in x[1]]}" for x in per.values()], 'on_deck': sorted(on_deck)}
    S['updated'] = t.isoformat()
    json.dump(S, open(sout, 'w'), indent=1)
    # tell the workflow whether to keep going: 0 = keep polling, 3 = nothing left today
    pend = [f for f in fights if f['state'] in ('pre', 'in')]
    if not fights: return 3
    if not pend:
        return 0 if any(f['state'] == 'post' and f"{f['event']}|{f['id']}" in {f"{x[0]['event']}|{fid}" for fid, x in per.items()} and not S['final'].get(f"{f['event']}|{f['id']}") for f in fights) else 3
    nxt = min(datetime.fromisoformat(f['start'].replace('Z', '+00:00')) for f in pend)
    return 3 if (nxt - t).total_seconds() > 3 * 3600 and not any(f['state'] == 'in' for f in fights) else 0


if __name__ == '__main__':
    dry = len(sys.argv) > 3 and sys.argv[3] == 'dry'
    hook = 'dry' if dry else (os.environ.get('DISCORD_WEBHOOK_UFC') or os.environ.get('DISCORD_WEBHOOK') or '')
    if not hook: print('no Discord webhook set'); sys.exit(1)
    sys.exit(main(sys.argv[1], sys.argv[2], hook))
