// CBB spread model v2 on Potential bets, paper only (Aidan, Dec 23 2026: "look to improve the spread bets and track it like you do for model V2").
// Logged and graded picks: cbb-data/paper_spreads.json (tools/spreads/paper.py). New picks show within minutes from the alert job's
// state (cbb-alerts-data/state.json "spread_v2"). Real spread bets still come from the Future edges rule.
(() => {
const el = document.getElementById('spreadsv2'); if (!el) return;
const e = x => String(x ?? '').replace(/[&<>"]/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));
const L = v => v == null ? '–' : +v === 0 ? 'PK' : (v > 0 ? '+' : '−') + Math.abs(v), od = v => (v > 0 ? '+' : '−') + Math.abs(v);
const tm = s => new Date(s).toLocaleString('en-US', { weekday: 'short', hour: 'numeric', minute: '2-digit', timeZone: 'America/New_York' });
const get = async u => { const r = await fetch(u + '?t=' + Math.floor(Date.now() / 3e5), { cache: 'no-store' }); if (!r.ok) throw 0; return r.json(); };
const game = b => `${e(b.away)} ${b.neutral ? 'vs' : '@'} ${e(b.home)}`, head = '<h3 style="margin:22px 0 4px">Spread model v2 (paper tracked)</h3>';
async function draw() {
  let P = null, S = [];
  try { P = await get('cbb-data/paper_spreads.json'); } catch (_) {}
  try { S = (await get('https://raw.githubusercontent.com/23aatrain/prop-card/cbb-alerts-data/state.json')).spread_v2 || []; } catch (_) {}
  if (!P) { el.innerHTML = head + '<p class="mut">The picks couldn’t be loaded. Try again in a few minutes.</p>'; return; }
  const M = new Map(S.map(b => [b.key, b])); for (const b of P.bets || []) M.set(b.key, b);
  const B = [...M.values()], now = Date.now(), up = B.filter(b => !b.result && Date.parse(b.start) > now).sort((a, b) => a.start.localeCompare(b.start)), K = P.season_check;
  const chk = K && K.n ? ` Every pick at the opener since Dec 1, bettable or not: <b>${K.at_open.w}-${K.at_open.l}</b> (${K.at_open.pct}%), and ${K.vs_close.w}-${K.vs_close.l} against the close.` : '';
  el.innerHTML = head + `<p class="mut">Predicts how far the opening spread will move, from past closing lines, results with shooting luck taken out, recent form, rest and home court. A pick is a predicted move of 1+ point, December on, both teams 8+ games. It’s tracked once one of your books or Novig has the opener’s number or better at a price better than −115, sized to win 1 unit. Blind test on 2024-25 and 2025-26: <b>491-345 (58.7%)</b> at the opener and 440-393 (52.8%) against the close, so the edge is mostly in getting the early number.${chk} Paper only: your real spread bets haven’t changed.</p>`
    + (up.length ? `<div class="scroll s2"><table class="stack"><thead><tr><th>Tip (ET)</th><th>Game</th><th>Pick</th><th>Price</th><th class="r">Opener</th><th class="r">Expected close</th><th class="r">Edge</th><th>Current model</th></tr></thead><tbody>${up.map(b => `<tr><td>${tm(b.start)}</td><td>${game(b)}</td><td><b>${e(b.side)} ${L(b.line)}</b></td><td>${od(b.odds)} ${e(b.book)}</td><td class="r">${L(b.open_line)}</td><td class="r">${L(b.model_line)}</td><td class="r">${(+b.edge).toFixed(1)}</td><td>${b.cur_line == null ? '–' : `${b.agree ? 'Agrees' : 'Disagrees'} (${L(b.cur_line)})`}</td></tr>`).join('')}</tbody></table></div>` : '<p class="mut">No open picks at a bettable number right now.</p>')
    + paperStats(B.map(b => ({ t: b.start, r: b.result || '', u: b.units, clv: b.clv_pts, live: Date.parse(b.start) <= now, alt: b.result_close ? { cl: { r: b.result_close, u: b.units_close } } : {}, game: game(b),
      pick: `<b>${e(b.side)} ${L(b.line)}</b> ${od(b.odds)} <span class="mut">${e(b.book)}</span>`, close: b.close == null ? null : L(b.close), fin: b.margin == null ? null : b.margin > 0 ? 'Won by ' + b.margin : 'Lost by ' + -b.margin,
      g: [b.line < 0 ? 'fav' : 'dog', b.agree === 1 ? 'ag' : b.agree === 0 ? 'dis' : '', b.cur_line != null && b.open_line - b.cur_line >= 4 ? 'ag4' : ''], edge: b.edge, cur: b.cur_line })), { main: 'At your books', alt: [['cl', 'Vs the close', 'Vs close']], groups: [['ag', 'Current model agrees'], ['ag4', 'Agrees by 4+ points'], ['dis', 'Current model disagrees'], ['fav', 'Favorites'], ['dog', 'Underdogs']], cols: [['Edge', b => b.edge == null ? null : (+b.edge).toFixed(1)], ['Current model', b => b.cur == null ? null : L(b.cur)]], fin: 'Margin' });
}
draw(); setInterval(draw, 3e5);
})();
