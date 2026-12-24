// CBB spread trackers on Potential bets, paper only (Aidan, Dec 23 2026: "add the v2 with 4+ ... track it in potential bets like you do for the
// others? Send picks in discord. Setup other spread trackers"). Four rules compared up top, then open picks, then each rule's own stats.
// Logged and graded: cbb-data/paper_spreads.json (tools/spreads/paper.py). New picks show within minutes from the alert job's state
// (cbb-alerts-data/state.json "spread_v2", written by spread_v2_watch in tools/cbb_bet_alerts.py). Future edges lists the aat picks (AAtrain's model).
(() => {
const el = document.getElementById('spreadsv2'); if (!el) return;
const css = document.createElement('style');
css.textContent = `#spreadsv2 .sv-r{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(260px,100%),1fr));gap:10px;margin:12px 0 18px}
#spreadsv2 .sv-c{background:var(--card);border:1px solid var(--line);border-radius:12px;padding:12px 14px}#spreadsv2 .sv-c.top1{border-color:var(--or)}
#spreadsv2 .sv-n{display:flex;justify-content:space-between;align-items:baseline;gap:8px;font-weight:600}#spreadsv2 .sv-n small{font-size:12px;font-weight:600;color:var(--or);white-space:nowrap}
#spreadsv2 .sv-w{font-size:14px;color:var(--mut);margin:2px 0 10px}#spreadsv2 .sv-g{display:grid;grid-template-columns:repeat(3,1fr);gap:10px}
#spreadsv2 .sv-g b{display:block;font-family:"Bebas Neue","Barlow Condensed","Arial Narrow",Impact,sans-serif;font-size:24px;font-weight:400;letter-spacing:.02em;line-height:1.1}
#spreadsv2 .sv-g span{display:block;font-size:13px;color:var(--mut);line-height:1.35}#spreadsv2 .sv-h{margin:0 0 8px;font-size:18px;font-weight:600}
#spreadsv2 .sv-p{display:grid;grid-template-columns:repeat(auto-fill,minmax(min(320px,100%),1fr));gap:10px;margin-bottom:20px;align-items:start}
#spreadsv2 .sv-m{font-weight:600;line-height:1.35}#spreadsv2 .sv-d,#spreadsv2 .sv-i{font-size:14px;color:var(--mut)}#spreadsv2 .sv-i{margin:4px 0 0}
#spreadsv2 .sv-t{display:flex;flex-wrap:wrap;gap:6px;margin-top:8px}#spreadsv2 .sv-t span{font-size:12px;font-weight:600;border:1px solid var(--line);border-radius:999px;padding:1px 9px;color:var(--mut)}#spreadsv2 .sv-t span.b4{border-color:var(--or);color:var(--or)}
#spreadsv2 .sv-s{border-top:1px solid var(--line);padding-top:10px}#spreadsv2 .sv-s>h3{margin:4px 0 8px;font-size:18px}`;
document.head.appendChild(css);
const e = x => String(x ?? '').replace(/[&<>"]/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));
const L = v => v == null ? '–' : +v === 0 ? 'PK' : (v > 0 ? '+' : '−') + Math.abs(v), od = v => (v > 0 ? '+' : '−') + Math.abs(v);
const tm = s => new Date(s).toLocaleString('en-US', { weekday: 'short', hour: 'numeric', minute: '2-digit', timeZone: 'America/New_York' });
const get = async u => { const r = await fetch(u + '?t=' + Math.floor(Date.now() / 3e5), { cache: 'no-store' }); if (!r.ok) throw 0; return r.json(); };
const game = b => `${e(b.away)} ${b.neutral ? 'vs' : '@'} ${e(b.home)}`;
const RULES = [
 { k: 'aat', name: 'AAtrain’s model', tag: 'Discord + Future edges', bt: '60.6%', bn: '149-97', dk: s => s.split?.v3m3,
   sum: 'Team ratings are 3+ points off the opener and v3 expects the line to move 1+ point the same way, spread under 20',
   about: 'Two models that have to agree. The team ratings (TeamRankings and Torvik, plus AAtrain’s own ratings from January) say the opener is wrong. v3 says the market is about to correct it. The team ratings’ old lines weren’t saved, so the backtest uses similar ratings as a stand-in. Several cutoffs were compared before picking 3+, so expect less than 60.6%.' },
 { k: 'v3', name: 'All v3 picks', bt: '59.0%', bn: '621-432', dk: s => s.split?.['v3_1.0'],
   sum: 'v3 expects the opening spread to move 1+ point toward this side, spread under 20',
   about: 'v3 predicts how far the opening spread will move, from each team’s recent closing lines, which teams’ and conferences’ openers keep moving the same way, results with shooting luck taken out, recent form, rest and home court. December on, both teams 8+ games. The blind backtest went 551-494 (52.7%) against the close, so the edge is mostly in getting the early number. On November 2026, which it never saw, it went 90-74.' },
 { k: 'v2', name: 'Old v2 picks', bt: '58.7%', bn: '491-345', dk: s => s, dis: true,
   sum: 'The version before v3, any spread size',
   about: 'Kept so v3 has something to beat. It uses the same idea without the opener history, and it isn’t limited to spreads under 20.' },
 { k: 'cur4', name: 'Team ratings alone 4+', bt: '57.4%', bn: '143-106', dk: s => s.split?.cur4,
   sum: 'The team ratings alone, 4+ points off the opener, spread under 20',
   about: 'The rule Future edges used until Dec 23 2026 (its opener half), tracked for comparison. It isn’t your bet record: that’s on the CBB bet card and Bet history.' }];
const ORDER = Object.fromEntries(RULES.map((r, i) => [r.k, i]));
const shut = k => { try { return localStorage.getItem('pfold:' + location.pathname.split('/').pop() + ':sv-' + k) !== '1'; } catch (_) { return true; } };
const row = b => ({ t: b.start, r: b.result || '', u: b.units, clv: b.clv_pts, live: Date.parse(b.start) <= Date.now(), alt: b.result_close ? { cl: { r: b.result_close, u: b.units_close } } : {}, game: game(b),
  pick: `<b>${e(b.side)} ${L(b.line)}</b> ${od(b.odds)} <span class="mut">${e(b.book)}</span>`, close: b.close == null ? null : L(b.close), fin: b.margin == null ? null : b.margin > 0 ? 'Won by ' + b.margin : 'Lost by ' + -b.margin,
  g: [b.line < 0 ? 'fav' : 'dog', b.agree === 0 ? 'dis' : ''], edge: b.edge, cur: b.cur_line });
let last = '';
async function draw() {
  let P = null, S = [];
  try { P = await get('cbb-data/paper_spreads.json'); } catch (_) {}
  try { S = (await get('https://raw.githubusercontent.com/23aatrain/prop-card/cbb-alerts-data/state.json')).spread_v2 || []; } catch (_) {}
  const head = '<h3 style="margin:22px 0 4px">Spread trackers (paper tracked)</h3>';
  if (!P) { if (!last) el.innerHTML = head + '<p class="mut">The picks couldn’t be loaded. Try again in a few minutes.</p>'; return; }
  const M = new Map(S.map(b => [b.key, b])); for (const b of P.bets || []) M.set(b.key, b);
  const B = [...M.values()].map(b => ({ ...b, rule: b.rule || 'v2' })).filter(b => b.rule in ORDER), now = Date.now(), K = P.season_check || {};
  const sig = JSON.stringify([B, K, B.filter(b => Date.parse(b.start) <= now).length]); if (sig === last) return; last = sig;
  const G = {}; for (const b of B) if (!b.result && Date.parse(b.start) > now) (G[[b.date, b.away, b.home, b.side].join('|')] ||= []).push(b);
  const open = Object.values(G).map(v => v.sort((a, b) => ORDER[a.rule] - ORDER[b.rule])).sort((a, b) => a[0].start.localeCompare(b[0].start) || ORDER[a[0].rule] - ORDER[b[0].rule]);
  const card = v => { const b = v[0], q = v.find(x => x.rule === 'aat' || x.rule === 'v3') || v.find(x => x.rule === 'v2'), nums = [...new Set(v.map(x => `${L(x.line)} ${od(x.odds)} ${x.book}`))];
    return `<div class="sv-c${b.rule === 'aat' ? ' top1' : ''}"><div class="sv-d">${tm(b.start)} ET</div><div class="sv-m">${game(b)}</div><div><b>${e(b.side)} ${L(b.line)} ${od(b.odds)}</b> <span class="mut">${e(b.book)}</span></div>`
      + `<div class="sv-i">Opener ${L(b.open_line)}${q ? `, ${q.rule === 'v2' ? 'v2' : 'v3'} expects ${L(q.model_line)}` : ''}${b.cur_line == null ? '' : `, team ratings ${L(b.cur_line)}`}.${nums.length > 1 ? ' Some trackers logged it at a different price.' : ''}</div><div class="sv-t">${v.map(x => `<span class="${x.rule === 'aat' ? 'b4' : ''}">${RULES[ORDER[x.rule]].name}</span>`).join('')}</div></div>`; };
  el.innerHTML = head + '<p class="mut no-fold">Four paper rules on opening spreads. A pick is tracked once one of your books or Novig has the opener’s number or better at a price better than −115, sized to win 1 unit. One game can be in several trackers, so don’t add the records together.</p>'
    + '<div class="sv-r">' + RULES.map(R => { const A = B.filter(b => b.rule === R.k), n = c => A.filter(b => b.result === c).length, w = n('W'), l = n('L'), u = A.reduce((s, b) => s + (b.result ? b.units || 0 : 0), 0), o = A.filter(b => !b.result).length, d = R.dk(K)?.at_open;
      return `<div class="sv-c${R.k === 'aat' ? ' top1' : ''}"><div class="sv-n"><span>${R.name}</span>${R.tag ? `<small>${R.tag}</small>` : ''}</div><div class="sv-w">${R.sum}</div><div class="sv-g"><div><b>${R.bt}</b><span>Backtest<br>${R.bn}</span></div><div><b>${d ? `${d.w}-${d.l}` : '–'}</b><span>All openers<br>since Dec 1</span></div><div><b class="${u > 0 ? 'pos' : u < 0 ? 'neg' : ''}">${w}-${l}${n('P') ? '-' + n('P') : ''}</b><span>Live paper<br>${w + l ? `${u < 0 ? '−' : '+'}${Math.abs(u).toFixed(1)}u` : 'No results yet'}${o ? `, ${o} open` : ''}</span></div></div></div>`; }).join('') + '</div>'
    + '<p class="sv-h">Open picks</p>' + (open.length ? `<div class="sv-p">${open.map(card).join('')}</div>` : '<p class="mut no-fold">No open picks at a bettable number right now.</p>')
    + RULES.map(R => `<div class="sv-s${shut(R.k) ? ' pf-shut' : ''}" data-pfold="sv-${R.k}"><h3>${R.name}: results</h3><p class="mut">${R.about}</p>${paperStats(B.filter(b => b.rule === R.k).map(row), { main: 'At your books', alt: [['cl', 'Vs the close', 'Vs close']], groups: [...(R.dis ? [['dis', 'Team ratings disagree']] : []), ['fav', 'Favorites'], ['dog', 'Underdogs']], cols: [['Edge', b => b.edge == null ? null : (+b.edge).toFixed(1)], ['Team ratings', b => b.cur == null ? null : L(b.cur)]], fin: 'Margin' })}</div>`).join('');
}
draw(); setInterval(draw, 3e5);
})();
