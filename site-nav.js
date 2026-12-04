/* Shared site menu for every prop-card page (Dec 1 2026).
   Include right after <body>:  <script src="site-nav.js"></script>
   - Row 1: Home + one tab per sport (one line, scrolls sideways on a phone).
   - Row 2: the pages inside the current sport (bet card, grades, sim...).
   - Hides while you scroll down, comes back when you scroll up.
   - Folds each page's long footer into "How this page works" (the last line, the disclaimer, stays visible).
   - Remembers the last page you opened so Home can offer "Pick up where you left off".
   To add a page: add it to SITE below. Nothing else needs to change. */
(function () {
  // Shown inside another page (e.g. the Edge Sheet tab on ufc.html): no second menu.
  try { if (window.self !== window.top) return; } catch (e) { return; }
  var SITE = [
    { id: 'nfl', label: 'NFL', icon: '\ud83c\udfc8', pages: [
      { href: 'nfl.html', label: 'Bet card', desc: 'Live player props, pre-game board and past weeks' },
      { href: 'nfl-grades.html', label: 'Team grades', desc: 'Model grades, spreads and injuries' },
      { href: 'nfl-sim.html', label: 'Playoff sim', desc: 'Playoff odds from the model' } ] },
    { id: 'cfb', label: 'College FB', icon: '\ud83c\udfdf\ufe0f', pages: [
      { href: 'cfb.html', label: 'Bet card', desc: "This week's CFB bets, live" },
      { href: 'cfb-grades.html', label: 'Team grades', desc: 'All FBS teams graded 1-100' },
      { href: 'cfp-sim.html', label: 'CFP sim', desc: 'Playoff bracket odds' },
      { href: 'cfb-week.html', label: 'This week', desc: "This week's spreads and over/unders" },
      { href: 'cfb-history.html', label: 'Bet history', desc: 'Your graded CFB bets by week' } ] },
    { id: 'cbb', label: 'College BB', icon: '\ud83c\udfc0', pages: [
      { href: 'cbb.html', label: 'Bet card', desc: 'Live CBB bets' },
      { href: 'cbb-grades.html', label: 'Team grades', desc: 'Edges, upcoming games, all D1 grades and team profiles' },
      { href: 'cbb-bracket.html', label: 'Bracketology', desc: "The model's projected NCAA tournament field, updated every morning" },
      { href: 'cbb-history.html', label: 'Bet history', desc: 'Your graded CBB bets by day' } ] },
    { id: 'ufc', label: 'UFC', icon: '\ud83e\udd4a', pages: [
      { href: 'ufc.html', label: 'Bet card', desc: 'Fight-night bets, live' },
      { href: 'ufc-edge.html', label: 'Edge sheet', desc: 'Octagon Edge: backtested angles' } ] },
    { id: 'golf', label: 'Golf', icon: '\u26f3', pages: [
      { href: 'golf-live.html', label: 'Live tracker', desc: 'Live hole scoring and follow a group' } ] },
    { id: 'tools', label: 'Tools', icon: '\ud83d\udee0\ufe0f', pages: [
      { href: 'lines.html', label: 'Line shop', desc: 'Best price across your books, Novig and Kalshi' } ] },
    { id: 'games', label: 'Games', icon: '\ud83c\udfae', pages: [
      { href: 'https://23aatrain.github.io/atrains-games/', label: "Atrain's Games", desc: "You're the Ref and Call the Play", ext: true } ] }
  ];
  window.PROP_SITE = SITE;

  var file = (location.pathname.split('/').pop() || 'index.html').toLowerCase();
  if (file.indexOf('.') < 0) file = 'index.html';
  var cur = null, curPage = null;
  SITE.forEach(function (s) { s.pages.forEach(function (p) { if (p.href.toLowerCase() === file) { cur = s; curPage = p; } }); });
  var isHome = file === 'index.html';

  // Remember the last page opened (for Home's "Pick up where you left off").
  if (curPage) { try { localStorage.setItem('propcard:last', JSON.stringify({ href: curPage.href, label: cur.label + ' \u00b7 ' + curPage.label, t: Date.now() })); } catch (e) {} }

  var css = [
    '.sn{position:sticky;top:0;z-index:1000;background:rgba(10,11,24,.92);-webkit-backdrop-filter:blur(10px);backdrop-filter:blur(10px);border-bottom:1px solid rgba(255,255,255,.08);font-family:"Barlow Condensed","Arial Narrow",system-ui,-apple-system,"Segoe UI",sans-serif;transition:transform .22s ease;color:#f4f6fb}',
    '.sn.sn-hide{transform:translateY(-100%)}',
    '.sn *{box-sizing:border-box}',
    '.sn-in{max-width:1100px;margin:0 auto;padding:0 max(10px,env(safe-area-inset-left,0px))}',
    '.sn-r1{display:flex;align-items:center;gap:6px;height:48px}',
    '.sn-brand{flex:none;display:flex;align-items:center;gap:8px;color:#fff;text-decoration:none;font-weight:700;font-size:19px;letter-spacing:.06em;text-transform:uppercase;padding:6px 10px 6px 4px;margin-right:4px;border-right:1px solid rgba(255,255,255,.12)}',
    '.sn-brand img{display:block;height:34px;width:auto;background:#000;border-radius:7px;padding:2px 5px;border:1px solid rgba(255,255,255,.14)}',
    '.sn-tabs{display:flex;gap:2px;overflow-x:auto;scrollbar-width:none;-webkit-overflow-scrolling:touch;flex:1;min-width:0;mask-image:linear-gradient(90deg,#000 92%,transparent);-webkit-mask-image:linear-gradient(90deg,#000 92%,transparent)}',
    '.sn-tabs::-webkit-scrollbar{display:none}',
    '.sn a.sn-t{flex:none;display:flex;align-items:center;gap:6px;color:#aab2c8;text-decoration:none;font-weight:700;font-size:15px;letter-spacing:.05em;text-transform:uppercase;padding:7px 11px;border-radius:999px;white-space:nowrap}',
    '.sn a.sn-t:hover{color:#fff;background:rgba(255,255,255,.06)}',
    '.sn a.sn-t[aria-current]{color:#0c0d1c;background:#ff8a3d}',
    '.sn a.sn-t .sn-e{font-size:14px;line-height:1}',
    '.sn-r2{display:flex;gap:4px;overflow-x:auto;scrollbar-width:none;padding:0 0 8px}',
    '.sn-r2::-webkit-scrollbar{display:none}',
    '.sn a.sn-s{flex:none;color:#cfd5e6;text-decoration:none;font-weight:700;font-size:14px;letter-spacing:.05em;text-transform:uppercase;padding:5px 12px;border-radius:8px;border:1px solid rgba(255,255,255,.12);white-space:nowrap}',
    '.sn a.sn-s:hover{border-color:#ff8a3d;color:#fff}',
    '.sn a.sn-s[aria-current="page"]{border-color:#ff8a3d;color:#ff8a3d;background:rgba(255,138,61,.12)}',
    '.sn a:focus-visible{outline:2px solid #ff8a3d;outline-offset:2px}',
    '@media (max-width:520px){.sn-brand img{height:30px}.sn-brand{padding-right:8px}.sn a.sn-t{padding:7px 9px;font-size:14px}}',
    '@media print{.sn{display:none}}',
    /* Folded footers */
    'details.sn-how{border:1px solid color-mix(in srgb,currentColor 18%,transparent);border-radius:12px;padding:0 14px;margin:0}',
    'details.sn-how>summary{cursor:pointer;list-style:none;padding:11px 0;font-weight:700;display:flex;align-items:center;gap:8px}',
    'details.sn-how>summary::-webkit-details-marker{display:none}',
    'details.sn-how>summary::before{content:"";width:7px;height:7px;border-right:2px solid currentColor;border-bottom:2px solid currentColor;transform:rotate(-45deg);transition:transform .15s;margin-right:2px}',
    'details.sn-how[open]>summary::before{transform:rotate(45deg)}',
    'details.sn-how>.sn-how-b{display:flex;flex-direction:column;gap:8px;padding:0 0 12px}'
  ].join('\n');
  var st = document.createElement('style'); st.id = 'sn-style'; st.textContent = css;
  (document.head || document.documentElement).appendChild(st);

  function a(cls, href, html, current, ext) {
    var el = document.createElement('a'); el.className = cls; el.href = href; el.innerHTML = html;
    if (current) el.setAttribute('aria-current', 'page');
    if (ext) { el.target = '_blank'; el.rel = 'noopener'; }
    return el;
  }
  function esc(s) { return String(s).replace(/[&<>"]/g, function (c) { return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]; }); }

  var nav = document.createElement('nav'); nav.className = 'sn'; nav.setAttribute('aria-label', 'Site');
  var inn = document.createElement('div'); inn.className = 'sn-in'; nav.appendChild(inn);
  var r1 = document.createElement('div'); r1.className = 'sn-r1'; inn.appendChild(r1);
  var snBase = (document.currentScript && document.currentScript.src || '').replace(/site-nav\.js[^/]*$/, '');
  var brand = a('sn-brand', 'index.html', '<img src="' + snBase + 'aatrain-sports-logo.png" alt="AAtrain Sports" width="110" height="36">', isHome);
  brand.title = 'Home';
  r1.appendChild(brand);
  var tabs = document.createElement('div'); tabs.className = 'sn-tabs'; r1.appendChild(tabs);
  SITE.forEach(function (s) {
    var first = s.pages[0];
    var t = a('sn-t', first.href, '<span class="sn-e" aria-hidden="true">' + s.icon + '</span>' + esc(s.label), false, first.ext && s.pages.length === 1);
    if (s === cur) t.setAttribute('aria-current', 'true');
    tabs.appendChild(t);
  });
  if (cur && cur.pages.length > 1) {
    var r2 = document.createElement('div'); r2.className = 'sn-r2'; inn.appendChild(r2);
    cur.pages.forEach(function (p) { r2.appendChild(a('sn-s', p.href, esc(p.label), p === curPage, p.ext)); });
  }

  function mount() {
    // Old per-page menus are replaced by this one.
    var old = document.querySelectorAll('nav.switch'); for (var i = 0; i < old.length; i++) old[i].remove();
    if (!nav.isConnected) document.body.insertBefore(nav, document.body.firstChild);
    // Pages with padding on <body> (the sims, the edge sheet): let the menu run edge to edge.
    var bs = getComputedStyle(document.body);
    var px = function (k) { return parseFloat(bs['padding' + k]) + parseFloat(bs['margin' + k]) || 0; };
    nav.style.marginTop = -px('Top') + 'px'; nav.style.marginLeft = -px('Left') + 'px'; nav.style.marginRight = -px('Right') + 'px';
    if (parseFloat(bs.paddingTop) > 0) nav.style.marginBottom = bs.paddingTop;
    var tcur = tabs.querySelector('[aria-current]'); if (tcur && tcur.scrollIntoView) { tabs.scrollLeft = Math.max(0, tcur.offsetLeft - 60); }
  }
  if (document.body) mount(); else document.addEventListener('DOMContentLoaded', mount);

  // Hide on scroll down, show on scroll up.
  var lastY = window.scrollY, ticking = false;
  window.addEventListener('scroll', function () {
    if (ticking) return; ticking = true;
    requestAnimationFrame(function () {
      var y = window.scrollY, dy = y - lastY;
      if (y < 80 || dy < -6) nav.classList.remove('sn-hide');
      else if (dy > 6) nav.classList.add('sn-hide');
      lastY = y; ticking = false;
    });
  }, { passive: true });
  nav.addEventListener('focusin', function () { nav.classList.remove('sn-hide'); });

  // Fold long footers: everything but the last line (the disclaimer) goes in "How this page works".
  function foldFooter() {
    var f = document.querySelector('footer');
    if (!f || f.querySelector('details.sn-how')) return;
    var items = Array.prototype.filter.call(f.children, function (c) { return c.tagName === 'SPAN' || c.tagName === 'P'; });
    if (items.length < 3) return;
    var keep = items[items.length - 1];
    var d = document.createElement('details'); d.className = 'sn-how';
    d.innerHTML = '<summary>How this page works</summary>';
    var b = document.createElement('div'); b.className = 'sn-how-b'; d.appendChild(b);
    f.insertBefore(d, items[0]);
    items.slice(0, -1).forEach(function (c) { b.appendChild(c); });
    f.appendChild(keep);
  }
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', foldFooter); else foldFooter();
})();
