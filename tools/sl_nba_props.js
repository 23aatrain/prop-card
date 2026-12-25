// Scheduled task helper ("SportsLine NBA props pull", Dec 25 2026): run on https://www.sportsline.com/nba/picks/experts/ while signed in.
// Reads every pending NBA player-prop pick from SportsLine's own picks API (read-only) and posts analyst, player, line and price (no write-ups)
// to Aidan's Apps Script, league "nbaprops", in his private "SportsLine picks (private)" sheet. tools/nba_props_paper.py reads them from there.
// The task fills in the two placeholders below.
(async () => {
  const URL = '__URL__', KEY = '__KEY__';
  const et = iso => { const d = new Date(iso); const f = o => d.toLocaleString('en-US', { timeZone: 'America/New_York', ...o });
    return `${f({ month: 'short' })} ${f({ day: 'numeric' })} ${f({ year: 'numeric' })}, ${f({ hour: 'numeric', minute: '2-digit' }).toLowerCase()} ET`; };
  const Q = 'query($f:ExpertPicksInputFilter,$a:Int){expertPicksV2(input:{league:["NBA"]},filter:$f,first:200,after:$a){edges{node{created scheduledDateTime selectionLabel sportsbookName unit awayTeam{abbr} homeTeam{abbr} authorInfo{firstName lastName} selection{... on ExpertPickPlayersPropsSelection{marketName}}}} pageInfo{hasNextPage endCursor}}}';
  const picks = []; let after = 0;
  for (let i = 0; i < 5; i++) {
    const r = await fetch('/ui-gateway/v1/graphql', { method: 'POST', headers: { 'content-type': 'application/json' }, credentials: 'include', body: JSON.stringify({ query: Q, variables: { f: { marketType: ['PROP'], status: ['PENDING'] }, a: after } }) });
    const j = await r.json(); if (!j.data) return JSON.stringify({ ok: false, error: 'SportsLine: ' + JSON.stringify(j).slice(0, 200) });
    const c = j.data.expertPicksV2;
    for (const e of c.edges) { const n = e.node;
      if (!n.selection || !n.selection.marketName || !n.selectionLabel || !n.awayTeam || !n.homeTeam) continue;
      if (new Date(n.scheduledDateTime).getTime() < Date.now()) continue;
      picks.push({ game_time: et(n.scheduledDateTime), away_nick: n.awayTeam.abbr, home_nick: n.homeTeam.abbr, market: n.selection.marketName, pick: n.selectionLabel,
        units: String(n.unit ?? ''), expert: [n.authorInfo?.firstName, n.authorInfo?.lastName].filter(Boolean).join(' '), nickname: '', record: '', analysis: '',
        made: n.created ? et(n.created) : '', book: n.sportsbookName || '' }); }
    if (!c.pageInfo.hasNextPage) break; after = +c.pageInfo.endCursor;
  }
  const r = await fetch(URL, { method: 'POST', body: JSON.stringify({ key: KEY, action: 'sl_put', league: 'nbaprops', pulled_at: new Date().toISOString(), picks }) });
  let j = null; try { j = await r.json(); } catch (e) {}
  return JSON.stringify({ ok: !!(j && j.ok), found: picks.length, stored: j && j.stored, error: j && j.error });
})()
