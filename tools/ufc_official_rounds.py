"""Official per-round stats from UFCStats for the card on the UFC Edge Sheet (ufc-edge.html's window.LIVECARD).
Run the morning after a card (the Sunday "UFC official round stats" scheduled task). For every bout of the card that UFCStats has posted, it writes that
bout's round-by-round stats into ufc-rounds.json (the same {round: {a, b}} shape the live job writes, keyed by the card's fighter A) and lists
the bout in "official", so tools/ufc_live_rounds.py never overwrites it and the page scores rounds from official numbers instead of ESPN's
live counts (Dec 5 2026: ESPN's live split had Adesanya-Kopylov R1 at 17-3 significant strikes; UFCStats has 19-7).
Once every bout that took place is official, "source" switches to UFCStats, which also tells the live job the card is done.
UFCStats now shows scripts a bot check, so the stats are read in a real browser with tools/ufc_official_rounds.js (the Sunday-morning
scheduled task does this in the built-in browser) and passed in with --json.
Usage: python3 tools/ufc_official_rounds.py --json stats.json [--dry-run]   (without --json it tries UFCStats directly)"""
import html, json, os, re, subprocess, sys, time, unicodedata, urllib.request
from datetime import datetime
from zoneinfo import ZoneInfo
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, 'ufc-rounds.json')
BASE = 'https://www.ufcstats.com'
norm = lambda s: re.sub(r'[^a-z]', '', unicodedata.normalize('NFD', str(s)).encode('ascii', 'ignore').decode().lower())
last = lambda s: norm(str(s).split()[-1]) if str(s).split() else ''
same = lambda x, y: bool(last(x)) and bool(last(y)) and (last(x) in norm(y) or last(y) in norm(x))   # 'Duclos' vs 'Letho-Duclos'
pair = lambda f, names: len(names) == 2 and ((same(f['a'], names[0]) and same(f['b'], names[1])) or (same(f['a'], names[1]) and same(f['b'], names[0])))
def get(url):
    for i in range(4):
        try:
            req = urllib.request.Request(url, headers={'User-Agent': 'Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124 Safari/537.36'})
            with urllib.request.urlopen(req, timeout=30) as r: t = r.read().decode('utf-8', 'replace')
            if 'b-fight-details' in t or 'b-statistics' in t: return t
            print('unexpected page (bot check?)', url, t[:200].replace('\n', ' '), flush=True)
        except Exception as e: print('fetch failed', url, e, flush=True)
        time.sleep(5 * (i + 1))
    return None
def card():
    s = open(os.path.join(ROOT, 'ufc-edge.html'), encoding='utf-8').read()
    return json.loads(re.search(r'window\.LIVECARD\s*=\s*(\{.*?\});\s*</script>', s, re.S).group(1))
cells = lambda row: [[html.unescape(re.sub(r'<[^>]+>', '', p)).strip() for p in re.findall(r'<p class="b-fight-details__table-text">(.*?)</p>', td, re.S)]
                     for td in re.findall(r'<td[^>]*>(.*?)</td>', row, re.S)]
of = lambda s: [float(x) for x in re.findall(r'\d+', s)[:2]] if 'of' in s else [0.0, 0.0]
num = lambda s: float(s) if re.fullmatch(r'\d+(\.\d+)?', s or '') else 0.0
mins = lambda s: (lambda m: int(m[0]) + int(m[1]) / 60)(s.split(':')) if re.fullmatch(r'\d+:\d\d', s or '') else 0.0
def per_round(page):
    """[{round: [stats for fighter 0, fighter 1]}, names] from the two 'per round' tables (totals, then significant strikes)."""
    tabs = re.findall(r'<table class="b-fight-details__table js-fight-table"[^>]*>(.*?)</table>', page, re.S)
    if len(tabs) < 2: return None, None
    def rounds(t):
        out, n = {}, None
        for m in re.finditer(r'Round (\d+)</th>|<tr class="b-fight-details__table-row">(.*?)</tr>', t, re.S):
            if m.group(1): n = int(m.group(1))
            elif n: out[n] = cells(m.group(2))
        return out
    tot, sig = rounds(tabs[0]), rounds(tabs[1])
    names = None; res = {}
    for n, c in tot.items():
        names = c[0]; s = sig.get(n)
        if not s or len(c) < 10 or len(s) < 4: continue
        res[n] = [dict(kd=num(c[1][i]), sig=of(c[2][i])[0], sigatt=of(c[2][i])[1], tot=of(c[4][i])[0], td=of(c[5][i])[0], tdatt=of(c[5][i])[1],
                       sub=num(c[7][i]), ctrl=round(mins(c[9][i]), 2), head=of(s[3][i])[0]) for i in (0, 1)]
    return res, names
def push(msg):
    run = lambda c: subprocess.run(c, shell=True, cwd=ROOT, capture_output=True, text=True)
    mine = json.load(open(OUT, encoding='utf-8'))
    for i in range(4):
        r = run('git fetch -q origin main && git reset -q --hard origin/main')
        if r.returncode: time.sleep(4); continue
        D = json.load(open(OUT, encoding='utf-8')) if os.path.exists(OUT) else {}
        if str(D.get('date')) == str(mine['date']):   # merge onto main: our official bouts win, everything else on main stays
            for k in mine.get('official', []): D.setdefault('fights', {})[k] = mine['fights'][k]
            D['official'] = sorted(set(D.get('official') or []) | set(mine.get('official') or []))
            for k in ('source', 'updated', 'event'): D[k] = mine.get(k, D.get(k))
        else: D = mine
        json.dump(D, open(OUT, 'w', encoding='utf-8'), indent=1, ensure_ascii=False); open(OUT, 'a').write('\n')
        if run('git diff --quiet -- ufc-rounds.json').returncode == 0: print('nothing new to push'); return
        r = run(f'git add ufc-rounds.json && git -c user.name="ufc-official-rounds" -c user.email="actions@users.noreply.github.com" commit -qm "{msg}" && git push -q origin HEAD:main')
        if r.returncode == 0: print('pushed:', msg, flush=True); return
        print('push failed, retrying:', (r.stderr or r.stdout).strip()[:300], flush=True); time.sleep(5)
    sys.exit('push failed')
def main(dry, src=None):
    L = card(); dt = datetime.strptime(str(L['date']), '%Y%m%d').strftime('%B %d, %Y')
    if src:   # stats pulled in a real browser by tools/ufc_official_rounds.js (UFCStats shows scripts a bot check)
        J = json.load(open(src, encoding='utf-8'))
        if J.get('error'): print(J['error']); return
        if J.get('date') != dt: sys.exit(f"stats file is for {J.get('date')}, the Edge Sheet card is {dt}")
        evname = J.get('event', ''); bouts = [(None, b['names'], {int(n): r for n, r in b['rounds'].items()}) for b in J['bouts']]
    else:
        lst = get(BASE + '/statistics/events/completed')
        if not lst: sys.exit('could not load the UFCStats events list (it blocks scripts: run tools/ufc_official_rounds.js in a browser and pass --json)')
        ev = next((m for m in re.finditer(r'href="([^"]*event-details/[0-9a-f]+)"[^>]*>\s*(.*?)\s*</a>\s*<span class="b-statistics__date">\s*(.*?)\s*</span>', lst, re.S)
                   if m.group(3).strip() == dt), None)
        if not ev: print('UFCStats has not posted the', dt, 'card yet'); return
        url = ev.group(1) if ev.group(1).startswith('http') else BASE + ev.group(1)
        page = get(url)
        if not page: sys.exit('could not load ' + url)
        evname = re.sub(r'\s+', ' ', ev.group(2)).strip(); bouts = []
        for row in re.findall(r'<tr class="b-fight-details__table-row[^"]*"[^>]*data-(?:href|link)="([^"]+)"(.*?)</tr>', page, re.S):
            names = [html.unescape(n).strip() for n in re.findall(r'fighter-details/[0-9a-f]+"[^>]*>\s*(.*?)\s*</a>', row[1], re.S)][:2]
            bouts.append((row[0] if row[0].startswith('http') else BASE + row[0], names, None))
    D = json.load(open(OUT, encoding='utf-8')) if os.path.exists(OUT) else {}
    if str(D.get('date')) != str(L['date']): D = {'date': str(L['date']), 'source': '', 'updated': '', 'fights': {}, 'snaps': {}}
    off = set(D.get('official') or []); added = []
    for f in L['fights']:
        if f['a'] in off: continue
        b = next((b for b in bouts if pair(f, b[1])), None)
        if not b: print('not on UFCStats yet:', f['a'], 'vs', f['b']); continue
        if b[2] is not None: res, names = b[2], b[1]
        else:
            fp = get(b[0].replace('http://', 'https://'))
            res, names = per_round(fp) if fp else (None, None)
        if not res: print('no per-round stats yet:', f['a']); continue
        ia = 0 if same(names[0], f['a']) else 1
        D.setdefault('fights', {})[f['a']] = {str(n): {'a': r[ia], 'b': r[1 - ia]} for n, r in sorted(res.items())}
        off.add(f['a']); added.append(f"{f['a']} ({len(res)} rd)")
    D['official'] = sorted(off); D['event'] = evname
    happened = {f['a'] for f in L['fights'] if any(pair(f, b[1]) for b in bouts)}
    if happened and happened <= off: D['source'] = 'UFCStats official per-round stats (tools/ufc_official_rounds.py)'
    print('added:', ', '.join(added) or 'none', '| official', len(off), 'of', len(happened), 'bouts on UFCStats')
    if not added and not dry: return
    D['updated'] = datetime.now(ZoneInfo('America/New_York')).strftime('%b %d %I:%M:%S %p ET')
    json.dump(D, open(OUT, 'w', encoding='utf-8'), indent=1, ensure_ascii=False); open(OUT, 'a').write('\n')
    if not dry: push('UFC rounds: official UFCStats per-round stats for ' + ', '.join(a.split(' (')[0] for a in added))
if __name__ == '__main__':
    a = sys.argv[1:]
    main('--dry-run' in a, a[a.index('--json') + 1] if '--json' in a else None)
