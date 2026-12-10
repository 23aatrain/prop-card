// "Blog it" button on every bet on AAtrain's bet cards (Aidan, Dec 9 2026: "Any time I add a bet to my card can you add a
// blog button that triggers a blog"). Tapping it saves a small request file in this repo (blog-requests/), and the AI writers'
// scheduled run on the public site (23aatrain/aatrain-public) writes a deep-dive post on that bet by the sport's writer.
// Saved with the same GitHub token NFL Team Grades uses (kept only in this browser); with no token, GitHub's pre-filled
// "new file" page opens instead (tap Commit there). Once the post is up, the button turns into a "Read the post" link.
// Only on the private prop-card site: the public copy never shows it.
// Dec 9 2026 (Aidan: "AI drafts, I edit"): the AI now saves a DRAFT (blog-drafts/ in this repo) instead of publishing; the button
// then links to blog-editor.html, where Aidan edits and publishes it.
(function () {
  if (/aatrain-public|workers\.dev/.test(location.href)) return;
  const PAGE = (location.pathname.split('/').pop() || '').replace(/\.html$/, '');
  const SPORT = { nfl: 'nfl', cfb: 'ncaaf', cbb: 'ncaab', ufc: 'ufc' }[PAGE];
  if (!SPORT) return;
  const WRITER = { nfl: 'Vic Vector', ncaaf: 'Penny Pocket', ncaab: 'Tempo Tess', ufc: 'Rex Rounds' }[SPORT];
  const GH_REPO = '23aatrain/prop-card', TOK_KEY = 'nflgrades.ghToken', SENT_KEY = 'blogit.sent';
  const INDEX = 'https://raw.githubusercontent.com/23aatrain/aatrain-public/main/blog/index.json';
  const SITE = 'https://aatrainsports.aatrain.workers.dev/';
  const get = (k, d) => { try { return JSON.parse(localStorage.getItem(k)) ?? d; } catch (e) { return d; } };
  const set = (k, v) => { try { localStorage.setItem(k, JSON.stringify(v)); } catch (e) {} };
  const tok = () => { try { return localStorage.getItem(TOK_KEY) || ''; } catch (e) { return ''; } };
  const txt = el => el ? el.textContent.replace(/\s+/g, ' ').trim() : '';
  const POSTS = {};   // request id -> post slug
  const DRAFTS = {};  // request id -> draft slug (draft or ready, not yet published)
  const DIDX = 'https://raw.githubusercontent.com/' + GH_REPO + '/main/blog-drafts/index.json';

  const css = document.createElement('style');
  css.textContent = '.blogit{grid-column:1/-1;display:flex;gap:8px;align-items:center;flex-wrap:wrap;margin-top:4px;font-size:12.5px}' +
    '.blogit button,.blogit a{font:inherit;font-weight:600;border:1px solid var(--line,#333);background:transparent;color:var(--accent,#6cf);border-radius:999px;padding:4px 11px;cursor:pointer;text-decoration:none}' +
    '.blogit button:disabled{opacity:.6;cursor:default}.blogit span{color:var(--muted,#999)}' +
    '.blogit-game{margin:2px 0 -6px;padding:8px 12px;border:1px dashed var(--line,#333);border-radius:12px;font-size:13px}.blogit-game b{margin-right:4px}';
  document.head.appendChild(css);

  function info(slip) {
    const odds = txt(slip.querySelector('.price .odds')), book = txt(slip.querySelector('.price small:not(.pct):not(.worst):not(.units)'));
    const player = txt(slip.querySelector('.player .nm')), bet = txt(slip.querySelector('.bet'));
    const legs = [...slip.querySelectorAll('.plegs .plt, .plegs .pleg, .plegs > div')].map(txt).filter(Boolean);
    const key = [SPORT, player, bet, odds, book, legs.join(';')].join('|').toLowerCase();
    let h = 0; for (const c of key) h = (h * 31 + c.charCodeAt(0)) | 0;
    return { key, id: SPORT + '-' + (h >>> 0).toString(36), sport: SPORT, page: PAGE + '.html', player, bet, odds, book,
      size: [...slip.querySelectorAll('.price small')].map(txt).filter(t => /u\b|unit/.test(t)).join(' '),
      game: txt(slip.querySelector('.game')), legs: [...new Set(legs)],
      status: slip.classList.contains('win') || slip.classList.contains('loss') || /\b(win|loss|push|won|lost)\b/i.test(txt(slip.querySelector('.res'))) ? 'graded' : 'open',
      result: txt(slip.querySelector('.res')), why: txt(slip.querySelector('.whymore')).replace(/^Why this bet\s*/, '') };
  }

  async function send(slip, box) {
    const b = info(slip), btn = box.querySelector('button'), msg = box.querySelector('span');
    const req = Object.assign({ requested_at: new Date().toISOString() }, b); delete req.key;
    const path = `blog-requests/${new Date().toISOString().slice(0, 10)}-${b.id}.json`, body = JSON.stringify(req, null, 1) + '\n';
    const t = tok();
    if (!t) {
      window.open(`https://github.com/${GH_REPO}/new/main?filename=${encodeURIComponent(path)}&value=${encodeURIComponent(body)}`, '_blank', 'noopener');
      msg.textContent = 'GitHub opened in a new tab: tap Commit changes there and ' + WRITER + '’s draft lands in the Blog editor within the hour (checks hourly, 10 AM–midnight ET). (To skip that step, save a GitHub token on NFL Team Grades › Injuries › setup.)';
      mark(b.id); return;
    }
    btn.disabled = true; btn.textContent = 'Sending…';
    try {
      const r = await fetch(`https://api.github.com/repos/${GH_REPO}/contents/${path}`, { method: 'PUT',
        headers: { Authorization: 'Bearer ' + t, Accept: 'application/vnd.github+json', 'Content-Type': 'application/json' },
        body: JSON.stringify({ message: `Blog request: ${b.player ? b.player + ' ' : ''}${b.bet} ${b.odds}`.trim(), content: btoa(unescape(encodeURIComponent(body))), branch: 'main' }) });
      if (!r.ok && r.status !== 422) throw new Error(r.status === 401 ? 'GitHub didn’t accept the saved token' : 'GitHub error ' + r.status);
      mark(b.id); draw(slip, box);
    } catch (e) { btn.disabled = false; btn.textContent = '📝 Blog it'; msg.textContent = 'Not sent: ' + e.message + '.'; }
  }
  function mark(id) { const s = get(SENT_KEY, {}); s[id] = Date.now(); set(SENT_KEY, s); }

  function draw(slip, box) {
    const b = info(slip), sent = get(SENT_KEY, {})[b.id], slug = POSTS[b.id], dslug = DRAFTS[b.id];
    box.dataset.id = b.id; box.textContent = '';
    if (dslug && !slug) {
      const a = document.createElement('a'); a.href = 'blog-editor.html?d=' + encodeURIComponent(dslug);
      a.textContent = '✏️ Edit ' + WRITER.split(' ')[0] + '’s draft'; box.append(a);
      const m = document.createElement('span'); m.textContent = 'Not on the blog until you publish it.'; box.append(m); return;
    }
    if (slug) {
      const a = document.createElement('a'); a.href = SITE + 'blog.html?p=' + encodeURIComponent(slug); a.target = '_blank'; a.rel = 'noopener';
      a.textContent = '📝 Read ' + WRITER.split(' ')[0] + '’s post'; box.append(a);
      const again = document.createElement('button'); again.type = 'button'; again.textContent = 'Blog it again'; again.onclick = () => send(slip, box); box.append(again);
      box.append(document.createElement('span')); return;
    }
    const btn = document.createElement('button'); btn.type = 'button';
    btn.textContent = sent ? '📝 Blog requested' : '📝 Blog it'; btn.disabled = !!sent;
    btn.title = 'Have ' + WRITER + ' (AI writer) draft a deep dive on this bet for you to edit and publish';
    btn.onclick = e => { e.stopPropagation(); send(slip, box); };
    const msg = document.createElement('span');
    if (sent) msg.textContent = WRITER + '’s draft lands in the Blog editor within the hour (checks hourly, 10 AM–midnight ET).';
    box.append(btn, msg);
  }

  // ---- Game posts (Aidan, Dec 10 2026: "add a blog it button for games that updates when I add player props"). One button per game
  // on the card. The request carries every bet he has on that game; the hourly Blog it run writes one game post by the sport's
  // writer and, until kickoff, rewrites that same post whenever the bets on that game change (added or removed), reading the
  // sport's bet feed. The request id is fixed per game, so the post keeps its link.
  const gname = slip => txt(slip.querySelector('.game > span')) || txt(slip.querySelector('.game')).replace(/\s*(Not started|Final|Live).*$/i, '');
  const gdate = slip => (String(slip.dataset.k || '').match(/^\d{4}-\d{2}-\d{2}/) || [new Date().toLocaleDateString('en-CA', { timeZone: 'America/New_York' })])[0];
  function gid(name, date) { const k = [SPORT, 'game', name, date].join('|').toLowerCase(); let h = 0; for (const c of k) h = (h * 31 + c.charCodeAt(0)) | 0; return SPORT + '-g-' + (h >>> 0).toString(36); }
  async function sendGame(name, date, slips, box) {
    const id = gid(name, date), bets = slips.map(info).map(b => { const x = Object.assign({}, b); delete x.key; return x; });
    const req = { requested_at: new Date().toISOString(), id, kind: 'game', sport: SPORT, page: PAGE + '.html', game: name, date,
      kickoff: txt(slips[0].querySelector('.game .clock')), bets, bet: `${name}: ${bets.length} bet${bets.length > 1 ? 's' : ''}`, player: '', odds: '', book: '', legs: [], why: '' };
    const path = `blog-requests/${date}-${id}.json`, body = JSON.stringify(req, null, 1) + '\n', t = tok(), btn = box.querySelector('button'), msg = box.querySelector('span');
    if (!t) {
      window.open(`https://github.com/${GH_REPO}/new/main?filename=${encodeURIComponent(path)}&value=${encodeURIComponent(body)}`, '_blank', 'noopener');
      msg.textContent = 'GitHub opened in a new tab: tap Commit changes there.'; mark(id); return;
    }
    if (btn) { btn.disabled = true; btn.textContent = 'Sending…'; }
    try {
      const r = await fetch(`https://api.github.com/repos/${GH_REPO}/contents/${path}`, { method: 'PUT',
        headers: { Authorization: 'Bearer ' + t, Accept: 'application/vnd.github+json', 'Content-Type': 'application/json' },
        body: JSON.stringify({ message: `Blog request: ${name} game post (${bets.length} bets)`, content: btoa(unescape(encodeURIComponent(body))), branch: 'main' }) });
      if (!r.ok && r.status !== 422) throw new Error(r.status === 401 ? 'GitHub didn’t accept the saved token' : 'GitHub error ' + r.status);
      mark(id); box.dataset.sig = ''; decorate();
    } catch (e) { if (btn) { btn.disabled = false; btn.textContent = '📝 Blog this game'; } msg.textContent = 'Not sent: ' + e.message + '.'; }
  }
  function decorateGames() {
    const byG = new Map();
    document.querySelectorAll('article.slip').forEach(slip => { const n = gname(slip); if (!n) return; const k = n + '|' + gdate(slip); if (!byG.has(k)) byG.set(k, []); byG.get(k).push(slip); });
    const keep = new Set();
    for (const [k, slips] of byG) {
      const [name, date] = k.split('|'), id = gid(name, date), first = slips[0]; keep.add(id);
      const sent = get(SENT_KEY, {})[id], slug = POSTS[id], sig = [id, slips.length, !!sent, slug || ''].join('|');
      let box = first.previousElementSibling && first.previousElementSibling.classList.contains('blogit-game') && first.previousElementSibling.dataset.id === id ? first.previousElementSibling : null;
      if (box && box.dataset.sig === sig) continue;
      if (!box) { document.querySelectorAll(`.blogit-game[data-id="${id}"]`).forEach(x => x.remove()); box = document.createElement('div'); box.className = 'blogit blogit-game'; box.dataset.id = id; first.before(box); }
      box.dataset.sig = sig; box.textContent = '';
      const n = slips.length, lbl = document.createElement('b'); lbl.textContent = `${name} · ${n} bet${n > 1 ? 's' : ''}`; box.append(lbl);
      const msg = document.createElement('span');
      if (slug) {
        const a = document.createElement('a'); a.href = SITE + 'blog.html?p=' + encodeURIComponent(slug); a.target = '_blank'; a.rel = 'noopener';
        a.textContent = '📝 Read ' + WRITER.split(' ')[0] + '’s game post'; box.append(a);
        msg.textContent = 'Bets you add or remove on this game update the post until kickoff (hourly, 10 AM–midnight ET).';
      } else {
        const btn = document.createElement('button'); btn.type = 'button'; btn.textContent = sent ? '📝 Game post requested' : '📝 Blog this game'; btn.disabled = !!sent;
        btn.title = 'Have ' + WRITER + ' (AI writer) write one post on all your bets in this game; it updates as you add bets';
        btn.onclick = e => { e.stopPropagation(); sendGame(name, date, slips, box); }; box.append(btn);
        msg.textContent = sent ? WRITER + '’s game post goes up within the hour, then updates as you add or remove bets on this game until kickoff.' : 'One post on every bet you have on this game; it updates as you add props.';
      }
      box.append(msg);
    }
    document.querySelectorAll('.blogit-game').forEach(x => { if (!keep.has(x.dataset.id)) x.remove(); });
  }

  function decorate() {
    decorateGames();
    document.querySelectorAll('article.slip').forEach(slip => {
      let box = slip.querySelector(':scope > .blogit');
      const id = info(slip).id;
      if (box && box.dataset.id === id && !((POSTS[id] || DRAFTS[id]) && !box.querySelector('a'))) return;
      if (!box) { box = document.createElement('div'); box.className = 'blogit'; box.addEventListener('click', e => e.stopPropagation()); slip.append(box); }
      draw(slip, box);
    });
  }
  async function loadPosts() {
    try {
      const j = await (await fetch(INDEX + '?t=' + Math.floor(Date.now() / 300000), { cache: 'no-store' })).json();
      (j.posts || []).forEach(p => (p.requests || (p.request ? [p.request] : [])).forEach(id => { if (!POSTS[id]) POSTS[id] = p.slug; }));
      try {
        const d = await (await fetch(DIDX + '?t=' + Math.floor(Date.now() / 300000), { cache: 'no-store' })).json();
        (d.drafts || []).filter(x => x.status === 'draft' || x.status === 'ready').forEach(x => (x.requests || []).forEach(id => { if (!DRAFTS[id]) DRAFTS[id] = x.slug; }));
      } catch (e) {}
      decorate();
    } catch (e) {}
  }
  let t = 0;
  new MutationObserver(() => { clearTimeout(t); t = setTimeout(decorate, 150); }).observe(document.body, { childList: true, subtree: true });
  decorate(); loadPosts(); setInterval(loadPosts, 300000);
})();
