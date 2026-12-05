"""Discord alerts for UFC fights Aidan has bet (Dec 5 2026).
For every fight with one of his bets on the UFC Bet Card feed (bets he placed himself, incl. parlay legs):
  * UP NEXT   when the fight before it on the card ends (walkouts are next), so he can tune in. If that moment was missed
              (job started late), a "starting now" ping goes out when ESPN shows the fight live instead.
  * FINAL     when the fight ends: winner, method (KO/TKO, submission, decision with scorecards) and each bet's result in
              units (never dollars). Parlays show the leg result and, once settled, the parlay result; a dead parlay is
              dropped from later alerts.
Reads the feed sheet (published CSV) and ESPN's public MMA scoreboard. A bet row with "off" in an "alerts" column, or with
a result already filled in, is skipped. Posts to the DISCORD_WEBHOOK_UFC secret (falls back to DISCORD_WEBHOOK).
Run by .github/workflows/ufc-bet-alerts.yml. usage: python3 tools/ufc_bet_alerts.py <state in> <state out> [dry]
Test hooks: UFC_FEED_FILE / UFC_ESPN_FILE (local files instead of the web), UFC_NOW (ISO time)."""
import csv, io, json, os, re, sys, time, unicodedata, urllib.request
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
