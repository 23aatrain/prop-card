/* Team info window (Dec 15 2026, Aidan: "inside of bet card, have the same information pop-up that does when you click on teams in team grade").
   Two halves, one file:
   - On the bet cards (nfl, cfb, cbb, nba, nhl .html): team names and logos become tappable and open a window over the card.
   - On the Team grades pages, opened as ?pop=TEAM inside that window: only that team's panel shows. So the panel has one source.
   Teams are matched by logo file (football, college) or exact abbreviation (NBA, NHL); a team without an exact match isn't tappable. */
(function () {
  'use strict';
  var file = (location.pathname.split('/').pop() || '').toLowerCase();
  var gm = /^(nfl|cfb|cbb|nba|nhl)-grades\.html$/.exec(file), cm = /^(nfl|cfb|cbb|nba|nhl)\.html$/.exec(file);

  // ---------- Team grades page, inside the window ----------
  if (gm) {
    var want = new URLSearchParams(location.search).get('pop'), up = null;
    try { up = window.parent !== window && window.parent.teamPop; } catch (e) {}
    if (!want || !up) return;
    var st = document.createElement('style');
    st.textContent = 'html.tpop,html.tpop body{overflow:hidden!important}html.tpop body{visibility:hidden}' +
      'html.tpop tr.tp-row .tp-in{visibility:visible;position:fixed;inset:0;z-index:99999;overflow:auto;overscroll-behavior:contain;max-width:none!important;width:auto!important;margin:0!important;padding:14px 16px 28px!important;box-sizing:border-box;background:var(--surface,var(--card,var(--bg)));text-align:left;-webkit-overflow-scrolling:touch}html.tpop tr.tp-row .tp-in>*{flex:none}';
    document.documentElement.classList.add('tpop'); document.documentElement.append(st);
    var n = 0, iv = setInterval(function () {
      if (document.querySelector('tr.tp-row .tp-in')) { clearInterval(iv); up.ready(); return; }
      // football pages have no link to one team, so open it once the table is drawn (the others open from the # in the address)
      if (/nfl|cfb/.test(gm[1]) && document.querySelector('#gTable tr.tr-team') && typeof window.openTeam === 'function') { try { window.openTeam(want, true); } catch (e) {} }
      if (++n > 250) clearInterval(iv);
    }, 80);
    document.addEventListener('keydown', function (e) { if (e.key === 'Escape') up.close(); });
    document.addEventListener('click', function (e) { var a = e.target.closest && e.target.closest('a[href]'); if (a && !/^#/.test(a.getAttribute('href'))) { a.target = '_blank'; a.rel = 'noopener'; } }, true);
    return;
  }
  if (!cm) return;

  // ---------- Bet card ----------
  var sport = cm[1], college = sport === 'cfb' || sport === 'cbb', byFile = null, names = null;
  var SETS = { nba: 'ATL BKN BOS CHA CHI CLE DAL DEN DET GS HOU IND LAC LAL MEM MIA MIL MIN NO NY OKC ORL PHI PHX POR SA SAC TOR UTAH WSH',
    nhl: 'ANA BOS BUF CAR CBJ CGY CHI COL DAL DET EDM FLA LAK MIN MTL NJD NSH NYI NYR OTT PHI PIT SEA SJS STL TBL TOR UTA VAN VGK WPG WSH',
    nfl: 'ARI ATL BAL BUF CAR CHI CIN CLE DAL DEN DET GB HOU IND JAX KC LA LAC LV MIA MIN NE NO NYG NYJ PHI PIT SEA SF TB TEN WAS' };
  var ALIAS = { nba: { UTA: 'UTAH', GSW: 'GS', NOP: 'NO', SAS: 'SA', NYK: 'NY', WAS: 'WSH', PHO: 'PHX', BRK: 'BKN', CHO: 'CHA' },
    nhl: { LA: 'LAK', NJ: 'NJD', SJ: 'SJS', TB: 'TBL', UTAH: 'UTA', WAS: 'WSH', MON: 'MTL', CLB: 'CBJ', VEG: 'VGK', NAS: 'NSH' },
    nfl: { WSH: 'WAS', LAR: 'LA', JAC: 'JAX' } };
  var known = {}; (SETS[sport] || '').split(' ').forEach(function (t) { if (t) known[t] = t; });
  Object.keys(ALIAS[sport] || {}).forEach(function (a) { known[a] = ALIAS[sport][a]; });
  var abbr = function (s) { return Object.prototype.hasOwnProperty.call(known, s) ? known[s] : null; };
  var nrm = function (s) { return String(s || '').toLowerCase().normalize('NFKD').replace(/[̀-ͯ]/g, '').replace(/&/g, ' and ').replace(/[^a-z0-9 ]/g, ' ').replace(/\s+/g, ' ').trim(); };

  var css = document.createElement('style');
  css.textContent = '.tpl{cursor:pointer;text-decoration:underline dotted;text-decoration-color:color-mix(in srgb,currentColor 55%,transparent);text-underline-offset:3px;padding:5px 0;-webkit-tap-highlight-color:transparent}' +
    '.tpl:hover{text-decoration-style:solid}img.tpl{padding:0}.tpl:focus-visible{outline:2px solid var(--accent);outline-offset:2px;border-radius:4px}' +
    'dialog.tpw{box-sizing:border-box;width:min(860px,calc(100vw - 20px));max-width:none;height:min(86vh,900px);max-height:none;padding:0;border:1px solid var(--line,#444);border-radius:16px;overflow:hidden;background:var(--surface,var(--bg,#14152b));color:var(--fg,#eee);box-shadow:0 24px 70px rgba(0,0,0,.5)}' +
    'dialog.tpw[open]{display:flex;flex-direction:column}dialog.tpw::backdrop{background:rgba(0,0,0,.6)}' +
    '.tpw-h{display:flex;align-items:center;gap:12px;padding:8px 8px 8px 16px;border-bottom:1px solid var(--line,#444);font:700 15px/1.2 "Barlow Condensed","Arial Narrow",system-ui,sans-serif;letter-spacing:.06em;text-transform:uppercase}' +
    '.tpw-h a{margin-left:auto;color:var(--accent);text-decoration:none;white-space:nowrap}.tpw-h button{flex:none;width:44px;height:44px;border:0;border-radius:10px;background:transparent;color:inherit;font:400 26px/1 system-ui;cursor:pointer}.tpw-h button:hover{background:color-mix(in srgb,currentColor 10%,transparent)}' +
    '.tpw-b{position:relative;flex:1;min-height:0}.tpw-b iframe{position:absolute;inset:0;width:100%;height:100%;border:0;opacity:0}.tpw.ok iframe{opacity:1}.tpw-m{padding:22px 16px;margin:0;color:var(--muted,#999)}.tpw.ok .tpw-m{display:none}';
  document.head.append(css);

  var dlg = null, timer = 0, from = null;
  window.teamPop = {
    ready: function () { clearTimeout(timer); if (dlg) dlg.classList.add('ok'); },
    close: function () { if (dlg && dlg.open) dlg.close(); },
    open: function (team, label) {
      if (!dlg) {
        dlg = document.createElement('dialog'); dlg.className = 'tpw';
        dlg.innerHTML = '<div class="tpw-h"><span></span><a target="_blank" rel="noopener">All team grades</a><button type="button" aria-label="Close">×</button></div><div class="tpw-b"><p class="tpw-m" role="status"></p></div>';
        dlg.querySelector('button').onclick = window.teamPop.close;
        dlg.addEventListener('click', function (e) { if (e.target === dlg) dlg.close(); });
        dlg.addEventListener('close', function () { clearTimeout(timer); var f = dlg.querySelector('iframe'); if (f) f.remove(); document.documentElement.style.overflow = ''; if (from && from.isConnected) from.focus({ preventScroll: true }); });
        document.body.append(dlg);
      }
      var old = dlg.querySelector('iframe'); if (old) old.remove();
      dlg.classList.remove('ok'); dlg.setAttribute('aria-label', label + ' team info');
      dlg.querySelector('.tpw-h span').textContent = 'Team info'; dlg.querySelector('.tpw-h a').href = sport + '-grades.html';
      var msg = dlg.querySelector('.tpw-m'); msg.textContent = 'Loading ' + label + '…';
      var f = document.createElement('iframe'), k = encodeURIComponent(team); f.title = label + ' team info';
      f.src = sport + '-grades.html?pop=' + k + (sport === 'cbb' ? '#team=' + k : college || sport === 'nfl' ? '' : '#' + k);
      dlg.querySelector('.tpw-b').append(f);
      clearTimeout(timer); timer = setTimeout(function () { msg.textContent = 'Couldn’t load ' + label + ' right now. Try "All team grades" above.'; }, 18000);
      document.documentElement.style.overflow = 'hidden'; if (!dlg.open) dlg.showModal();
    }
  };

  // ---------- make names and logos tappable ----------
  function mark(el, team, label) { if (el.classList.contains('tpl')) return; el.classList.add('tpl'); el.dataset.tpTeam = team; el.dataset.tpLabel = label;
    el.title = label + ' team info';
    if (el.tagName !== 'IMG') { el.setAttribute('role', 'button'); el.tabIndex = 0; } }   // the logo is a second way in: one stop per team for the keyboard
  // wrap characters [a, b) of a text node
  function wrap(node, a, b, team, label) {
    var t = node.splitText(a); t.splitText(b - a); var s = document.createElement('span'); t.replaceWith(s); s.append(t); mark(s, team, label || t.data.trim()); }
  var inside = function (n) { return (n.nodeType === 1 ? n : n.parentElement).closest('.tpl,a,button,dialog'); };
  // abbreviations inside one element's own text ("SEA 17 – SF 10", "BOS @ MIA", " SEA · WR")
  function tokens(el, firstOnly) {
    var w = document.createTreeWalker(el, NodeFilter.SHOW_TEXT), L = [], n; while ((n = w.nextNode())) if (!inside(n)) L.push(n);
    L.forEach(function (n) { var re = /(^|[^A-Za-z0-9])([A-Z]{2,4})(?![A-Za-z0-9])/g, m, hits = [];
      if (firstOnly) { m = /^(\s*)([A-Z]{2,4})(?=\s*$|\s*·)/.exec(n.data); if (m && abbr(m[2])) hits.push([m[1].length, m[2]]); }
      else while ((m = re.exec(n.data))) { if (abbr(m[2])) hits.push([m.index + m[1].length, m[2]]); }
      hits.reverse().forEach(function (h) { wrap(n, h[0], h[0] + h[1].length, abbr(h[1]), h[1]); }); }); }
  // the team's name at the start of a text node (football: abbreviation; college: any spelling the site's logo list has for this logo)
  function lead(node, team, fileKey) {
    if (!node || node.nodeType !== 3 || inside(node) || !node.data.trim()) return;
    var a = node.data.length - node.data.trimStart().length, s = node.data.slice(a), len = 0;
    if (!college) { var m = /^[A-Z]{2,3}(?![A-Za-z0-9])/.exec(s); if (m && abbr(m[0]) === team) len = m[0].length; }
    else if (node.parentElement.closest('.game,.sbn') && !/ \+ | at | vs /.test(s)) len = s.trimEnd().length;   // the label is just this team
    else { (names[fileKey] || []).forEach(function (nm) { if (nm.length > len && s.slice(0, nm.length).toLowerCase() === nm.toLowerCase() && !/[A-Za-z0-9]/.test(s[nm.length] || '')) len = nm.length; }); }
    if (len) wrap(node, a, a + len, team, college ? team : null); }
  function firstText(el) { if (!el) return null; var w = document.createTreeWalker(el, NodeFilter.SHOW_TEXT), n; while ((n = w.nextNode())) if (n.data.trim()) return n; return null; }
  function scan() {
    if (college && !byFile) return;
    if (college || sport === 'nfl') document.querySelectorAll('img.tlg:not(.tpl)').forEach(function (i) {
      if (inside(i)) return;
      var m = (college ? /(?:^|\/)logos\/(\d+\.png)$/ : /logos\/nfl\/([A-Z]+)\.png$/).exec(i.getAttribute('src') || ''), team = m && (college ? byFile[m[1]] : abbr(m[1])); if (!team) return;
      mark(i, team, team); var nx = i.nextSibling; if (nx && nx.nodeType === 1 && nx.tagName !== 'IMG') nx = firstText(nx);
      if (nx) lead(nx, team, m[1]);
      else { var leg = i.closest('.pleg'); if (leg && leg.querySelectorAll('.plg img').length === 1) lead(firstText(leg.querySelector('.plt')), team, m[1]); }
    });
    if (!college) {
      document.querySelectorAll('.slip .player .tm,.pg .tm').forEach(function (e) { if (!inside(e)) tokens(e, true); });
      if (sport !== 'nfl') {
        document.querySelectorAll('.slip .game > span:first-child').forEach(function (e) { tokens(e, false); });
        document.querySelectorAll('.slip .player .jersey:not(.tpl)').forEach(function (e) { var t = e.parentElement.querySelector('.tm .tpl'); if (t) mark(e, t.dataset.tpTeam, t.dataset.tpLabel); });
      }
    } }
  var q = 0; function later() { if (!q) q = setTimeout(function () { q = 0; try { scan(); } catch (e) { console.error('team-pop', e); } }, 60); }

  // ahead of the card's own taps, so opening a team never folds or opens the row it sits on
  function act(e) { var t = e.target.closest && e.target.closest('.tpl'); if (!t) return;
    if (e.type === 'keydown' && e.key !== 'Enter' && e.key !== ' ') return;
    e.preventDefault(); e.stopImmediatePropagation(); from = t; window.teamPop.open(t.dataset.tpTeam, t.dataset.tpLabel); }
  window.addEventListener('click', act, true); window.addEventListener('keydown', act, true);

  function start() { later(); new MutationObserver(later).observe(document.body, { childList: true, subtree: true }); }
  if (!college) { document.readyState === 'loading' ? document.addEventListener('DOMContentLoaded', start) : start(); return; }
  var v = Math.floor(Date.now() / 3e5);
  // college: logo file -> the team as Team grades spells it
  Promise.all([fetch(sport + '-data/logos.json').then(function (r) { return r.json(); }),
    sport === 'cfb' ? fetch('cfb-data/grades.csv?t=' + v).then(function (r) { return r.text(); }).then(function (t) { var L = t.trim().split(/\r?\n/), c = L[0].replace(/^﻿/, '').split(',').indexOf('team'); return c < 0 ? [] : L.slice(1).map(function (l) { return (l.match(/("([^"]|"")*"|[^,]*)(,|$)/g) || [])[c].replace(/,$/, '').replace(/^"|"$/g, ''); }); })
      : fetch('cbb-data/grades_wk.json?t=' + v).then(function (r) { return r.json(); }).then(function (j) { return Object.keys(j.d); })])
    .then(function (a) { var L = a[0], ok = {}; a[1].forEach(function (t) { ok[t] = 1; }); byFile = {}; names = {};
      Object.keys(L).forEach(function (k) { (names[L[k]] = names[L[k]] || []).push(k); if (ok[k] && !byFile[L[k]]) byFile[L[k]] = k; }); start(); })
    .catch(function () {});
})();
