"""Kalshi NFL Draft prices (Dec 18 2026, Aidan: wants sportsbook odds for past years, and odds saved going forward).

Each run (daily, .github/workflows/draft-kalshi.yml):
  1. Finds every Kalshi series whose ticker has NFLDRAFT in it (No. 1 pick, exact picks, top 5/10, team picks...).
  2. Appends today's price for every open market to draft-data/kalshi_log.csv (one row per market per day).
  3. Backfill, once per past event: for settled draft events (2025 and 2026 drafts), saves each market's daily
     closing price over its whole life to draft-data/kalshi_history.csv, with how it settled. Events already in
     that file are skipped, so after the first run this step costs only a few calls.
Read-only public market data; no account, no orders. Prices are dollars per $1 contract (0.52 = 52%)."""
import csv, json, os, sys, time, urllib.request, urllib.parse
from datetime import datetime, timezone

BASE = 'https://external-api.kalshi.com/trade-api/v2'
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
D = os.path.join(ROOT, 'draft-data')
LOG = os.path.join(D, 'kalshi_log.csv')
HIST = os.path.join(D, 'kalshi_history.csv')
LOG_COLS = ['date', 'series', 'event', 'event_title', 'ticker', 'player', 'yes_bid', 'yes_ask', 'last', 'volume']
HIST_COLS = ['event', 'event_title', 'ticker', 'player', 'result', 'date', 'close']
MAX_CANDLE_CALLS = 2500


def get(path, params=None, tries=3):
    url = BASE + path + ('?' + urllib.parse.urlencode(params) if params else '')
    for i in range(tries):
        try:
            req = urllib.request.Request(url, headers={'Accept': 'application/json', 'User-Agent': 'aatrain-draft/1.0'})
            with urllib.request.urlopen(req, timeout=30) as r:
                return json.load(r)
        except Exception as e:  # 429s and blips: back off and retry
            if i == tries - 1:
                print('GET failed', url, e, file=sys.stderr)
                return {}
            time.sleep(2 * (i + 1))


def paged(path, key, params):
    out, cursor = [], ''
    for _ in range(50):
        p = dict(params, limit=200)
        if cursor:
            p['cursor'] = cursor
        d = get(path, p)
        out += d.get(key, []) or []
        cursor = d.get('cursor') or ''
        if not cursor:
            break
        time.sleep(0.15)
    return out


def num(m, *keys):
    for k in keys:
        v = m.get(k)
        if v not in (None, ''):
            try:
                return float(v)
            except (TypeError, ValueError):
                pass
    return ''


def draft_series():
    d = get('/series', {'category': 'Sports'})
    s = [x.get('ticker', '') for x in d.get('series', []) or []]
    s = sorted({t for t in s if 'NFLDRAFT' in t.upper()} | {'KXNFLDRAFTPICK', 'KXNFLDRAFT1'})
    return s


def ts(s):
    return int(datetime.fromisoformat(s.replace('Z', '+00:00')).timestamp())


def main():
    os.makedirs(D, exist_ok=True)
    today = datetime.now(timezone.utc).strftime('%Y-%m-%d')
    series = draft_series()
    print('draft series:', ', '.join(series))

    # 1-2. today's snapshot of open markets
    done_today = set()
    if os.path.exists(LOG):
        done_today = {(r['date'], r['ticker']) for r in csv.DictReader(open(LOG))}
    new_log = []
    past_events = []
    for s in series:
        events = paged('/events', 'events', {'series_ticker': s})
        time.sleep(0.15)
        for e in events:
            et, title = e.get('event_ticker', ''), e.get('title', '') + (' ' + e.get('sub_title', '') if e.get('sub_title') else '')
            markets = paged('/markets', 'markets', {'event_ticker': et})
            open_m = [m for m in markets if m.get('status') in ('active', 'open', 'initialized')]
            for m in open_m:
                if (today, m.get('ticker')) in done_today:
                    continue
                new_log.append({'date': today, 'series': s, 'event': et, 'event_title': title.strip(), 'ticker': m.get('ticker', ''),
                                'player': m.get('yes_sub_title', ''), 'yes_bid': num(m, 'yes_bid_dollars', 'yes_bid'),
                                'yes_ask': num(m, 'yes_ask_dollars', 'yes_ask'), 'last': num(m, 'last_price_dollars', 'last_price'),
                                'volume': num(m, 'volume_fp', 'volume')})
            if not open_m:
                past_events.append((et, title.strip()))
            time.sleep(0.15)
    if new_log:
        write_header = not os.path.exists(LOG)
        with open(LOG, 'a', newline='') as f:
            w = csv.DictWriter(f, fieldnames=LOG_COLS)
            if write_header:
                w.writeheader()
            w.writerows(new_log)
    print('logged %d open markets' % len(new_log))

    # 3. backfill settled events once
    have = set()
    if os.path.exists(HIST):
        have = {r['event'] for r in csv.DictReader(open(HIST))}
    calls, rows = 0, []
    for et, title in past_events:
        if et in have:
            continue
        markets = paged('/historical/markets', 'markets', {'event_ticker': et}) or paged('/markets', 'markets', {'event_ticker': et})
        for m in markets:
            if calls >= MAX_CANDLE_CALLS:
                break
            try:
                start, end = ts(m['open_time']), ts(m.get('close_time') or m.get('latest_expiration_time'))
            except Exception:
                continue
            c = get('/historical/markets/%s/candlesticks' % m['ticker'], {'start_ts': start, 'end_ts': end, 'period_interval': 1440})
            calls += 1
            time.sleep(0.12)
            for k in c.get('candlesticks', []) or []:
                pr = k.get('price') or {}
                close = num(pr, 'close_dollars', 'close')
                if close == '':
                    continue
                rows.append({'event': et, 'event_title': title, 'ticker': m['ticker'], 'player': m.get('yes_sub_title', ''),
                             'result': m.get('result', ''), 'close': close,
                             'date': datetime.fromtimestamp(int(k['end_period_ts']), timezone.utc).strftime('%Y-%m-%d')})
    if rows:
        write_header = not os.path.exists(HIST)
        with open(HIST, 'a', newline='') as f:
            w = csv.DictWriter(f, fieldnames=HIST_COLS)
            if write_header:
                w.writeheader()
            w.writerows(rows)
    print('history: %d candle calls, %d rows added' % (calls, len(rows)))


if __name__ == '__main__':
    main()
