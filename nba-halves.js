// NBA half totals, PAPER ONLY (Aidan, Dec 16 2026). Shown on Potential bets (nba-bets.html, which loads nba-grades.html).
// Data: nba-halves-data branch, written by tools/nba_halves.py through .github/workflows/nba-halves.yml.
(()=>{
const U='https://raw.githubusercontent.com/23aatrain/prop-card/nba-halves-data/halves.json?t=';
const E=s=>String(s??'').replace(/[&<>"]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c])),$=i=>document.getElementById(i);
const nm=t=>E((typeof byT!=='undefined'&&byT[t]?.sn)||t),lg=t=>typeof byT!=='undefined'&&typeof logo==='function'?logo(t):'';
const od=o=>o==null?'':` (${o>0?'+':''}${o})`,f1=x=>x==null?'–':(+x).toFixed(1),cap=s=>s==='over'?'Over':'Under';
const when=t=>new Date(t).toLocaleString('en-US',{weekday:'short',hour:'numeric',minute:'2-digit'});
const bet=(x,b,nb)=>b?`<div class="hb"><b>Paper: ${cap(b.s)} ${f1(b.l)}</b>${od(b.od)} · ${Math.abs(b.e).toFixed(1)} pts off${b.r?` · <span class="${b.r}">${b.r}</span>`:''}</div>`:`<div class="hb mut">${nb}</div>`;
function card(g){
 const nrm=g.p==null?null:g.p>.5,b=g.b||{};
 const tag=nrm==null?'':`<span class="ht ${nrm?'':'fl'}">${nrm?'Normal':'Flipped'} expected</span> <span class="mut">${Math.round(100*(nrm?g.p:1-g.p))}% sure</span>`;
 const half=(t,line,m,bb,pts,w)=>`<div class="hh"><span class="mut">${t}</span><div>Line <b>${f1(line)}</b> · Model <b>${f1(m)}</b>${pts!=null?` · Scored <b>${pts}</b>`:''}</div>${bet(g,bb,w)}</div>`;
 return `<div class="hc"><div class="hm"><span>${lg(g.a)}${nm(g.a)} @ ${lg(g.h)}${nm(g.h)}</span><span class="mut">${g.fin?'Final':new Date(g.t)<=new Date()?'Live':when(g.t)}</span></div><div>${tag}</div>`
 +half('1st half',g.l1?.l,g.m1,b.h1,g.h1,!g.l1?'No line yet':'No paper bet: close to the model')
 +half('2nd half',g.l2?.l,g.m2,b.h2,g.h2,!g.l2?'No line logged':'No paper bet: close to the model')+'</div>';
}
function draw(S){
 const G=Object.values(S.games||{}).sort((a,b)=>a.t<b.t?-1:1),now=Date.now(),R=S.rec||{},P=S.priced||{},Z=S.season||{};
 const cur=G.filter(g=>!g.fin&&new Date(g.t)>now-5*36e5&&new Date(g.t)<now+30*36e5||g.fin&&new Date(g.t)>now-9*36e5);
 const rec=k=>{const r=R[k]||{w:0,l:0,p:0,u:0},n=r.w+r.l;return n+r.p?`${r.w}-${r.l}${r.p?'-'+r.p:''} <small>${n?Math.round(100*r.w/n)+'% · ':''}${r.u>=0?'+':''}${r.u.toFixed(1)}u</small>`:'0-0'};
 const pr=k=>{const x=P[k]||{n:0};return x.pct==null?`Not enough lines <small>(${x.n} so far)</small>`:`${x.pct}% <small>(${x.n} games)</small>`};
 const err=[S.err_sched&&'scores',S.err_lines&&'sportsbook lines'].filter(Boolean);
 const age=(now-new Date(S.updated))/36e5;
 $('hvstat').innerHTML=`Updated ${E(when(S.updated))}.${err.length?` <b class="down">Couldn’t read: ${err.join(', ')}.</b>`:''}${age>14?' <b class="down">This data is old.</b>':''}`;
 $('hvrec').innerHTML=[['1st half model',rec('h1')],['2nd half model',rec('h2')],['1st half, every game',rec('b1')],['2nd half, every game',rec('b2')],['2nd half over, flipped games',rec('f2')],['Halftime under spots',rec('spot')],['Already in 1st half lines',pr('h1')],['Already in 2nd half lines',pr('h2')]].map(([a,b])=>`<div><span class="mut">${a}</span><b>${b}</b></div>`).join('');
 $('hvsea').innerHTML=Z.n&&Z.h1?`This season, ${Z.n} games: expected-normal ones average <b>${f1(Z.h1[0])}</b> points in the first half and <b>${f1(Z.h2[0])}</b> after; expected-flipped ones <b>${f1(Z.h1[1])}</b> and <b>${f1(Z.h2[1])}</b> (overtime included).`:'';
 $('hvcur').innerHTML=cur.length?cur.map(card).join(''):'<p class="mut">No games in the next day.</p>';
 const done=G.filter(g=>g.fin&&(g.l1||g.l2)).reverse(),c=(g,l,k)=>{const b=(g.b||{})[k];return `<td class="r">${f1(g[l]?.l)}</td><td class="r">${g[k]??'–'}</td><td>${b?.r?`${cap(b.s)} <span class="${b.r}">${b.r}</span>`:'<span class="mut">–</span>'}</td>`};
 $('hvlog').innerHTML=done.slice(0,200).map(g=>`<tr><td>${new Date(g.t).toLocaleDateString('en-US',{month:'short',day:'numeric'})}</td><td>${nm(g.a)} @ ${nm(g.h)}</td><td>${g.p==null?'–':g.p>.5?'Normal':'Flipped'}</td>${c(g,'l1','h1')}${c(g,'l2','h2')}</tr>`).join('')||'<tr><td colspan="9" class="mut">No finished games with a logged line yet.</td></tr>';
}
async function load(){try{const r=await fetch(U+Math.floor(Date.now()/6e4),{cache:'no-store'});if(!r.ok)throw 0;draw(await r.json())}catch(e){if(!$('hvrec').innerHTML)$('hvstat').textContent='The tracker hasn’t published anything yet, or it couldn’t be loaded.'}}
if(document.documentElement.dataset.view!=='bets'||!$('halves'))return;
$('halves').innerHTML=`<style>#halves .hg{display:grid;grid-template-columns:repeat(auto-fill,minmax(min(300px,100%),1fr));gap:10px}.hc{background:var(--card);border:1px solid var(--line);border-radius:12px;padding:10px 12px;display:flex;flex-direction:column;gap:7px;font-size:14px}.hm{display:flex;justify-content:space-between;gap:8px;font-weight:600}.hm .mut{font-weight:400;white-space:nowrap}.ht{font-size:13px;font-weight:700;color:var(--good)}.ht.fl{color:var(--or)}.hh{border-top:1px solid var(--line);padding-top:6px}.hh>.mut,.hb{font-size:13px}#hvrec small{font:13px Barlow,system-ui,sans-serif;color:var(--mut)}</style>
<div class="wrap"><h2>Half totals: paper only</h2><p class="mut">Testing whether books fully price in the visitor’s basket choice. Nothing here is a bet.</p><p class="mut"><b>Basket choice.</b> The visitor picks which end it attacks first, and the benches sit at opposite ends. In a normal game both teams attack their own bench end in the first half, which means more first-half points and fewer after halftime. A flipped game goes the other way.<br><br><b>The call.</b> No free feed shows live which end teams shoot at, so the basket is an estimate: the visitor’s habit from last season, updated by how its road games have split between halves. Tested on 2024-25 and 2025-26, it was right 89% of the time.<br><br><b>The model.</b> Half the closing total, then up to +2.4 (normal) or −2.3 (flipped) for the first half, and −2.8 or +3.9 for the second half with overtime, scaled by how sure the call is. Fit on 3,688 games from 2023-24 to 2025-26.<br><br><b>Paper bets.</b> 1 unit when the model is 1.5 or more points off the middle line across seven sportsbooks: the last first- and second-half lines seen before tip. Uses the logged odds, or −110 if there are none. You need about 52.4% at −110.<br><br><b>Every game.</b> The basket side in every game, whatever the line. <b>2nd half over, flipped games:</b> the spot to watch. Against pregame lines it won 53.9% over five past seasons, about break-even at −115. <b>Halftime under spots:</b> at the live halftime line, the second-half under in a normal game that is within 3 points at the half, or 10+ points under pace.<br><br><b>Already in the lines.</b> How much of the basket effect the books’ own numbers show. Near 100% means no edge is left.<br><br>Review after about 300 paper bets. Lines: Action Network’s feed. Scores: ESPN.</p><p class="mut no-fold" id="hvstat">Loading…</p>
<div class="rec" id="hvrec"></div><p class="mut no-fold" id="hvsea"></p><h3>Today and tomorrow</h3><div class="hg" id="hvcur"></div><h3>Log</h3>
<div class="scroll" style="max-height:420px"><table><thead><tr><th>Date</th><th>Game</th><th>Basket</th><th class="r">1H line</th><th class="r">1H pts</th><th>Paper</th><th class="r">2H line</th><th class="r">2H pts</th><th>Paper</th></tr></thead><tbody id="hvlog"></tbody></table></div>
</div>`;
load();setInterval(load,6e4);
})();
