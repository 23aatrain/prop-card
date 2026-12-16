"""Fighter photo library for the UFC Edge Sheet (ufc-edge.html), so a photo added once is reused on every later card.
ufc-fighters.json holds {"<YYYYMMDD card date>": {"<fighter>": "<path>"}, ..., "library": {"<fighter>": "<path>"}}.
"strikemap" {"<fighter>": "<full-body path>" or null} overrides the strike map only, for fighters whose card photo is waist-up.
The page reads only the current card's date key; this script keeps the two in sync:
  1. every photo listed under any card date is remembered in "library" (newest card wins);
  2. every fighter on the current card (window.LIVECARD in ufc-edge.html) who has a library photo gets it under that card's date.
Photos Aidan supplies (full-body cutouts, e.g. the "UFC-Requested-Fighters" zips) go in fighters/library/<first-last>.webp and are
listed by `python3 tools/ufc_photos.py add "<Fighter Name>" <file>`. Run by .github/workflows/ufc-photos.yml on every push that
touches ufc-edge.html, ufc-fighters.json or fighters/; safe to run any number of times.
Usage: python3 tools/ufc_photos.py [sync] | add "<Fighter Name>" <png/webp file>"""
import json, os, re, sys, unicodedata
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
JP = os.path.join(ROOT, 'ufc-fighters.json')
norm = lambda s: re.sub(r'[^a-z]', '', unicodedata.normalize('NFD', str(s)).encode('ascii', 'ignore').decode().lower())
slug = lambda s: re.sub(r'-+', '-', re.sub(r'[^a-z0-9]+', '-', unicodedata.normalize('NFD', s).encode('ascii', 'ignore').decode().lower())).strip('-')
def load(): return json.load(open(JP, encoding='utf-8')) if os.path.exists(JP) else {}
def save(j):
    s = json.dumps(j, indent=1, ensure_ascii=False) + '\n'
    if not os.path.exists(JP) or open(JP, encoding='utf-8').read() != s: open(JP, 'w', encoding='utf-8').write(s); return True
    return False
def sync():
    j = load(); lib = j.setdefault('library', {})
    for d in sorted(k for k in j if re.fullmatch(r'\d{8}', k)):          # oldest to newest, so the newest card's photo wins
        for n, p in j[d].items():
            if os.path.exists(os.path.join(ROOT, p)): lib[n] = p
    j['library'] = dict(sorted(lib.items()))
    added = []
    try:
        page = open(os.path.join(ROOT, 'ufc-edge.html'), encoding='utf-8').read()
        L = json.loads(re.search(r'window\.LIVECARD\s*=\s*(\{.*?\});\s*</script>', page, re.S).group(1))
    except Exception as e:
        L = None; print('no LIVECARD in ufc-edge.html:', e)
    if L and L.get('date'):
        card = j.setdefault(str(L['date']), {}); byn = {norm(k): k for k in lib}
        for f in L.get('fights', []):
            for n in (f.get('a'), f.get('b')):
                if not n or n in card: continue
                k = n if n in lib else byn.get(norm(n))
                if k: card[n] = lib[k]; added.append(n)
        missing = [n for f in L.get('fights', []) for n in (f.get('a'), f.get('b')) if n and n not in card]
        print('card', L['date'], '| added from library:', added or 'none', '| still no photo:', missing or 'none')
    print('library:', len(j['library']), 'fighters'); return save(j)
def add(name, src):
    from PIL import Image
    out = f'fighters/library/{slug(name)}.webp'; os.makedirs(os.path.join(ROOT, 'fighters/library'), exist_ok=True)
    Image.open(src).convert('RGBA').save(os.path.join(ROOT, out), 'WEBP', quality=85, method=6)
    j = load(); j.setdefault('library', {})[name] = out; save(j); print('added', name, '->', out)
if __name__ == '__main__':
    if len(sys.argv) > 1 and sys.argv[1] == 'add': add(sys.argv[2], sys.argv[3])
    else: print('changed' if sync() else 'no change')
