"""Live per-round stats for the UFC Edge Sheet's round scoring (ufc-edge.html), recorded from ESPN while a card is on.
ESPN's live MMA feed often has only fight totals (no per-round split), so the page used to score rounds only when someone had it
open at the end of each round. This job does that bookkeeping on GitHub instead: every ~20 seconds during a card it reads each live
bout's totals and ESPN's play-by-play; while a bout is between rounds (Round End logged, next Round Start not yet) or just finished,
it stores the totals as that round's end-of-round totals, and each round's stats = end totals minus the previous round's.
Output: ufc-rounds.json, the file the page already reads ({"date", "source", "updated", "fights": {fighter A: {round: {a, b}}}}),
keyed by the card's fighter A from window.LIVECARD in ufc-edge.html. Rounds missed (job not running yet) stay blank; official UFCStats
rounds, when added after the card, replace this file. "snaps" keeps the raw end-of-round totals so a restarted run can continue.
Run by .github/workflows/ufc-live-rounds.yml. Usage: python3 tools/ufc_live_rounds.py [max_minutes]"""
import json, os, re, subprocess, sys, time, unicodedata, urllib.request
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, 'ufc-rounds.json')
SITE = 'https://site.api.espn.com/apis/site/v2/sports/mma/ufc/scoreboard?dates='
CORE = 'https://sports.core.api.espn.com/v2/sports/mma/leagues/ufc/events/{e}/competitions/{c}'
norm = lambda s: re.sub(r'[^a-z]', '', unicodedata.normalize('NFD', str(s)).encode('ascii', 'ignore').decode().lower())
last = lambda s: norm(str(s).split()[-1]) if str(s).split() else ''
def get(url):
    for i in range(3):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={'User-Agent': 'ufc-live-rounds'}), timeout=20) as r: return json.load(r)
        except Exception as e:
            if i == 2: print('fetch failed', url, e, flush=True); return None
            time.sleep(2)
def totals(e, c, x):
    j = get(CORE.format(e=e, c=c) + f'/competitors/{x}/statistics/0')
    if not j: return None
    o = {}
    for cat in (j.get('splits') or {}).get('categories', []):
        for s in cat.get('stats', []): o[s['name']] = s.get('value'); o[s['name'] + '_d'] = s.get('displayValue')
    if not o: return None
    ctrl = str(o.get('timeInControl_d') or '0:00').split(':')
    return dict(sig=o.get('sigStrikesLanded') or 0, sigatt=o.get('sigStrikesAttempted') or 0, tot=o.get('totalStrikesLanded') or 0,
                head=sum(o.get(f'sig{p}HeadStrikesLanded') or 0 for p in ('Distance', 'Clinch', 'Ground')), kd=o.get('knockDowns') or 0,
                td=o.get('takedownsLanded') or 0, tdatt=o.get('takedownsAttempted') or 0, sub=o.get('submissions') or 0,
                ctrl=round((float(ctrl[0] or 0) + float(ctrl[1] or 0) / 60) if len(ctrl) == 2 else 0, 2))
def minus(a, b): return {k: round(max(0, a[k] - b.get(k, 0)), 2) for k in a}   # ESPN sometimes revises totals down: never a negative round
def build_rounds(snaps, cur):
    """Per-round stats from the end-of-round snapshots. ESPN keeps revising a bout's totals for several minutes after it ends (Dec 5 2026:
    Adesanya-Kopylov moved 15 strikes one way and 11 the other); those late fixes are mostly strikes its live feed missed in earlier rounds,
    so instead of dumping them all into the last round, the change after the horn ('_final') is spread over the rounds in proportion to each
    round's own count of that stat. On the Dec 5 card this scored 17/20 live-recorded rounds with the judges, against 16/20 with everything in the last round."""
    rounds = {}
    for n in range(1, cur + 1):
        e1, e0 = snaps.get(str(n)), snaps.get(str(n - 1))
        if e1 and n == 1: rounds[str(n)] = {'a': {k: max(0, v) for k, v in e1['a'].items()}, 'b': {k: max(0, v) for k, v in e1['b'].items()}}
        elif e1 and e0: rounds[str(n)] = {'a': minus(e1['a'], e0['a']), 'b': minus(e1['b'], e0['b'])}
    fin, horn = snaps.get('_final'), snaps.get(str(cur))
    if fin and horn and len(rounds) == cur:
        for s in 'ab':
            for k in fin[s]:
                d = fin[s][k] - horn[s].get(k, 0)
                if not d: continue
                if k not in ('sig', 'sigatt', 'tot', 'head'):      # takedowns, knockdowns, subs, control: lumpy and rarely missed live, so they stay in the last round
                    r = rounds[str(cur)]; r[s][k] = round(max(0, r[s].get(k, 0) + d), 2); continue
                w = {n: max(r[s].get(k, 0), 0) + 1 for n, r in rounds.items()}; W = sum(w.values()); left = d
                for n, r in sorted(rounds.items(), key=lambda x: int(x[0])):   # whole strikes; the rounding remainder goes to the last round
                    add = left if n == str(cur) else round(d * w[n] / W); left -= add
                    r[s][k] = max(0, r[s].get(k, 0) + add)
    return rounds
def card():
    try:
        s = open(os.path.join(ROOT, 'ufc-edge.html'), encoding='utf-8').read()
        return json.loads(re.search(r'window\.LIVECARD\s*=\s*(\{.*?\});\s*</script>', s, re.S).group(1))
    except Exception as e: print('no LIVECARD:', e); return None
def push(msg):
    """Commit only ufc-rounds.json on top of the latest main (other jobs push to main too), retrying a few times."""
    run = lambda c: subprocess.run(c, shell=True, cwd=ROOT, capture_output=True, text=True)
    content = open(OUT, encoding='utf-8').read()
    for i in range(4):
        r = run('git fetch -q origin main && git reset -q --hard origin/main')
        if r.returncode: print('fetch failed', r.stderr.strip(), flush=True); time.sleep(4); continue
        # Merge, don't overwrite (Dec 5 2026 this job wiped the UFCStats rounds added for the first three bouts): fights on main that this
        # run didn't record, and any fight listed in "official" (UFCStats rounds added after the card), keep main's rows.
        try:
            O, D = json.load(open(OUT, encoding='utf-8')), json.loads(content)
            if str(O.get('date')) == str(D.get('date')):
                off = set(O.get('official') or []) | set(D.get('official') or [])
                for k, v in (O.get('fights') or {}).items():
                    if k in off or k not in (D.get('snaps') or {}): D['fights'][k] = v
                if off: D['official'] = sorted(off)
                for k in ('note',):
                    if k in O and k not in D: D[k] = O[k]
                content = json.dumps(D, indent=1, ensure_ascii=False) + '\n'
        except Exception as e: print('merge skipped:', e, flush=True)
        open(OUT, 'w', encoding='utf-8').write(content)
        if run('git diff --quiet -- ufc-rounds.json').returncode == 0: return
        r = run(f'git add ufc-rounds.json && git -c user.name="ufc-live-rounds" -c user.email="actions@users.noreply.github.com" commit -qm "{msg}" && git push -q origin HEAD:main')
        if r.returncode == 0: print('pushed:', msg, flush=True); return
        print('push failed, retrying:', (r.stderr or r.stdout).strip()[:300], flush=True); time.sleep(4)
    open(OUT, 'w', encoding='utf-8').write(content)
def main(max_min):
    end = time.time() + max_min * 60
    today = datetime.now(ZoneInfo('America/New_York'))
    days = [today.strftime('%Y%m%d'), (today - timedelta(days=1)).strftime('%Y%m%d')]   # late cards run past midnight ET
    idle_since = None
    while time.time() < end:
        L = card(); ev = None
        for d in days:
            j = get(SITE + d)
            for e in (j or {}).get('events', []):
                if any((c.get('status') or {}).get('type', {}).get('state') == 'in' for c in e.get('competitions', [])) or d == days[0]: ev = ev or e
        if not ev or not L: print('no UFC event today or no card on the page; done', bool(ev), bool(L), flush=True); return
        comps = ev.get('competitions', [])
        states = [(c.get('status') or {}).get('type', {}).get('state') for c in comps]
        if 'in' not in states and 'pre' not in states:          # whole card final: keep going 15 minutes for late stat corrections
            idle_since = idle_since or time.time()
            if time.time() - idle_since > 900: print('card over; done'); return
        elif 'in' not in states and min((datetime.fromisoformat(c['date'].replace('Z', '+00:00')) for c, s in zip(comps, states) if s == 'pre'), default=None) is not None:
            nxt = min(datetime.fromisoformat(c['date'].replace('Z', '+00:00')) for c, s in zip(comps, states) if s == 'pre')
            if (nxt - datetime.now(ZoneInfo('UTC'))).total_seconds() > 3 * 3600: print('next bout more than 3 hours away; done'); return
        D = json.load(open(OUT, encoding='utf-8')) if os.path.exists(OUT) else {}
        if str(D.get('date')) == str(L['date']) and not str(D.get('source', '')).startswith('ESPN live'):
            print('official rounds already posted for this card; done'); return
        if str(D.get('date')) != str(L['date']):
            D = {'date': str(L['date']), 'source': 'ESPN live (end-of-round totals, recorded by tools/ufc_live_rounds.py)', 'updated': '', 'fights': {}, 'snaps': {}}
        changed = []
        for c in comps:
            st = (c.get('status') or {}).get('type', {}); final = st.get('name') == 'STATUS_FINAL'
            if st.get('state') == 'pre': continue
            comp = c.get('competitors', [])
            fa = next((f for f in L['fights'] if {last(f['a']), last(f['b'])} == {last(x['athlete']['displayName']) for x in comp}), None)
            if not fa: continue
            A = next(x for x in comp if last(x['athlete']['displayName']) == last(fa['a'])); B = next(x for x in comp if x is not A)
            key = fa['a']
            if key in (D.get('official') or []): continue          # official UFCStats rounds already posted for this bout
            snaps = D['snaps'].setdefault(key, {})
            if final and snaps.get('_final_at') and time.time() - snaps['_final_at'] > 900: continue   # settled
            p = get(CORE.format(e=ev['id'], c=c['id']) + '/plays?limit=1000')
            if not p: continue
            starts, ends = set(), set()
            for x in p.get('items', []):
                t = (x.get('type') or {}).get('text'); n = (x.get('period') or {}).get('number')
                if t == 'Round Start': starts.add(n)
                if t == 'Round End': ends.add(n)
            cur = max(starts) if starts else 0
            if st.get('name') == 'STATUS_END_OF_ROUND' and (c.get('status') or {}).get('period'):   # ESPN's status can show the break before the play-by-play logs Round End
                cur = int(c['status']['period']); ends.add(cur)
            if not cur or (cur not in ends and not final):
                print(time.strftime('%H:%M:%S'), key, 'round', cur, 'in progress', flush=True); continue          # mid-round: nothing to record
            ta, tb = totals(ev['id'], c['id'], A['id']), totals(ev['id'], c['id'], B['id'])
            if not ta or not tb: print('no totals for', key, flush=True); continue
            if final and snaps.get('_final_at') and str(cur) in snaps:       # after the horn: keep the horn snapshot, store ESPN's later fixes apart
                if snaps.get('_final') != {'a': ta, 'b': tb} and snaps[str(cur)] != {'a': ta, 'b': tb}:
                    snaps['_final'] = {'a': ta, 'b': tb}; changed.append(f"{key} post-fight stat fix"); print('post-fight fix', key, 'sig', ta['sig'], tb['sig'], flush=True)
            elif snaps.get(str(cur)) != {'a': ta, 'b': tb}:
                snaps[str(cur)] = {'a': ta, 'b': tb}; changed.append(f"{key} end of R{cur} totals"); print('snapshot', key, 'R', cur, 'sig', ta['sig'], tb['sig'], flush=True)
            if final and not snaps.get('_final_at'): snaps['_final_at'] = time.time()
            rounds = build_rounds(snaps, cur)
            if rounds and D['fights'].get(key) != rounds: D['fights'][key] = rounds; changed.append(f"{key} rounds {','.join(sorted(rounds))}")
        if changed:
            D['updated'] = datetime.now(ZoneInfo('America/New_York')).strftime('%b %d %I:%M:%S %p ET')
            json.dump(D, open(OUT, 'w', encoding='utf-8'), indent=1, ensure_ascii=False); open(OUT, 'a').write('\n')
            push('UFC live rounds: ' + ', '.join(changed))
        time.sleep(20)
if __name__ == '__main__':
    main(float(sys.argv[1]) if len(sys.argv) > 1 else 345)
