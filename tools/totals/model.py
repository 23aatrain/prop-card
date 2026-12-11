"""CBB totals model: walk-forward tempo x efficiency ratings from box scores, then features for betting tests.
usage: python3 model.py <data dir> <out games.json>"""
import json, gzip, sys, math, re, unicodedata, os
from collections import defaultdict
import numpy as np

D = sys.argv[1]
def load(n): return json.load(gzip.open(f'{D}/{n}.json.gz', 'rt'))
def num(x):
    try: return float(x)
    except Exception: return None

# ---------- ESPN games ----------
E = []
for g in load('espn_games'):
    ok = True; rec = {'id': g['id'], 'season': g['season'], 'day': g['day'], 'neutral': g['neutral'], 'confgame': g['conf'], 'ot': max(0, (g.get('periods') or 2) - 2)}
    for s in ('home', 'away'):
        t = g[s]; x = t.get('x') or {}
        v = {k: num(t.get(k)) for k in ('pts', 'fga', 'fgm', 'fta', 'ftm', 'tpa', 'tpm')}
        v['orb'] = num(x.get('offensiveRebounds')); v['to'] = num(x.get('totalTurnovers', x.get('turnovers')))
        if v['fga'] is None: v['fga'] = num(x.get('fieldGoalsAttempted'))
        if v['fta'] is None: v['fta'] = num(x.get('freeThrowsAttempted'))
        v['id'] = t['id']; v['name'] = t.get('name'); v['conf'] = t.get('conf')
        if v['pts'] is None: ok = False
        rec[s] = v
    if not ok or rec['home']['pts'] + rec['away']['pts'] < 60: continue
    full = all(rec[s][k] is not None for s in ('home', 'away') for k in ('fga', 'fta', 'orb', 'to'))
    if full:
        p = [rec[s]['fga'] - rec[s]['orb'] + rec[s]['to'] + 0.475 * rec[s]['fta'] for s in ('home', 'away')]
        rec['poss'] = (p[0] + p[1]) / 2
        if not (45 <= rec['poss'] / (1 + 0.125 * rec['ot']) <= 100): full = False
    rec['full'] = full
    od = [o.get('ou') for o in (g.get('odds') or []) if o.get('ou')]
    rec['espn_close'] = float(np.median(od)) if od else None
    E.append(rec)
E.sort(key=lambda r: (r['day'], r['id']))
print('espn games', len(E), 'with box', sum(r['full'] for r in E), file=sys.stderr)

# ---------- Action Network lines, matched on day + score ----------
A = load('an_games')
idx = defaultdict(list)
for r in E: idx[(r['day'], int(r['home']['pts']), int(r['away']['pts']))].append(r)
from datetime import date, timedelta
def shift(d, k): return (date.fromisoformat(d) + timedelta(days=k)).isoformat()
def nm(s):
    s = unicodedata.normalize('NFKD', str(s or '').lower()); s = ''.join(c for c in s if not unicodedata.combining(c))
    return re.sub(r'[^a-z]', '', s.replace('state', 'st').replace('saint', 'st'))
matched = 0; an2e = {}
for a in A:
    if a.get('hp') is None or a.get('ap') is None or a.get('status') != 'complete': continue
    cand = []
    for k in (0, -1, 1):
        cand += idx.get((shift(a['day'], k), int(a['hp']), int(a['ap'])), [])
    if len(cand) > 1:
        c2 = [c for c in cand if nm(c['home']['name'])[:5] == nm(a['home'])[:5] or nm(c['away']['name'])[:5] == nm(a['away'])[:5]]
        cand = c2 or cand
    if len(cand) != 1: continue
    r = cand[0]; matched += 1; an2e[a['id']] = r['id']
    cl = a.get('close') or {}; op = a.get('open') or {}
    if cl.get('over'): r['close'] = cl['over'][0]; r['close_odds'] = (cl['over'][1], (cl.get('under') or [None, None])[1])
    elif a.get('latest') and a['latest'][0]: r['close'] = a['latest'][0]
    if op.get('over'): r['open'] = op['over'][0]
    r['an'] = a['id']; r['sp_close'] = a.get('sp_close') if a.get('sp_close') is not None else (a.get('latest') or [None] * 4)[3]
for r in E:
    if r.get('close') is None and r.get('espn_close'): r['close'] = r['espn_close']
print('AN matched', matched, 'of', sum(1 for a in A if a.get('status') == 'complete'), file=sys.stderr)
for s in sorted({r['season'] for r in E}):
    G = [r for r in E if r['season'] == s]
    print(s, 'games', len(G), 'close', sum(r.get('close') is not None for r in G), 'open', sum(r.get('open') is not None for r in G), file=sys.stderr)

# ---------- walk-forward ratings ----------
LAM_E, LAM_T, CARRY, HALF = float(sys.argv[3]) if len(sys.argv) > 3 else 6.0, 4.0, 0.55, 60.0
prev = {}   # team -> (o, d, t) from last season's final fit
prev_all = {}
out = []
for season in sorted({r['season'] for r in E}):
    G = [r for r in E if r['season'] == season]
    cnt = defaultdict(int)
    for r in G:
        for s in ('home', 'away'): cnt[r[s]['id']] += 1
    # D1 = rated last season, or 12+ games this season (so a season in progress still knows its D1 teams)
    def tid(r, s): return r[s]['id'] if (cnt[r[s]['id']] >= 12 or r[s]['id'] in prev_all) else 'nonD1'
    teams = sorted({tid(r, s) for r in G for s in ('home', 'away')}); ix = {t: i for i, t in enumerate(teams)}; n = len(teams)
    o0 = np.array([CARRY * prev.get(t, (0, 0, 0))[0] for t in teams]); d0 = np.array([CARRY * prev.get(t, (0, 0, 0))[1] for t in teams]); t0 = np.array([0.7 * prev.get(t, (0, 0, 0))[2] for t in teams])
    if 'nonD1' in ix: o0[ix['nonD1']] = -0.12; d0[ix['nonD1']] = 0.12
    days = sorted({r['day'] for r in G}); byday = defaultdict(list)
    for r in G: byday[r['day']].append(r)
    hist = []          # rows for fitted games
    mu_e, mu_t, hfa = 1.03, 68.0, 0.028
    o, d, t = o0.copy(), d0.copy(), t0.copy()
    team_log = defaultdict(list)   # per team per game stats for situational features
    first_day = date.fromisoformat(days[0])
    for day in days:
        dn = (date.fromisoformat(day) - first_day).days
        # predict
        for r in byday[day]:
            h, a = ix[tid(r, 'home')], ix[tid(r, 'away')]
            hf = 0 if r['neutral'] else hfa
            ph = mu_t + t[h] + t[a]
            eh = mu_e + o[h] + d[a] + hf / 2; ea = mu_e + o[a] + d[h] - hf / 2
            f = {'id': r['id'], 'season': season, 'day': day, 'dn': dn, 'home': r['home']['name'], 'away': r['away']['name'], 'neutral': r['neutral'], 'confgame': r['confgame'], 'nonD1': tid(r, 'home') == 'nonD1' or tid(r, 'away') == 'nonD1',
                 'actual': r['home']['pts'] + r['away']['pts'], 'ot': r['ot'], 'close': r.get('close'), 'open': r.get('open'), 'close_odds': r.get('close_odds'), 'an': r.get('an'), 'sp_close': r.get('sp_close'),
                 'p_poss': ph, 'p_tot': ph * (eh + ea), 'p_margin': ph * (eh - ea), 'gp_h': len(team_log[r['home']['id']]), 'gp_a': len(team_log[r['away']['id']])}
            # situational features from each team's own log (all pre-game)
            for s in ('home', 'away'):
                L = team_log[r[s]['id']]; k = s[0]
                if L:
                    last3 = L[-3:]; f['res3_' + k] = float(np.mean([x['res'] for x in last3 if x['res'] is not None])) if any(x['res'] is not None for x in last3) else None
                    last5 = L[-5:]; f['res5_' + k] = float(np.mean([x['res'] for x in last5 if x['res'] is not None])) if any(x['res'] is not None for x in last5) else None
                    tpa = sum(x['tpa'] for x in L); tpm = sum(x['tpm'] for x in L); otpa = sum(x['otpa'] for x in L); otpm = sum(x['otpm'] for x in L)
                    f['tp_' + k] = tpm / tpa if tpa else None; f['otp_' + k] = otpm / otpa if otpa else None; f['tpa_' + k] = tpa / len(L); f['otpa_' + k] = otpa / len(L)
                    r3a = sum(x['tpa'] for x in last3); f['tp3_' + k] = sum(x['tpm'] for x in last3) / r3a if r3a else None
                    f['ftr_' + k] = sum(x['fta'] for x in L) / max(1, sum(x['fga'] for x in L)); f['tpr_' + k] = tpa / max(1, sum(x['fga'] for x in L))
                    f['pace_s_' + k] = float(np.mean([x['poss'] for x in L if x['poss']])) if any(x['poss'] for x in L) else None
                    f['rest_' + k] = (date.fromisoformat(day) - date.fromisoformat(L[-1]['day'])).days
                f['prev_t_' + k] = prev.get(r[s]['id'], (None, None, None))[2]
                f['cur_t_' + k] = float(t[ix[tid(r, s)]])
            out.append(f)
        # log + refit including today's games
        for r in byday[day]:
            if r['full']:
                reg = 1 + 0.125 * r['ot']
                hist.append((ix[tid(r, 'home')], ix[tid(r, 'away')], r['home']['pts'] / r['poss'], r['away']['pts'] / r['poss'], r['poss'] / reg, 0 if r['neutral'] else 1, dn))
            res = (r['home']['pts'] + r['away']['pts'] - r['close']) if r.get('close') is not None and r['ot'] == 0 else None
            for s, os_ in (('home', 'away'), ('away', 'home')):
                v, w = r[s], r[os_]
                if v['tpa'] is None or w['tpa'] is None: continue
                team_log[v['id']].append({'day': day, 'res': res, 'tpa': v['tpa'], 'tpm': v['tpm'] or 0, 'otpa': w['tpa'], 'otpm': w['tpm'] or 0, 'fta': v['fta'] or 0, 'fga': v['fga'] or 0, 'poss': r.get('poss') if r['full'] else None})
        if len(hist) < 30: continue
        H = np.array(hist); hi, ai = H[:, 0].astype(int), H[:, 1].astype(int); m = len(H)
        w = 0.5 ** ((dn - H[:, 6]) / HALF)
        mu_e = float(np.average(np.r_[H[:, 2], H[:, 3]], weights=np.r_[w, w])); mu_t = float(np.average(H[:, 4], weights=w))
        hfa = float(np.average((H[:, 2] - H[:, 3])[H[:, 5] == 1], weights=w[H[:, 5] == 1])) if (H[:, 5] == 1).sum() > 50 else 0.028
        hfa = max(0.0, min(0.06, hfa))
        # efficiency: y = mu + o_off + d_def (+-hfa/2), ridge toward prior
        X = np.zeros((2 * m, 2 * n)); y = np.empty(2 * m); ww = np.r_[w, w]
        X[np.arange(m), hi] = 1; X[np.arange(m), n + ai] = 1; y[:m] = H[:, 2] - mu_e - H[:, 5] * hfa / 2
        X[m + np.arange(m), ai] = 1; X[m + np.arange(m), n + hi] = 1; y[m:] = H[:, 3] - mu_e + H[:, 5] * hfa / 2
        b0 = np.r_[o0, d0]; XtW = X.T * ww
        lam = LAM_E * 1.0
        b = np.linalg.solve(XtW @ X + lam * np.eye(2 * n), XtW @ y + lam * b0)
        o, d = b[:n], b[n:]
        Xt = np.zeros((m, n)); Xt[np.arange(m), hi] = 1; Xt[np.arange(m), ai] += 1
        XtW = Xt.T * w
        t = np.linalg.solve(XtW @ Xt + LAM_T * np.eye(n), XtW @ (H[:, 4] - mu_t) + LAM_T * t0)
    last = dict(ix=ix, tid=tid, o=o.copy(), d=d.copy(), t=t.copy(), mu_e=mu_e, mu_t=mu_t, hfa=hfa, log=team_log, first=first_day, season=season)
    prev = {tm: (float(o[i] - o.mean()), float(d[i] - d.mean()), float(t[i])) for tm, i in ix.items() if tm != 'nonD1'}
    prev_all = prev
    S = [f for f in out if f['season'] == season and f['close'] is not None and not f['nonD1']]
    if S:
        e1 = np.mean([abs(f['p_tot'] - f['actual']) for f in S]); e2 = np.mean([abs(f['close'] - f['actual']) for f in S]); bias = np.mean([f['p_tot'] - f['actual'] for f in S])
        print(f'{season}: lined {len(S)}  model MAE {e1:.2f}  close MAE {e2:.2f}  model bias {bias:+.2f}  corr(model-close, actual-close) {np.corrcoef([f["p_tot"] - f["close"] for f in S], [f["actual"] - f["close"] for f in S])[0, 1]:+.3f}', file=sys.stderr)
json.dump({'games': out, 'an2e': an2e}, open(sys.argv[2], 'w'))

# ---------- upcoming games (daily run): model totals for the alert job ----------
up_path = os.path.join(D, 'upcoming.json.gz')
if os.environ.get('TOTALS_OUT') and os.path.exists(up_path):
    from datetime import datetime, timezone
    L = last; lined = [f for f in out if f['close'] is not None and not f['nonD1'] and not f['day'].startswith('2022-02')]
    lined.sort(key=lambda f: (f['day'], f['id']))
    bias = float(np.mean([f['actual'] - f['p_tot'] for f in lined[-1500:]]))   # the raw model runs a little low (overtime, late fouls)
    rows = []
    for u in json.load(gzip.open(up_path, 'rt')):
        if u['season'] != L['season']: continue
        r = {'home': u['home'], 'away': u['away']}
        th, ta = L['tid'](r, 'home'), L['tid'](r, 'away')
        if th == 'nonD1' or ta == 'nonD1' or th not in L['ix'] or ta not in L['ix']: continue
        h, a = L['ix'][th], L['ix'][ta]; hf = 0 if u['neutral'] else L['hfa']
        ph = L['mu_t'] + L['t'][h] + L['t'][a]
        tot = ph * (2 * L['mu_e'] + L['o'][h] + L['d'][a] + L['o'][a] + L['d'][h]) + bias
        dn = (date.fromisoformat(u['day']) - L['first']).days
        gh, ga = len(L['log'][u['home']['id']]), len(L['log'][u['away']['id']])
        # v2 features (Dec 11 2026; tools/totals/v2_coef.json, used by tools/totals/paper.py with the opener): the same pre-game
        # numbers the walk-forward loop above records for each game
        v2 = {'p_poss': float(ph), 'raw_total': float(tot - bias), 'pace_gap': abs(float(L['t'][h] - L['t'][a])), 'dn': dn, 'neu': 1.0 if u['neutral'] else 0.0, 'gp_min': min(gh, ga)}
        fx = {}
        for s, k in (('home', 'h'), ('away', 'a')):
            T = L['log'][u[s]['id']]
            if not T: continue
            l3 = T[-3:]; l5 = T[-5:]
            fx['res3_' + k] = float(np.mean([x['res'] for x in l3 if x['res'] is not None])) if any(x['res'] is not None for x in l3) else 0.0
            fx['res5_' + k] = float(np.mean([x['res'] for x in l5 if x['res'] is not None])) if any(x['res'] is not None for x in l5) else 0.0
            tpa = sum(x['tpa'] for x in T); tpm = sum(x['tpm'] for x in T); otpa = sum(x['otpa'] for x in T); otpm = sum(x['otpm'] for x in T); fga = max(1, sum(x['fga'] for x in T))
            fx['tp_' + k] = tpm / tpa if tpa else None; fx['otp_' + k] = otpm / otpa if otpa else None
            r3a = sum(x['tpa'] for x in l3); fx['tp3_' + k] = sum(x['tpm'] for x in l3) / r3a if r3a else None
            fx['ftr_' + k] = sum(x['fta'] for x in T) / fga; fx['tpr_' + k] = tpa / fga
            fx['rest_' + k] = (date.fromisoformat(u['day']) - date.fromisoformat(T[-1]['day'])).days
        sm = lambda a, b: None if fx.get(a) is None or fx.get(b) is None else fx[a] + fx[b]
        v2.update(tp_sum=sm('tp_h', 'tp_a'), otp_sum=sm('otp_h', 'otp_a'), tpr_sum=sm('tpr_h', 'tpr_a'), ftr_sum=sm('ftr_h', 'ftr_a'),
                  luck3_h=None if fx.get('tp3_h') is None or fx.get('tp_h') is None else fx['tp3_h'] - fx['tp_h'],
                  luck3_a=None if fx.get('tp3_a') is None or fx.get('tp_a') is None else fx['tp3_a'] - fx['tp_a'],
                  res3=fx.get('res3_h', 0.0) + fx.get('res3_a', 0.0), res5=fx.get('res5_h', 0.0) + fx.get('res5_a', 0.0),
                  rest_min=None if fx.get('rest_h') is None or fx.get('rest_a') is None else max(0, min(10, min(fx['rest_h'], fx['rest_a']))))
        rows.append({'date': u['day'], 'start': u['utc'], 'home': u['home']['name'], 'away': u['away']['name'], 'neutral': u['neutral'], 'total': round(float(tot), 1), 'poss': round(float(ph), 1),
                     'gp_home': gh, 'gp_away': ga, 'season_day': dn, 'ok': bool(dn >= 30 and min(gh, ga) >= 8), 'v2': {k2: (None if v is None else round(float(v), 4)) for k2, v in v2.items()}})
    json.dump({'updated': datetime.now(timezone.utc).isoformat(), 'bias': round(bias, 2),
               'rule': 'Bet when the model total is 4+ points off the opening total, from December on (season day 30+), both teams 8+ games, and only within half a point of the opener. Backtest 2024-25 and 2025-26: 554-468 (54.2%) at the opener, 53.2% half a point worse, 52.1% a point worse.',
               'games': rows}, open(os.environ['TOTALS_OUT'], 'w'), indent=0)
    print('upcoming totals', len(rows), 'eligible', sum(x['ok'] for x in rows), 'bias', round(bias, 2), file=sys.stderr)
