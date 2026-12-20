// Collapsible paper-bet sections (Aidan, Dec 20 2026: "make each paper bet type collapsable").
// Any element with data-pfold="key" becomes a section whose first h2/h3 is a tap-to-collapse header. The section's
// other children hide when it's collapsed. Each section remembers open/closed in this browser (localStorage).
// Pages that redraw a section with innerHTML keep working: the header is re-marked after every redraw.
(() => {
  const css = document.createElement('style');
  css.textContent =
    '[data-pfold]>.pf-h{cursor:pointer;user-select:none;display:flex;align-items:center;gap:8px}' +
    '[data-pfold]>.pf-h:focus-visible{outline:2px solid currentColor;outline-offset:3px;border-radius:4px}' +
    '[data-pfold]>.pf-h .pf-c{display:inline-block;flex:none;font-size:.75em;opacity:.6;transition:transform .15s}' +
    '[data-pfold].pf-shut>.pf-h .pf-c{transform:rotate(-90deg)}' +
    '[data-pfold].pf-shut>:not(.pf-h){display:none!important}' +
    '[data-pfold].pf-shut>.pf-h{margin-bottom:6px!important}' +
    '[data-pfold]>.pf-h .pf-t{margin-left:auto;font-size:12px;font-weight:500;opacity:.6}';
  document.head.appendChild(css);

  const KEY = k => 'pfold:' + location.pathname.split('/').pop() + ':' + k;
  const get = k => { try { return localStorage.getItem(KEY(k)); } catch (e) { return null; } };
  const put = (k, v) => { try { localStorage.setItem(KEY(k), v); } catch (e) {} };

  function mark(sec) {
    const h = [...sec.children].find(c => /^H[23]$/.test(c.tagName));
    if (!h || h.classList.contains('pf-h')) { sync(sec); return; }
    h.classList.add('pf-h');
    h.setAttribute('role', 'button');
    h.tabIndex = 0;
    const c = document.createElement('span'); c.className = 'pf-c'; c.textContent = '\u25BC'; c.setAttribute('aria-hidden', 'true');
    const t = document.createElement('span'); t.className = 'pf-t';
    h.prepend(c); h.append(t);
    sync(sec);
  }
  function sync(sec) {
    const shut = sec.classList.contains('pf-shut'), h = sec.querySelector(':scope>.pf-h');
    if (!h) return;
    h.setAttribute('aria-expanded', String(!shut));
    const t = h.querySelector('.pf-t'); if (t) t.textContent = shut ? 'Show' : 'Hide';
  }
  function toggle(sec) {
    const shut = !sec.classList.contains('pf-shut');
    sec.classList.toggle('pf-shut', shut);
    put(sec.dataset.pfold, shut ? '0' : '1');
    sync(sec);
  }
  function init(sec) {
    if (sec.__pf) return; sec.__pf = 1;
    if (get(sec.dataset.pfold) === '0') sec.classList.add('pf-shut');
    sec.addEventListener('click', e => { const h = e.target.closest('.pf-h'); if (h && h.parentElement === sec && !e.target.closest('a,button')) toggle(sec); });
    sec.addEventListener('keydown', e => { if ((e.key === 'Enter' || e.key === ' ') && e.target.classList.contains('pf-h') && e.target.parentElement === sec) { e.preventDefault(); toggle(sec); } });
    new MutationObserver(() => mark(sec)).observe(sec, { childList: true });
    mark(sec);
  }
  const run = () => document.querySelectorAll('[data-pfold]').forEach(init);
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', run); else run();
  // Sections a script adds later (e.g. nba-v2.js builds its template after load).
  let q = 0; new MutationObserver(() => { if (!q) q = requestAnimationFrame(() => { q = 0; run(); }); }).observe(document.documentElement, { childList: true, subtree: true });
})();
