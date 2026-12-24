// Stats block for every paper tracker (Aidan, Dec 22 2026: "apply what we have for Tracked totals: model v2 over/unders regarding tracking and
// stats to each paper bet tracker"). Same tiles, running tally and results table as that section, worked out here from each tracker's own
// graded picks, so they update by themselves. Units only. Every paper bet is sized to WIN 1 unit (Aidan, Dec 22 2026).
//   paperStats(bets, opts) -> html
//   bet:  {t: start time, r: 'W'|'L'|'P'|'' , u: units, clv, beat (optional true/false when points don't tell the whole story),
//          alt: {key: {r, u}}, g: [group keys], live: true when it has started, game, pick, close, fin: html for the table}
//   opts: main (label), clv (label), unit (units label), alt: [[key, label, short column label]], groups: [[key, label]], tiles: [[value, label]],
//         cols: [[header, bet => html]] between Pick and Close, clvd: decimals, table: false to leave the results table out, cls: table class
(() => {
const css = document.createElement('style');
css.textContent = `.ps{margin:10px 0 14px}.ps .ps-tiles{display:grid;grid-template-columns:repeat(auto-fill,minmax(118px,1fr));gap:8px;max-width:900px;margin:0 0 12px}
.ps .ps-tiles>div{border:1px solid var(--line);border-radius:10px;padding:8px 10px;background:var(--card)}
.ps .ps-tiles b{display:block;font-family:"Bebas Neue","Barlow Condensed","Arial Narrow",Impact,sans-serif;font-size:22px;font-weight:400;letter-spacing:.02em;line-height:1.1}
.ps .ps-tiles span{display:block;font-size:13px;line-height:1.3;color:var(--mut)}
.ps .ps-h{margin:14px 0 4px;font-size:14px;font-weight:600;color:var(--mut)}
.ps .ps-w{overflow:auto;border:1px solid var(--line);border-radius:10px;background:var(--card);max-height:420px;max-width:100%}
.ps .ps-run{width:fit-content}
.ps table{border-collapse:collapse;width:100%;font-size:14px;background:none}.ps .ps-w th,.ps .ps-w td{padding:6px 10px;text-align:left;white-space:nowrap}
.ps .ps-w th{position:sticky;top:0;background:var(--card);cursor:default}.ps .ps-w .n{text-align:right}
.ps .ps-w tr:last-child td{border-bottom:0}.ps .ps-run tbody tr:first-child td{font-weight:600}
.ps .gd{color:var(--good)}.ps .bd{color:var(--bad)}.ps .mt{color:var(--mut)}
@media(max-width:600px){.ps .ps-run{width:100%}.ps .ps-run th,.ps .ps-run td{padding:6px 5px;font-size:13px}.ps .ps-run th{white-space:normal;vertical-align:bottom}}`;
document.head.appendChild(css);

const sg = (v, d) => { const s = Math.abs(v).toFixed(d); return (+s === 0 ? '' : v > 0 ? '+' : '\u2212') + s; };
const cl = v => v > 0.0001 ? 'gd' : v < -0.0001 ? 'bd' : '';
const day = t => new Date(t).toLocaleDateString('en-CA', { timeZone: 'America/New_York' });
const dd = d => new Date(d + 'T12:00:00').toLocaleDateString('en-US', { weekday: 'short', month: 'short', day: 'numeric' });
const tm = t => /T\d/.test(String(t)) ? new Date(t).toLocaleTimeString('en-US', { hour: 'numeric', minute: '2-digit', timeZone: 'America/New_York' }) + ' ET' : '';   // game time (Aidan, Dec 23 2026)
const nw = () => ({ w: 0, l: 0, p: 0, u: 0, n: 0, c: 0, b: 0 });
const add = (s, r, u) => { if (r === 'W') s.w++; else if (r === 'L') s.l++; else if (r === 'P') s.p++; else return s; s.u += u || 0; return s; };
const addB = (s, b) => { add(s, b.r, b.u); if (b.r && b.clv != null) { s.n++; s.c += b.clv; if (b.beat ?? b.clv > 0) s.b++; } return s; };
const sum = B => B.reduce(addB, nw());
const rec = s => `${s.w}-${s.l}${s.p ? '-' + s.p : ''}`;
const pct = s => s.w + s.l ? (100 * s.w / (s.w + s.l)).toFixed(1) + '%' : '\u2013';
const word = r => r ? `<b class="${r === 'W' ? 'gd' : r === 'L' ? 'bd' : ''}">${{ W: 'Win', L: 'Loss', P: 'Push' }[r]}</b>` : '<span class="mt">\u2013</span>';

window.paperStats = (bets, o = {}) => {
  const B = bets.slice().sort((a, b) => String(b.t).localeCompare(String(a.t))), G = B.filter(b => b.r), T = sum(G), D = o.clvd ?? 2, alt = o.alt || [];
  const tile = (v, l, c) => `<div><b class="${c || ''}">${v}</b><span>${l}</span></div>`;
  if (!B.length) return '<div class="ps"><p class="mut no-fold">No picks tracked yet. The stats start with the first one.</p></div>';
  let h = '<div class="ps"><div class="ps-tiles">' + tile(rec(T), o.main || 'Record') + tile(pct(T), 'Win rate') + tile(sg(T.u, 2) + 'u', o.unit || 'Units, each to win 1', cl(T.u));
  if (T.n) h += tile(sg(T.c / T.n, D), o.clv || 'Avg CLV, points', cl(T.c)) + tile(`${T.b}/${T.n}`, 'Beat the close');
  for (const [k, l] of alt) { const s = B.reduce((a, b) => b.alt?.[k] ? add(a, b.alt[k].r, b.alt[k].u) : a, nw()); if (s.w + s.l + s.p) h += tile(rec(s), `${l} (${sg(s.u, 2)}u)`); }
  for (const [k, l] of o.groups || []) { const s = sum(G.filter(b => (b.g || []).includes(k))); h += tile(rec(s), `${l} (${sg(s.u, 2)}u)`); }
  for (const [v, l] of o.tiles || []) h += tile(v, l);
  h += tile(String(B.length - G.length - B.filter(b => b.skip && !b.r).length), 'Open') + '</div>';
  if (G.length) {
    const run = nw(), by = {}; G.forEach(b => (by[day(b.t)] ||= []).push(b));
    const rows = Object.keys(by).sort().map(d => { const t = sum(by[d]); by[d].forEach(b => addB(run, b));
      return `<tr><td>${dd(d)}</td><td class="n">${rec(t)}</td><td class="n"><b>${rec(run)}</b></td><td class="n">${pct(run)}</td><td class="n ${cl(run.u)}">${sg(run.u, 2)}u</td>${T.n ? `<td class="n">${run.n ? sg(run.c / run.n, D) : '\u2013'}</td>` : ''}</tr>`; }).reverse();
    h += `<p class="ps-h no-fold">Running tally, newest day first</p><div class="ps-w ps-run"><table><thead><tr><th>Day</th><th class="n">That day</th><th class="n">Running</th><th class="n">Win rate</th><th class="n">Units</th>${T.n ? '<th class="n">Avg CLV</th>' : ''}</tr></thead><tbody>${rows.join('')}</tbody></table></div>`;
  }
  const L = B.filter(b => b.r || b.live || b.skip).slice(0, 200), hasC = L.some(b => b.close != null), hasV = L.some(b => b.clv != null), A = alt.filter(([k]) => L.some(b => b.alt?.[k]?.r));
  if (o.table !== false && L.length) h += `<p class="ps-h no-fold">Every pick</p><div class="ps-w"><table><thead><tr><th>Date</th><th>Game</th><th>Pick</th>${(o.cols || []).map(c => `<th class="n">${c[0]}</th>`).join('')}${hasC ? '<th class="n">Close</th>' : ''}<th class="n">${o.fin || 'Final'}</th><th>Result</th>${A.map(a => `<th>${a[2] || a[1]}</th>`).join('')}${hasV ? '<th class="n">CLV</th>' : ''}<th class="n">Units</th></tr></thead><tbody>${L.map(b =>
    `<tr><td>${dd(day(b.t))}${tm(b.t) ? `<br><span class="mt">${tm(b.t)}</span>` : ''}</td><td>${b.game}</td><td>${b.pick}</td>${(o.cols || []).map(c => `<td class="n">${c[1](b) ?? '\u2013'}</td>`).join('')}${hasC ? `<td class="n">${b.close ?? '\u2013'}</td>` : ''}<td class="n">${b.fin ?? '\u2013'}</td><td>${b.r ? word(b.r) : `<span class="mt">${b.skip || 'open'}</span>`}</td>${A.map(a => `<td>${word(b.alt?.[a[0]]?.r)}</td>`).join('')}${hasV ? `<td class="n">${b.clv == null ? '\u2013' : sg(b.clv, b.clv % 1 && (b.clv * 10) % 1 ? 2 : 1)}</td>` : ''}<td class="n">${b.r ? sg(b.u || 0, 2) : ''}</td></tr>`).join('')}</tbody></table></div>`;
  return h + '</div>';
};
// Result of a line: d = points past it in the pick's favour; odds default to -110. Sized to win one unit: win +1, loss minus the risk.
window.paperGrade = (d, odds) => d == null || isNaN(d) ? null : d > 0 ? { r: 'W', u: 1 } : d < 0 ? { r: 'L', u: -(odds > 0 ? 100 / odds : -(odds || -110) / 100) } : { r: 'P', u: 0 };
})();
