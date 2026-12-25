/* Shared site menu for every prop-card page (Dec 1 2026).
   Include right after <body>:  <script src="site-nav.js"></script>
   - Row 1: Home + one tab per sport (one line, scrolls sideways on a phone).
   - Row 2: the pages inside the current sport (bet card, grades, sim...).
   - Hides while you scroll down, comes back when you scroll up.
   - Folds each page's long footer into "How this page works" (the last line, the disclaimer, stays visible).
   - Folds long explanation notes into an "i How this works" button that opens the text in a pop-out (Dec 4 2026).
   - Remembers the last page you opened so Home can offer "Pick up where you left off".
   To add a page: add it to SITE below. Nothing else needs to change. (menu: false = listed on Home, no button in this menu.) */
(function () {
  // Shown inside another page (e.g. the Edge Sheet tab on ufc.html): no second menu.
  try { if (window.self !== window.top) return; } catch (e) { return; }
  var SITE = [
    { id: 'nfl', label: 'NFL', icon: '\ud83c\udfc8', pages: [
      { href: 'nfl.html', label: 'Bet card', desc: 'Live player props, pre-game board and past weeks' },
      { href: 'nfl-grades.html', label: 'Team grades', desc: 'Model grades, spreads and injuries' },
      { href: 'nfl-sim.html', label: 'Playoff sim', desc: 'Playoff odds from the model' },
      { href: 'nfl-grades.html#week', label: 'This week', desc: "This week's spreads and over/unders, with line movement" },
      { href: 'nfl-history.html', label: 'Bet history', desc: 'Your graded NFL bets by week' },
      { href: 'draft.html', label: 'Mock draft', desc: 'Our 2027 first-round mock with write-ups, updated weekly' } ] },
    { id: 'cfb', label: 'College FB', icon: '\ud83c\udfdf\ufe0f', pages: [
      { href: 'cfb.html', label: 'Bet card', desc: "This week's CFB bets, live" },
      { href: 'cfb-grades.html', label: 'Team grades', desc: 'All FBS teams graded 1-100' },
      { href: 'cfp-sim.html', label: 'CFP sim', desc: 'Playoff bracket odds' },
      { href: 'cfb-week.html', label: 'This week', desc: "This week's spreads and over/unders" },
      { href: 'cfb-history.html', label: 'Bet history', desc: 'Your graded CFB bets by week' } ] },
    { id: 'cbb', label: 'College BB', icon: '\ud83c\udfc0', pages: [
      { href: 'cbb.html', label: 'Bet card', desc: 'Live CBB bets' },
      { href: 'cbb-bets.html', label: 'Potential bets', desc: 'Future edges, totals and injury plays' },
      { href: 'cbb-grades.html', label: 'Team grades', desc: 'Upcoming games, all D1 grades and team profiles' },
      { href: 'cbb-players.html', label: 'Player grades', desc: 'Every D1 player ranked at his position' },
      { href: 'cbb-bracket.html', label: 'Bracketology', desc: "The model's projected NCAA tournament field, updated every morning" },
      { href: 'cbb-history.html', label: 'Bet history', desc: 'Your graded CBB bets by day' } ] },
    { id: 'wcbb', label: 'Women\'s BB', icon: '\ud83c\udfc0', pages: [
      { href: 'wcbb-bets.html', label: 'Potential bets', desc: 'Over/unders on paper: model vs opening totals' },
      { href: 'wcbb-grades.html', label: 'Team grades', desc: 'All D1 women\'s teams graded, with team profiles' },
      { href: 'wcbb-players.html', label: 'Player grades', desc: 'Every D1 player ranked at her position' } ] },
    { id: 'nba', label: 'NBA', icon: '\u26f9\ufe0f', pages: [
      { href: 'nba-bets.html', label: 'Potential bets', desc: 'Upcoming games with model lines, backtest and how it works' },
      { href: 'nba-grades.html', label: 'Team grades', desc: 'Model grades, upcoming games and team profiles' },
      { href: 'nba-players.html', label: 'Player grades', desc: 'Every rotation player ranked at his position' },
      { href: 'nba-sim.html', label: 'Playoff sim', desc: 'Seeds, play-in and title odds from the model' },
      { href: 'nba-props.html', label: 'Props (paper)', desc: 'Action Network and SportsLine props checked by the model at live prices; paper test, no bets' } ] },
    { id: 'nhl', label: 'NHL', icon: '\ud83c\udfd2', pages: [
      { href: 'nhl-bets.html', label: 'Potential bets', desc: 'Upcoming games with model lines, backtest and how it works' },
      { href: 'nhl-grades.html', label: 'Team grades', desc: 'Model grades, goalies, upcoming games and team profiles' },
      { href: 'nhl-players.html', label: 'Player grades', desc: 'Skaters and goalies ranked at their position' },
      { href: 'nhl-sim.html', label: 'Playoff sim', desc: 'Division seeds, wild cards and Cup odds from the model' } ] },
    { id: 'ufc', label: 'UFC', icon: '\ud83e\udd4a', pages: [
      { href: 'ufc.html', label: 'Bet card', desc: 'Fight-night bets, live' },
      { href: 'ufc.html#edge', label: 'Edge sheet', desc: 'Octagon Edge: backtested angles' } ] },
    { id: 'golf', label: 'Golf', icon: '\u26f3', pages: [
      { href: 'golf-live.html', label: 'Live tracker', desc: 'Live hole scoring and follow a group' } ] },
    { id: 'tools', label: 'Tools', icon: '\ud83d\udee0\ufe0f', pages: [
      { href: 'lines.html', label: 'Line shop', desc: 'Best price across your books, Novig and Kalshi' },
      { href: 'arb.html', label: 'Arb finder', desc: 'Two-book pairs that profit either way, after fees' },
      { href: 'maker.html', label: 'Maker lab', desc: 'Is posting your own price on Novig profitable?' },
      { href: 'blog-editor.html', label: 'Blog editor', desc: 'Edit the AI drafts and publish to the blog' } ] },
    { id: 'games', label: 'Games', icon: '\ud83c\udfae', pages: [
      { href: 'games.html', label: "Atrain's Games", desc: "You're the Ref and Call the Play" },
      { href: 'games.html#history/', label: 'Past games', menu: false, desc: "Play any earlier day of You're the Ref or Call the Play" } ] }
  ];
  // Skeptic check: a paper test, so it's listed on the main site only, never on the public or one-book copies (they copy this file).
  if (location.pathname.indexOf('/prop-card/') === 0) SITE.forEach(function (s) { if (s.id === 'tools') s.pages.splice(3, 0,
    { href: 'skeptic.html', label: 'Skeptic check', desc: 'Paper test: argues against every bet, then checks if the ones it flags do worse' }); });
  window.PROP_SITE = SITE;
  // Inside a frame (the Edge Sheet shown in ufc.html's Edge sheet tab): the parent page already has the menu.
  var framed = false; try { framed = window.self !== window.top; } catch (e) { framed = true; }
  if (framed) return;

  var file = (location.pathname.split('/').pop() || 'index.html').toLowerCase();
  if (file.indexOf('.') < 0) file = 'index.html';
  var cur = null, curPage = null;
  // A page can hold more than one menu entry by hash (ufc.html = Bet card, ufc.html#edge = Edge sheet).
  SITE.forEach(function (s) { s.pages.forEach(function (p) {
    var ph = p.href.toLowerCase().split('#'), hash = ph[1] ? '#' + ph[1] : '';
    if (ph[0] !== file) return;
    if (!curPage || hash === location.hash.toLowerCase()) { cur = s; curPage = p; }
  }); });
  var isHome = file === 'index.html';

  // Remember the last page opened (for Home's "Pick up where you left off").
  if (curPage) { try { localStorage.setItem('propcard:last', JSON.stringify({ href: curPage.href, label: cur.label + ' \u00b7 ' + curPage.label, t: Date.now() })); } catch (e) {} }

  var css = [
    '.sn{position:sticky;top:0;z-index:1000;background:rgba(10,11,24,.92);-webkit-backdrop-filter:blur(10px);backdrop-filter:blur(10px);border-bottom:1px solid rgba(255,255,255,.08);font-family:"Barlow Condensed","Arial Narrow",system-ui,-apple-system,"Segoe UI",sans-serif;transition:transform .22s ease;color:#f4f6fb}',
    '.sn.sn-hide{transform:translateY(-100%)}',
    '.sn *{box-sizing:border-box}',
    '.sn-in{max-width:1440px;margin:0 auto;padding:0 max(14px,env(safe-area-inset-right,0px)) 0 max(14px,env(safe-area-inset-left,0px))}',
    '.sn-r1{display:flex;align-items:center;gap:6px;min-height:48px}',
    '.sn-brand{flex:none;display:flex;align-items:center;gap:8px;color:#fff;text-decoration:none;font-weight:700;font-size:19px;letter-spacing:.06em;text-transform:uppercase;padding:6px 10px 6px 4px;margin-right:4px;border-right:1px solid rgba(255,255,255,.12)}',
    '.sn-brand img{display:block;height:34px;width:auto;background:#000;border-radius:7px;padding:0;border:1px solid rgba(255,255,255,.14)}',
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
    // Desktop: every sport tab shows (wraps to a second line if needed) instead of a sideways scroll with no scrollbar, which hid Games (Dec 18 2026)
    '@media (min-width:821px){.sn-tabs{flex-wrap:wrap;overflow:visible;mask-image:none;-webkit-mask-image:none;padding:4px 0}}',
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
  var brand = a('sn-brand', 'index.html', '<img src="' + snBase + 'aatrain-sports-logo.svg" alt="AAtrain Sports" width="110" height="36">', isHome);
  brand.title = 'Home';
  r1.appendChild(brand);
  var tabs = document.createElement('div'); tabs.className = 'sn-tabs'; r1.appendChild(tabs);
  SITE.forEach(function (s) {
    var first = s.pages[0];
    var t = a('sn-t', first.href, '<span class="sn-e" aria-hidden="true">' + s.icon + '</span>' + esc(s.label), false, first.ext && s.pages.length === 1);
    if (s === cur) t.setAttribute('aria-current', 'true');
    tabs.appendChild(t);
  });
  var r2 = null;
  var row = cur ? cur.pages.filter(function (p) { return p.menu !== false; }) : [];
  if (row.length > 1) {
    r2 = document.createElement('div'); r2.className = 'sn-r2'; inn.appendChild(r2);
    row.forEach(function (p) { r2.appendChild(a('sn-s', p.href, esc(p.label), p === curPage, p.ext)); });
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
    // Scroll the current sport tab and the current page tab fully into view (phones). offsetLeft is measured from the
    // page, not the scroller, so use screen positions instead (it used to leave the current tab half cut off).
    reveal(tabs, tabs.querySelector('[aria-current]'));
    if (r2) reveal(r2, r2.querySelector('[aria-current]'));
  }
  function reveal(box, el) {
    if (!box || !el || box.scrollWidth <= box.clientWidth) return;
    var b = box.getBoundingClientRect(), e = el.getBoundingClientRect(), pad = 24;
    if (e.left < b.left + pad || e.right > b.right - pad) box.scrollLeft += (e.left - b.left) - pad;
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

/* FOLDED NOTES (Aidan, Dec 4 2026: "Is it possible to collapse text like this into a pop-out button" ... "Yes" to every page).
   Any long gray explanation (a note-style paragraph over ~230 characters: classes mut, muted, hint, sub, note, lede, cnote) is
   hidden behind a small "i How this works" button; tapping it opens the full text in a pop-out styled from the page's own colors.
   Short lines and status messages ("No bets yet...", "Loading...") stay visible. Notes a page writes or rewrites later fold as
   they appear, and the pop-out always shows the current text. Runs in framed pages too (the Edge Sheet inside ufc.html).
   Add class "no-fold" to a paragraph to keep it out. */
(function () {
  if (window.__snFold) return; window.__snFold = true;
  var MIN = 230, SEL = 'p.mut,p.muted,p.hint,p.sub,p.note,p.lede,p.cnote';
  var STATUS = /^(no |loading|nothing |none |not )/i;
  var dlg = null;
  function solid(el) {
    for (var n = el; n && n.nodeType === 1; n = n.parentElement) {
      var c = getComputedStyle(n).backgroundColor;
      if (c && c !== 'transparent' && !/rgba\([^)]*,\s*0\)$/.test(c)) return c;
    }
    return getComputedStyle(document.documentElement).backgroundColor || '#fff';
  }
  function accent() {
    var st = getComputedStyle(document.documentElement);
    var names = ['--accent', '--or', '--orange', '--brand', '--acc', '--gold', '--red'];
    for (var i = 0; i < names.length; i++) { var v = st.getPropertyValue(names[i]).trim(); if (v && !/^var\(/.test(v)) return v; }
    return '#e8590c';
  }
  function css() {
    var st = document.createElement('style');
    st.textContent = [
      '.sn-fold-btn{display:inline-flex;align-items:center;gap:6px;min-height:32px;padding:0 12px;margin:2px 0 10px;border-radius:999px;font:600 13px/1 system-ui,-apple-system,"Segoe UI",sans-serif;letter-spacing:0;text-transform:none;background:transparent;border:1px solid color-mix(in srgb,currentColor 35%,transparent);cursor:pointer;width:auto;max-width:max-content}',
      '.sn-fold-btn:hover{border-color:var(--sn-acc)}.sn-fold-btn:focus-visible{outline:2px solid var(--sn-acc);outline-offset:2px}',
      '.sn-fold-btn i{font-style:normal;display:inline-grid;place-items:center;width:17px;height:17px;border-radius:50%;background:var(--sn-acc);color:#fff;font-size:11px;font-weight:700;font-family:Georgia,serif}',
      'dialog.sn-fold-dlg{max-width:min(640px,calc(100vw - 24px));width:100%;max-height:min(80vh,720px);padding:0;border:1px solid color-mix(in srgb,currentColor 18%,transparent);border-radius:14px;box-shadow:0 20px 60px rgba(0,0,0,.4)}',
      'dialog.sn-fold-dlg::backdrop{background:rgba(5,6,12,.6)}',
      '.sn-fold-dlg header{position:sticky;top:0;display:flex;align-items:center;justify-content:space-between;gap:12px;padding:12px 16px;background:inherit;border-bottom:1px solid color-mix(in srgb,currentColor 15%,transparent)}',
      '.sn-fold-dlg header b{font-size:18px;font-weight:700;line-height:1.2}',
      '.sn-fold-dlg header button{min-height:36px;padding:0 14px;border-radius:8px;font:600 14px system-ui,-apple-system,"Segoe UI",sans-serif;background:transparent;color:inherit;border:1px solid color-mix(in srgb,currentColor 30%,transparent);cursor:pointer}',
      '.sn-fold-dlg .sn-fold-body{padding:14px 16px 18px;font-size:15px;line-height:1.55;overflow-wrap:anywhere}.sn-fold-dlg .sn-fold-body p{max-width:none;margin:0;color:inherit;font-size:inherit;opacity:1}'
    ].join('\n');
    document.head.appendChild(st);
  }
  function getDlg() {
    if (dlg) return dlg;
    dlg = document.createElement('dialog'); dlg.className = 'sn-fold-dlg'; dlg.setAttribute('aria-labelledby', 'sn-fold-title');
    dlg.innerHTML = '<header><b id="sn-fold-title"></b><button type="button" data-close>Close</button></header><div class="sn-fold-body"></div>';
    document.body.appendChild(dlg);
    dlg.addEventListener('click', function (e) { if (e.target === dlg || (e.target.closest && e.target.closest('[data-close]'))) dlg.close(); });
    return dlg;
  }
  function isH(el) { return el && /^H[1-4]$/.test(el.tagName); }
  function title(p) {
    var a = p.previousElementSibling; if (a && a.classList.contains('sn-fold-btn')) a = a.previousElementSibling;
    if (isH(a)) return a.textContent.trim();
    var box = p.closest('.card,section,article,details,.panel,.box');
    var h = box && box.querySelector('h1,h2,h3,h4');
    if (h && !h.closest('.sn')) return h.textContent.trim();
    return 'How this works';
  }
  function open(p) {
    var d = getDlg();
    d.style.background = solid(p.parentElement || document.body);
    d.style.color = getComputedStyle(document.body).color;
    d.querySelector('#sn-fold-title').textContent = title(p);
    var body = d.querySelector('.sn-fold-body'); body.innerHTML = '';
    var c = document.createElement('p'); c.innerHTML = p.innerHTML; body.appendChild(c);
    if (d.showModal) d.showModal(); else d.setAttribute('open', '');
  }
  function fold() {
    var list = document.querySelectorAll(SEL);
    for (var i = 0; i < list.length; i++) {
      var p = list[i];
      if (p.classList.contains('no-fold') || p.closest('dialog,footer,.sn,td,th,summary,button,label')) continue;
      var t = p.textContent.trim(), long = t.length > MIN && !STATUS.test(t);
      var b = p.previousElementSibling; if (!(b && b.classList.contains('sn-fold-btn'))) b = null;
      if (!long) { if (b) { b.hidden = true; p.hidden = false; } continue; }
      if (!b) {
        b = document.createElement('button'); b.type = 'button'; b.className = 'sn-fold-btn';
        b.innerHTML = '<i>i</i>How this works';
        b.addEventListener('click', (function (q) { return function () { open(q); }; })(p));
        p.parentNode.insertBefore(b, p);
      }
      b.hidden = false; b.style.color = getComputedStyle(p).color; p.hidden = true;
    }
  }
  function start() {
    css(); document.documentElement.style.setProperty('--sn-acc', accent());
    fold();
    var q = 0;
    new MutationObserver(function () { if (q) return; q = requestAnimationFrame(function () { q = 0; fold(); }); })
      .observe(document.body, { childList: true, subtree: true, characterData: true });
  }
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', start); else start();
})();

/* Dec 16 2026 (Aidan): on a phone, ESPN game links (Gamecast, Fightcenter) open that game in the ESPN app.
   - iPhone/iPad: tries the app; if the page is still showing a moment later, a small bar offers the web Gamecast.
   - Android: the browser opens the app, or the web Gamecast when the app isn't installed.
   - Computers: the plain espn.com link, unchanged.
   ESPN doesn't document this address; if it ever stops working, delete this block and the web links are back. */
(function () {
  var ua = navigator.userAgent || '';
  var android = /Android/i.test(ua);
  var ios = /iPhone|iPad|iPod/.test(ua) || (/Macintosh/.test(ua) && navigator.maxTouchPoints > 1);
  if (!android && !ios) return;
  var SPORT = { 'nfl': ['football', 'nfl'], 'college-football': ['football', 'college-football'], 'nba': ['basketball', 'nba'],
    'mens-college-basketball': ['basketball', 'mens-college-basketball'], 'nhl': ['hockey', 'nhl'], 'mma': ['mma', 'ufc'] };
  function appPath(href) {
    var m = /^https?:\/\/(?:www\.)?espn\.com\/([a-z-]+)\/[a-z]+\/_\/(?:gameId|id)\/(\d+)/i.exec(href || '');
    var s = m && SPORT[m[1].toLowerCase()];
    // "/id/" is also used by player and team pages: only Fightcenter counts there.
    if (!s || (/\/_\/id\//i.test(href) && !/\/fightcenter\//i.test(href))) return null;
    return 'x-callback-url/showGame?sportName=' + s[0] + '&leagueAbbrev=' + s[1] + '&gameId=' + m[2];
  }
  var bar = null, timer = 0;
  function clear() { clearTimeout(timer); if (bar) { bar.remove(); bar = null; } }
  function offerWeb(url) {
    clear();
    bar = document.createElement('div');
    bar.setAttribute('role', 'status');
    bar.style.cssText = 'position:fixed;left:12px;right:12px;bottom:calc(14px + env(safe-area-inset-bottom));z-index:99999;display:flex;align-items:center;justify-content:space-between;gap:12px;padding:12px 14px;border-radius:12px;background:#15181d;color:#fff;font:15px/1.3 system-ui,sans-serif;box-shadow:0 6px 24px rgba(0,0,0,.4)';
    var t = document.createElement('span'); t.textContent = "ESPN app didn't open?";
    var a = document.createElement('a'); a.textContent = 'Open on web'; a.href = url; a.target = '_blank'; a.rel = 'noopener';
    a.setAttribute('data-web', '1'); a.style.cssText = 'color:#8ec5ff;font-weight:600;padding:6px 4px;white-space:nowrap';
    a.addEventListener('click', function () { setTimeout(clear, 0); });
    bar.append(t, a); document.body.append(bar);
    timer = setTimeout(clear, 8000);
  }
  document.addEventListener('visibilitychange', function () { if (document.hidden) clear(); });   // the app opened
  document.addEventListener('click', function (e) {
    if (e.button || e.metaKey || e.ctrlKey || e.shiftKey || e.altKey) return;
    var a = e.target && e.target.closest && e.target.closest('a[href*="espn.com/"]');
    if (!a || a.hasAttribute('data-web')) return;
    var p = appPath(a.href); if (!p) return;
    e.preventDefault();
    if (android) {
      location.href = 'intent://' + p + '#Intent;scheme=sportscenter;package=com.espn.score_center;S.browser_fallback_url=' + encodeURIComponent(a.href) + ';end';
      return;
    }
    var url = a.href;
    clear();
    timer = setTimeout(function () { if (!document.hidden) offerWeb(url); }, 1500);
    location.href = 'sportscenter://' + p;
  }, true);
})();
