// Units only (Aidan, Nov 25 2026): bet pages never show how much a bet is in dollars, only units.
// Any "$12.34" in the page's text (bet notes, "Why this bet", grades) is shown as units instead.
// The page's unit size comes from this script tag's data-unit (dollars per unit), or window.BET_UNIT if the page sets it.
// One-tap device connect (Aidan, Nov 29 2026): opening any bet page with #connect=<code> saves the sheet web app URL and key
// on this device (the same keys the Line Shop's "Sheet connection" uses), then clears the code from the address bar.
(function connect(first) {
  if (first !== false) window.addEventListener('hashchange', () => connect(false));
  const m = /^#connect=([A-Za-z0-9_-]+)$/.exec(location.hash || ''); if (!m) return;
  try {
    const j = JSON.parse(atob(m[1].replace(/-/g, '+').replace(/_/g, '/')));
    if (/^https:\/\/script\.google\.com\//.test(j.u) && j.k) {
      localStorage.setItem('lineshop.cfbUrl', JSON.stringify(j.u)); localStorage.setItem('lineshop.cfbKey', JSON.stringify(j.k));
      const toast = () => { const t = document.createElement('div'); t.textContent = 'This device is connected: bets you add here are logged to your sheet and get Discord alerts.';
        t.style.cssText = 'position:fixed;left:12px;right:12px;bottom:16px;z-index:99;padding:12px 16px;border-radius:12px;background:#15803d;color:#fff;font:600 15px system-ui,sans-serif;box-shadow:0 6px 20px rgba(0,0,0,.35)';
        document.body.append(t); setTimeout(() => t.remove(), 6000); };
      if (document.body) toast(); else window.addEventListener('DOMContentLoaded', toast);
    }
  } catch (e) {}
  history.replaceState(null, '', location.pathname + location.search);
})();
(function () {
  const tag = document.currentScript, base = +(tag && tag.dataset.unit) || 100;
  const unit = () => +window.BET_UNIT || base;
  const RX = /([+\-−]?)\$\s?(\d{1,3}(?:,\d{3})+(?:\.\d+)?|\d+(?:\.\d+)?)(\s?[kK]\b)?/g;
  const conv = s => s.replace(RX, (m, sg, n, k) => {
    const v = parseFloat(n.replace(/,/g, '')) * (k ? 1000 : 1) / unit();
    return sg + (Math.round(v * 100 + 1e-9) / 100).toFixed(2) + 'u';
  }).replace(/\b(\d+(?:\.\d+)?u) (?:a|per) unit\b/gi, '').replace(/\b1 unit = 1\.00u\.?\s*/gi, '').replace(/\s*\(\s*\)/g, '').replace(/ {2,}/g, ' ');
  const SKIP = new Set(['SCRIPT', 'STYLE', 'TEXTAREA', 'INPUT', 'NOSCRIPT']);
  function walk(root) {
    if (!root) return;
    if (root.nodeType === 3) { if (root.nodeValue.includes('$')) { const p = root.parentElement; if (p && !SKIP.has(p.tagName) && !p.closest('[data-keep-dollars]')) { const v = conv(root.nodeValue); if (v !== root.nodeValue) root.nodeValue = v; } } return; }
    if (root.nodeType !== 1 && root.nodeType !== 9 && root.nodeType !== 11) return;
    if (root.nodeType === 1 && (SKIP.has(root.tagName) || root.hasAttribute('data-keep-dollars'))) return;
    const tw = document.createTreeWalker(root, NodeFilter.SHOW_TEXT);
    const list = []; while (tw.nextNode()) if (tw.currentNode.nodeValue.includes('$')) list.push(tw.currentNode);
    list.forEach(walk);
  }
  window.toUnits = conv;
  const start = () => {
    walk(document.body);
    new MutationObserver(ms => { for (const m of ms) { if (m.type === 'characterData') walk(m.target); else m.addedNodes.forEach(walk); } })
      .observe(document.body, { childList: true, subtree: true, characterData: true });
  };
  if (document.body) start(); else document.addEventListener('DOMContentLoaded', start);
})();
