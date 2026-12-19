// applinks.js (Dec 17 2026, Aidan: "links aren't going to mobile"): on a phone, YouTube TV, ESPN app and
// Gamecast links open the YouTube TV / ESPN apps instead of the website. If the app doesn't open within
// ~1.5s, the normal web link opens instead. Desktop is unchanged. Works on links added after page load too.
(function () {
  var ua = navigator.userAgent || '';
  var isIOS = /iPhone|iPad|iPod/.test(ua) || (navigator.platform === 'MacIntel' && navigator.maxTouchPoints > 1);
  var isAndroid = /Android/.test(ua);
  if (!isIOS && !isAndroid) return;

  var ESPN_PKG = 'com.espn.score_center', YTV_PKG = 'com.google.android.apps.youtube.unplugged';
  var LEAGUES = { 'mens-college-basketball': 'basketball', 'womens-college-basketball': 'basketball', nba: 'basketball',
    wnba: 'basketball', nfl: 'football', 'college-football': 'football', nhl: 'hockey', mlb: 'baseball' };

  function appFor(url) {
    var u; try { u = new URL(url); } catch (e) { return null; }
    var host = u.hostname.replace(/^www\./, '');
    if (host === 'tv.youtube.com') {
      var m = u.pathname.match(/^\/watch\/([\w-]+)/);
      var path = m ? 'watch/' + m[1] : '';
      return { ios: 'youtubetv://' + path, android: 'intent://tv.youtube.com/' + path + '#Intent;scheme=https;package=' + YTV_PKG + ';S.browser_fallback_url=' + encodeURIComponent(url) + ';end' };
    }
    // Dec 19 2026: ESPN game links are handled by site-nav.js (one format, ESPN's own); this file only does YouTube TV.
    if (host === 'espn.com' && false) {
      var g = u.pathname.match(/^\/([a-z-]+)\/(?:game|boxscore|playbyplay)\/(?:_\/gameId\/|\?gameId=)?(\d+)/) || [];
      var gid = g[2] || u.searchParams.get('gameId'), league = g[1];
      var ios = gid && LEAGUES[league]
        ? 'sportscenter://x-callback-url/showGame?sportName=' + LEAGUES[league] + '&leagueName=' + league + '&gameId=' + gid
        : 'sportscenter://';
      var aPath = u.pathname.replace(/^\//, '') + u.search;
      return { ios: ios, android: 'intent://www.espn.com/' + aPath + '#Intent;scheme=https;package=' + ESPN_PKG + ';S.browser_fallback_url=' + encodeURIComponent(url) + ';end' };
    }
    return null;
  }

  document.addEventListener('click', function (ev) {
    if (ev.defaultPrevented || ev.button || ev.metaKey || ev.ctrlKey) return;
    var a = ev.target.closest && ev.target.closest('a[href]');
    if (!a) return;
    var app = appFor(a.href);
    if (!app) return;
    ev.preventDefault();
    if (isAndroid) { location.href = app.android; return; }   // Android falls back to the website on its own
    var web = a.href, done = false;
    function cancel() { if (document.hidden) done = true; }
    document.addEventListener('visibilitychange', cancel);
    window.addEventListener('pagehide', function () { done = true; }, { once: true });
    setTimeout(function () {
      document.removeEventListener('visibilitychange', cancel);
      if (!done && !document.hidden) window.open(web, '_blank') || (location.href = web);
    }, 1500);
    location.href = app.ios;
  }, true);
})();
