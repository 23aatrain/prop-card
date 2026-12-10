"""Copy AAtrain's published bet-card sheets into plain CSV files.

Dec 10 2026 (Aidan): the blog's Claude runs can't reach docs.google.com, so the bet-feeds workflow saves these
CSVs to the bet-feeds-data branch, where the runs read them from raw.githubusercontent.com.
Dollar columns are never copied: NFL "stake" becomes "units" (1 unit = $100); the CBB card's "unit" setting is dropped.
Usage: python3 tools/mirror_bet_feeds.py OUT_DIR   (exit 1 if any feed failed; a failed feed keeps its last good file)
"""
import csv, io, json, os, sys, time, urllib.request

FEEDS = {
    'cfb.csv': 'https://docs.google.com/spreadsheets/d/e/2PACX-1vTHqNMre3mm5QcYdwBR4BrFavVzSPaDZUKKXdq4L_pLrgsXylKwTUm3dRDG7Iehzl7Moy2V6QTfaxIq/pub?output=csv',
    'cbb.csv': 'https://docs.google.com/spreadsheets/d/e/2PACX-1vSXQQk4TmSsldUFqSnaoP-WppcKUHqd9AJiQ1DCLYUNVw2NBR4HBTYd1rXyYvJIfcDmagjsgQKlfhMN/pub?gid=0&single=true&output=csv',
    'nfl.csv': 'https://docs.google.com/spreadsheets/d/e/2PACX-1vRFDjXnJ_DHrTGWyx9-s4oyjqhQHyQ2ZCoBw_Iwkm2ZP2RylC5r2nt_t9eIWGHy7rTfx0FFplBZOcb2/pub?gid=0&single=true&output=csv',
    'nfl-history.csv': 'https://docs.google.com/spreadsheets/d/e/2PACX-1vRFDjXnJ_DHrTGWyx9-s4oyjqhQHyQ2ZCoBw_Iwkm2ZP2RylC5r2nt_t9eIWGHy7rTfx0FFplBZOcb2/pub?gid=1001&single=true&output=csv',
    'ufc.csv': 'https://docs.google.com/spreadsheets/d/e/2PACX-1vRh_THlcmqAy7wyBjr-m4bEveLMNB-vbmKJfgzxejyBgaFZz-w15E8mFYWXNQ3pNZ7bBf0AGYq1ny_l/pub?output=csv',
    'ufc-history.csv': 'https://docs.google.com/spreadsheets/d/e/2PACX-1vRh_THlcmqAy7wyBjr-m4bEveLMNB-vbmKJfgzxejyBgaFZz-w15E8mFYWXNQ3pNZ7bBf0AGYq1ny_l/pub?gid=1002&single=true&output=csv',
}
DOLLAR_COLS = {'stake'}  # dollar amounts; converted to units, never copied
DROP_COLS = {'unit'}  # CBB card's dollars-per-unit setting; never copied


def fetch(url):
    for i in range(3):
        try:
            req = urllib.request.Request(url + '&t=' + str(int(time.time())) if '?' in url else url,
                                         headers={'User-Agent': 'Mozilla/5.0 (bet-feeds-mirror)'})
            with urllib.request.urlopen(req, timeout=40) as r:
                return r.read().decode('utf-8')
        except Exception as e:
            if i == 2: raise
            time.sleep(3)


def strip_dollars(text):
    rows = list(csv.reader(io.StringIO(text)))
    if not rows: return text
    head = [h.strip().lower() for h in rows[0]]
    gone = [i for i, h in enumerate(head) if h in DROP_COLS]
    drop = [i for i, h in enumerate(head) if h in DOLLAR_COLS]
    if not drop and not gone: return text
    out = io.StringIO(); w = csv.writer(out, lineterminator='\n')
    for n, r in enumerate(rows):
        keep = [v for i, v in enumerate(r) if i not in drop and i not in gone]
        if not drop: pass
        elif n == 0:
            keep.append('units')
        else:
            try: u = f'{float(r[drop[0]]) / 100:.2f}' if drop[0] < len(r) and r[drop[0]].strip() else ''
            except ValueError: u = ''
            keep.append(u)
        w.writerow(keep)
    return out.getvalue()


def main():
    out = sys.argv[1]; os.makedirs(out, exist_ok=True)
    sp = os.path.join(out, 'status.json')
    try: old = json.load(open(sp)).get('feeds', {})
    except Exception: old = {}
    now = time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())
    status, bad = {}, 0
    for name, url in FEEDS.items():
        try:
            txt = fetch(url)
            if txt.lstrip().lower().startswith('<!doctype') or txt.lstrip().startswith('<'):
                raise ValueError('got an HTML page, not CSV')
            txt = strip_dollars(txt)
            with open(os.path.join(out, name), 'w') as f: f.write(txt)
            status[name] = {'ok': True, 'last_good': now}
        except Exception as e:
            status[name] = {'ok': False, 'error': str(e)[:200], 'last_good': (old.get(name) or {}).get('last_good')}; bad += 1
            print(name, 'failed:', e)
    with open(sp, 'w') as f:
        json.dump({'checked': now, 'feeds': status}, f, indent=1)
    sys.exit(1 if bad else 0)


if __name__ == '__main__':
    main()
