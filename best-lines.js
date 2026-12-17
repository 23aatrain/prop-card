// Best sportsbook line for each graded potential bet (Aidan, Dec 14 2026: "show best sportsbook line in potential bets").
// Used by nba-grades.html / nhl-grades.html (and their Potential bets views). Reads Action Network's public odds feed in the browser
// (the same books as the Line Shop: FanDuel, BetMGM, Caesars, Fanatics, DraftKings, bet365, BetRivers, Hard Rock), finds each graded
// bet's exact market at every book and fills <div class="blx" data-gid data-i> under the bet: best playable price first. "Playable"
// = still meets the grade (the page's "playable to" number). Places nothing; read-only public prices.
(function(){
  const BOOKS = {69:'FanDuel', 75:'BetMGM', 49:'Caesars', 2988:'Fanatics', 68:'DraftKings', 79:'bet365', 71:'BetRivers', 2724:'Hard Rock'};
  const norm = s => String(s || '').toLowerCase().normalize('NFKD').replace(/[̀-ͯ]/g, '').replace(/[^a-z0-9 ]/g, ' ').replace(/\s+/g, ' ').trim();
  const etDate = k => { const p = new Intl.DateTimeFormat('en-CA', {timeZone: 'America/New_York', year: 'numeric', month: '2-digit', day: '2-digit'}).formatToParts(new Date(Date.now() + k*864e5));
    const g = t => p.find(x => x.type === t).value; return g('year') + g('month') + g('day'); };
  const odd = o => o == null ? '–' : (o > 0 ? '+' : '') + Math.round(o);
  const dec = a => a > 0 ? 1 + a/100 : 1 + 100/Math.abs(a);
  const esc = s => String(s ?? '').replace(/[&<>"]/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));
  const cache = {};
  async function load(lg){
    if (cache[lg] && Date.now() - cache[lg].t < 120000) return cache[lg].games;
    const res = await Promise.allSettled([0,1,2,3].map(k => fetch(`https://api.actionnetwork.com/web/v2/scoreboard/${lg}?bookIds=${Object.keys(BOOKS).join(',')}&date=${etDate(k)}`).then(r => r.json())));
    const games = []; for (const r of res) if (r.status === 'fulfilled') for (const g of (r.value.games || [])) games.push(g);
    if (!games.length && res.every(r => r.status !== 'fulfilled')) throw new Error('sportsbook prices unavailable');
    cache[lg] = { t: Date.now(), games }; return games;
  }
  const same = (anTeam, T) => { if (!anTeam || !T) return false; const a = norm(anTeam.full_name || anTeam.display_name), n = norm(T.n), sn = norm(T.sn);
    return a === n || a.endsWith(' ' + sn) || (anTeam.abbr && anTeam.abbr.toUpperCase() === T.t); };
  // offers for one bet: [{book, line, odds}]
  function offers(g, b, homeId, awayId){
    const out = [];
    for (const [bid, name] of Object.entries(BOOKS)){
      const ev = g.markets && g.markets[bid] && g.markets[bid].event; if (!ev) continue;
      const tid = b.side === 'home' ? homeId : awayId;
      const list = b.k === 'ml' ? ev.moneyline : b.k === 'spread' ? ev.spread : ev.total;
      for (const x of (list || [])){
        if (x.is_live || x.odds == null) continue;
        if (b.k === 'total' ? x.side !== b.side : x.team_id !== tid) continue;
        out.push({ book: name, line: b.k === 'ml' ? null : x.value, odds: x.odds });
      }
    }
    return out;
  }
  window.fillBestLines = async function(lg, D, byT){
    const slots = [...document.querySelectorAll('.blx[data-gid]')]; if (!slots.length) return;
    let games; try{ games = await load(lg); }catch(e){ slots.forEach(s => s.innerHTML = `<span class="blno">Best line: ${esc(e.message)}</span>`); return; }
    for (const s of slots){
      const u = D.up.find(x => x.id === s.dataset.gid), b = u && u.bets[+s.dataset.i]; if (!b){ s.innerHTML = ''; continue; }
      const H = byT[u.h], A = byT[u.a], t0 = Date.parse(u.t);
      const g = games.find(x => { const h = x.teams.find(t => t.id === x.home_team_id), a = x.teams.find(t => t.id === x.away_team_id);
        return same(h, H) && same(a, A) && Math.abs(Date.parse(x.start_time) - t0) < 18*3600000; });
      if (!g){ s.innerHTML = '<span class="blno">Best line: game not posted at the books yet</span>'; continue; }
      const of = offers(g, b, g.home_team_id, g.away_team_id);
      const ok = o => b.worst == null ? true : b.k === 'ml' ? o.odds >= b.worst - 1e-9 : b.k === 'spread' ? o.line >= b.worst - 1e-9
        : b.side === 'over' ? o.line <= b.worst + 1e-9 : o.line >= b.worst - 1e-9;
      const lv = o => b.k === 'ml' ? 0 : b.k === 'spread' ? o.line : b.side === 'over' ? -o.line : o.line;
      of.forEach(o => { o.ok = ok(o); o.d = dec(o.odds); });
      // a spread/total priced worse than -150 is an alternate line (Action Network sometimes sends BetMGM's), not a "best line"
      const sane = o => b.k === 'ml' || lg === 'nhl' || (o.odds >= -150 && o.odds < 145) ? 1 : 0;
      of.sort((x, y) => (y.ok - x.ok) || (sane(y) - sane(x)) || (lv(y) - lv(x)) || (y.d - x.d));
      const seen = new Set(), top = of.filter(o => { const k = o.book; if (seen.has(k)) return false; seen.add(k); return true; });
      const ln = o => b.k === 'ml' ? '' : (b.k === 'spread' ? (o.line > 0 ? '+' : '') + o.line : o.line) + ' ';
      if (!top.length){ s.innerHTML = '<span class="blno">Best line: no sportsbook price posted yet</span>'; continue; }
      const best = top[0];
      s.innerHTML = best.ok
        ? `<span class="blbest">Best line: ${esc(best.book)} ${esc(ln(best))}${odd(best.odds)}</span>${top.length > 1 ? `<span class="blrest"> · ${top.slice(1, 4).map(o => `<span class="${o.ok ? '' : 'blno'}">${esc(o.book)} ${esc(ln(o))}${odd(o.odds)}</span>`).join(' · ')}</span>` : ''}`
        : `<span class="blno">No book is at a playable price right now (best: ${esc(best.book)} ${esc(ln(best))}${odd(best.odds)})</span>`;
    }
  };
})();
