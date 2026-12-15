// Chance chart (Aidan, Dec 14 2026: "Would it be possible to graph our bet probability like this?", a Sharpr card;
// "All three": NBA and NHL Potential bets, NFL props). One bar per result (or range of results) with its chance under the
// model; bars that win the bet are green, pushes striped, losers gray. Markers: the bet's line (white) and the model's
// projection (green). The headline is the model's chance to hit next to the break-even chance at the bet's price.
// Units only, never dollars (Nov 25 2026 rule for the site's bet pages).
(function () {
  const PHI = x => { const t = 1 / (1 + 0.2316419 * Math.abs(x)), d = 0.3989423 * Math.exp(-x * x / 2),
    p = d * t * (0.3193815 + t * (-0.3565638 + t * (1.781478 + t * (-1.821256 + t * 1.330274)))); return x > 0 ? 1 - p : p; };
  const be = o => o == null ? null : o < 0 ? -o / (-o + 100) : 100 / (o + 100);
  const amer = p => { p = Math.min(Math.max(p, 1e-4), 1 - 1e-4); const v = p >= .5 ? -100 * p / (1 - p) : 100 * (1 - p) / p; return (v > 0 ? '+' : '') + Math.round(v); };
  const pc = p => (p * 100).toFixed(1) + '%';
  const nice = r => { const s = [1, 2, 2.5, 3, 4, 5, 10, 15, 20, 25, 50, 100]; return s.find(x => r / x <= 16) || 100; };
  const f1 = v => Math.abs(v - Math.round(v)) < 1e-9 ? String(Math.round(v)) : v.toFixed(1);
  if (!document.getElementById('pc-css')) {
    const st = document.createElement('style'); st.id = 'pc-css';
    st.textContent = `.pcd{grid-column:1/-1;border:1px solid var(--line,#2a2d44);border-radius:10px;padding:6px 10px 8px;margin:2px 0 4px;background:transparent}
.pcd>summary{cursor:pointer;font-size:12px;letter-spacing:.07em;text-transform:uppercase;color:var(--mut,var(--muted,#9aa3b8));list-style:none}.pcd>summary::-webkit-details-marker{display:none}
.pcd>summary::after{content:' ▾'}.pcd:not([open])>summary::after{content:' ▸'}
.pc-top{display:flex;justify-content:space-between;align-items:flex-end;gap:8px;margin:4px 0 2px}.pc-top b{font-size:26px;line-height:1;color:var(--good,var(--win,#3ddc84));font-family:"Bebas Neue",Impact,sans-serif;font-weight:400}
.pc-top span{font-size:12.5px;color:var(--sub,var(--muted,#aab2c8));text-align:right}.pc-k .neg{color:var(--bad,var(--loss,#ff6b72))}
.pc svg{display:block;width:100%;height:auto}.pc-k{display:flex;flex-wrap:wrap;gap:2px 12px;font-size:12px;color:var(--mut,var(--muted,#9aa3b8))}.pc svg .tx{fill:var(--mut,var(--muted,#9aa3b8))}.pc svg .gl{stroke:var(--line,#2c2e52)}.pc svg .lo{fill:color-mix(in srgb,var(--ink,var(--fg,#f4f6fb)) 28%,transparent)}.pc svg .wi{fill:var(--good,var(--win,#3ddc84))}.pc svg .ln{stroke:var(--ink,var(--fg,#f4f6fb))}.pc svg .md{stroke:var(--good,var(--win,#3ddc84))}.pc-k .ki{background:var(--ink,var(--fg,#f4f6fb))}.pc-k .km{background:var(--good,var(--win,#3ddc84))}.pc-k i{display:inline-block;width:10px;height:3px;vertical-align:middle;margin-right:4px}`;
    document.head.appendChild(st);
  }
  // bins: [{lo, hi, p, s}] with s 'w' win, 'l' loss, 'p' push; lab(v) formats an x value.
  let uid = 0;
  function draw(o) {
    const B = o.bins.filter(b => b.p > 0.0005 || b.s === 'p');
    if (!B.length) return '';
    const W = 340, H = 150, L = 30, R = 6, T = 8, Bt = 126, n = B.length, bw = (W - L - R) / n, mx = Math.max(...B.map(b => b.p)) * 1.12;
    const top = Math.ceil(mx * 20) / 20, y = p => Bt - (Bt - T) * p / top;
    const xAt = v => { // value -> x, piecewise along the bins
      for (let i = 0; i < n; i++) if (v <= B[i].hi || i === n - 1) { const b = B[i], f = Math.min(1, Math.max(0, (v - b.lo) / ((b.hi - b.lo) || 1))); return L + bw * (i + f); }
    };
    const pid = 'pcs' + (++uid);
    let s = `<svg viewBox="0 0 ${W} ${H}" role="img" aria-label="Chance of each result">`;
    s += `<defs><pattern id="${pid}" width="4" height="4" patternUnits="userSpaceOnUse" patternTransform="rotate(45)"><rect width="4" height="4" fill="transparent"/><rect width="2" height="4" fill="#8b90a8"/></pattern></defs>`;
    for (let g = 0; g <= top + 1e-9; g += top > .3 ? .1 : .05) s += `<line x1="${L}" x2="${W - R}" y1="${y(g)}" y2="${y(g)}" class="gl" stroke-width=".6"/><text class="tx" x="${L - 4}" y="${y(g) + 3}" font-size="9" text-anchor="end">${Math.round(g * 100)}%</text>`;
    B.forEach((b, i) => { s += `<rect x="${(L + bw * i + bw * .1).toFixed(1)}" y="${y(b.p).toFixed(1)}" width="${(bw * .8).toFixed(1)}" height="${(Bt - y(b.p)).toFixed(1)}" rx="1.5" ${b.s === 'w' ? 'class="wi"' : b.s === 'p' ? `fill="url(#${pid})"` : 'class="lo"'}><title>${o.lab(b.lo, b.hi)}: ${pc(b.p)}</title></rect>`; });
    const step = Math.max(1, Math.ceil(n / 7));
    B.forEach((b, i) => { if (i % step === 0 || (n <= 9)) s += `<text x="${(L + bw * (i + .5)).toFixed(1)}" class="tx" y="${Bt + 13}" font-size="9" text-anchor="middle">${o.tick(b)}</text>`; });
    if (o.line != null) { const x = xAt(o.line); s += `<line x1="${x}" x2="${x}" y1="${T}" y2="${Bt}" class="ln" stroke-width="2"/>`; }
    if (o.proj != null) { const x = xAt(o.proj); s += `<line x1="${x}" x2="${x}" y1="${T}" y2="${Bt}" class="md" stroke-width="2" stroke-dasharray="4 2"/>`; }
    if (o.xlab) s += `<text x="${(L + W - R) / 2}" class="tx" y="${H - 1}" font-size="9" text-anchor="middle">${o.xlab}</text>`;
    s += '</svg>';
    const win = o.hit != null ? o.hit : B.filter(b => b.s === 'w').reduce((a, b) => a + b.p, 0), push = B.filter(b => b.s === 'p').reduce((a, b) => a + b.p, 0);
    const bk = be(o.odds), need = bk == null ? null : bk * (1 - push), edge = need == null ? null : win - need;
    const sub = [`${esc(o.what)} hits`];
    if (push > .005) sub.push(`push ${pc(push)}`);
    if (need != null) sub.push(`break-even ${pc(need)} at ${o.odds > 0 ? '+' : ''}${Math.round(o.odds)}`);
    sub.push(`fair ${amer(win / Math.max(1e-6, 1 - push))}`);
    const key = `<div class="pc-k">${o.line != null ? `<span><i class="ki"></i>Line ${esc(o.lineTxt || f1(o.line))}</span>` : ''}${o.proj != null ? `<span><i class="km"></i>Model ${esc(o.projTxt || f1(o.proj))}</span>` : ''}${edge != null ? `<span class="${edge > 0 ? '' : 'neg'}">${edge >= 0 ? '+' : '−'}${Math.abs(edge * 100).toFixed(1)} pts over break-even</span>` : ''}${o.note ? `<span>${esc(o.note)}</span>` : ''}</div>`;
    return `<details class="pcd"${o.closed ? '' : ' open'}><summary>Chance chart</summary><div class="pc"><div class="pc-top"><b>${pc(win)}</b><span>${sub.join(' · ')}</span></div>${s}${key}</div></details>`;
  }
  const esc = s => String(s).replace(/[&<>"]/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));

  // Normal results (NBA margins and totals). Win if result > cut (over) or < cut (under); a whole-number cut is a push bin.
  function normal(o) { // {mu, sd, cut, over, width}
    const { mu, sd, cut, over } = o, w = o.width, whole = Math.abs(cut - Math.round(cut)) < 1e-9;
    const cdf = v => PHI((v - mu) / sd), bins = [];
    const lo0 = Math.min(mu - 3 * sd, cut - 2 * w), hi0 = Math.max(mu + 3 * sd, cut + 2 * w);
    const a = whole ? cut - .5 : cut, b = whole ? cut + .5 : cut;
    for (let x = a; x - w > lo0 - w; x -= w) bins.unshift({ lo: x - w, hi: x, s: over ? 'l' : 'w' });
    if (whole) bins.push({ lo: a, hi: b, s: 'p' });
    for (let x = b; x < hi0; x += w) bins.push({ lo: x, hi: x + w, s: over ? 'w' : 'l' });
    bins.forEach((bn, i) => { bn.p = (i === bins.length - 1 ? 1 : cdf(bn.hi)) - (i === 0 ? 0 : cdf(bn.lo)); });
    return bins;
  }
  // Results given as quantiles (NFL props): bins of width w aligned on the line.
  function quant(o) { // {q:[41 values], cut, over, width, int}
    const q = o.q, n = q.length, cdf = v => { if (v < q[0]) return 0; if (v >= q[n - 1]) return 1;
      let i = 0; while (i < n - 2 && q[i + 1] <= v) i++; const a = q[i], b = q[i + 1]; return (i + (b > a ? (v - a) / (b - a) : 1)) / (n - 1); };
    const w = o.width, cut = o.cut, lo0 = Math.max(o.floor ?? -Infinity, q[1]), hi0 = q[n - 2], bins = [];
    for (let x = cut; x > lo0; x -= w) bins.unshift({ lo: Math.max(x - w, o.floor ?? -Infinity), hi: x, s: o.over ? 'l' : 'w' });
    for (let x = cut; x < hi0; x += w) bins.push({ lo: x, hi: x + w, s: o.over ? 'w' : 'l' });
    bins.forEach((bn, i) => { bn.p = (i === bins.length - 1 ? 1 : cdf(bn.hi)) - (i === 0 ? 0 : cdf(bn.lo)); });
    return bins;
  }
  window.ProbChart = { draw, normal, quant, PHI, be, nice, f1 };
})();
