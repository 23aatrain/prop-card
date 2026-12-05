// Run in a normal browser tab on https://www.ufcstats.com (UFCStats only serves pages to real browsers; scripts get a bot check).
// Set DATE first, e.g. const DATE = 'December 05, 2026'; the last expression returns JSON to save and pass to
// `python3 tools/ufc_official_rounds.py --json FILE`. Same fields as tools/ufc_live_rounds.py: sig, sigatt, tot, head, kd, td, tdatt, sub, ctrl (min).
(async () => {
  const dp = h => new DOMParser().parseFromString(h, 'text/html');
  const get = async u => dp(await (await fetch(u)).text());
  const list = await get('/statistics/events/completed');
  const a = [...list.querySelectorAll('a[href*="event-details"]')].find(x => (x.parentElement.querySelector('.b-statistics__date') || {}).textContent?.trim() === DATE);
  if (!a) return JSON.stringify({ error: 'UFCStats has not posted the ' + DATE + ' card yet' });
  const ev = await get(a.getAttribute('href'));
  const rows = [...ev.querySelectorAll('tr[data-href], tr[data-link]')];
  const of = s => (s.match(/\d+/g) || [0, 0]).slice(0, 2).map(Number);
  const mins = s => /^\d+:\d\d$/.test(s) ? +s.split(':')[0] + s.split(':')[1] / 60 : 0;
  const bouts = [];
  for (const r of rows) {
    const href = r.getAttribute('data-href') || r.getAttribute('data-link');
    const fp = await get(href);
    const tabs = [...fp.querySelectorAll('table.js-fight-table')];
    if (tabs.length < 2) { bouts.push({ names: [...r.querySelectorAll('a[href*="fighter-details"]')].map(x => x.textContent.trim()), rounds: {} }); continue; }
    const per = t => { const o = {}; let n = null;
      t.querySelectorAll('th[colspan], tr.b-fight-details__table-row').forEach(x => {
        const m = x.matches('th') && x.textContent.match(/Round (\d+)/); if (m) { n = m[1]; return; }
        if (n && x.querySelector('td')) o[n] = [...x.querySelectorAll('td')].map(td => [...td.querySelectorAll('p')].map(p => p.textContent.trim())); });
      return o; };
    const T = per(tabs[0]), S = per(tabs[1]), rounds = {};
    let names = null;
    for (const n in T) { const c = T[n], s = S[n]; if (!s) continue; names = c[0];
      rounds[n] = [0, 1].map(i => ({ kd: +c[1][i] || 0, sig: of(c[2][i])[0], sigatt: of(c[2][i])[1], tot: of(c[4][i])[0], td: of(c[5][i])[0], tdatt: of(c[5][i])[1],
        sub: +c[7][i] || 0, ctrl: Math.round(mins(c[9][i]) * 100) / 100, head: of(s[3][i])[0] })); }
    bouts.push({ names: names || [...r.querySelectorAll('a[href*="fighter-details"]')].map(x => x.textContent.trim()), rounds });
  }
  return JSON.stringify({ event: a.textContent.trim(), date: DATE, bouts });
})();
