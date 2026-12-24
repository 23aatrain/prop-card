// NBA 1st half Unders, paper test on Potential bets (Aidan, Dec 23 2026): tools/nba_1h.py, data on the nba-1h-data branch. Never a bet or alert.
// Adds its own collapsible section to the Paper tests block that nba-v2.js draws.
(()=>{
const box=document.querySelector('#v2t .wrap');
if(document.documentElement.dataset.view!=='bets'||!box)return;
const el=document.createElement('div');el.dataset.pfold='n1h';box.append(el);
const E=s=>String(s??'').replace(/[&<>"]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));
const od=o=>o==null?'':` (${o>0?'+':''}${o})`,f1=x=>x==null?'–':(+x).toFixed(1),pc=v=>v==null?'–':(100*v).toFixed(1)+'%';
const when=t=>new Date(t).toLocaleString('en-US',{weekday:'short',hour:'numeric',minute:'2-digit'}),gm=g=>`${E(g.a)} @ ${E(g.h)}`;
const about='<p class="mut">When the first-half total is 51.5% or more of the full-game total, the first half looks priced too high, so the pick is the 1st half Under. Both totals are the middle of the books’ lines. The price is the best at FanDuel, BetMGM, Caesars and Fanatics, −120 or better, at the last number before tip. From 2024-25 to Dec 15, 2026 it went 239-192 (55.5%), about +4.6% at the posted prices: +12.2%, +2.6% and +1.8% by season. The 51.5% cutoff was chosen after seeing the results and 51.2% loses, so it could be luck. Each is sized to win 1 unit and graded at halftime.</p>';
function draw(S){
 const now=Date.now(),A=Object.values(S.games||{}),U=A.filter(g=>Date.parse(g.t)>now-3*36e5&&!g.r).sort((a,b)=>a.t<b.t?-1:1);
 el.innerHTML='<h3>1st half Unders</h3>'+about+`<p class="mut">Updated ${E(when(S.updated))}.${S.err?' <b class="down">Couldn’t read the lines on the last check.</b>':''}</p><div class="hg">`
 +(U.map(g=>{const pre=Date.parse(g.t)>now,n=g.now||{};return `<div class="hc"><div class="hm"><span>${gm(g)}</span><span class="mut">${pre?'':'Started '}${when(g.t)}</span></div><div>${g.l==null?`<b>Possible 1st half Under</b>: best is ${f1(n.l)}${od(n.od)} at ${E(n.bk)}, too expensive`:`<b>1st half Under ${f1(g.l)}</b>${od(g.od)} at ${E(g.bk)}`}</div><div>First half is <b>${pc(g.sh??n.sh)}</b> of the ${f1(g.fg??n.fg)} full-game total</div>${pre&&g.l!=null&&n.l!=null?`<div>Best now: ${f1(n.l)}${od(n.od)} at ${E(n.bk)}</div>`:''}</div>`}).join('')||'<p class="mut">No games qualify right now.</p>')+'</div>'
 +paperStats(A.filter(g=>g.l!=null).map(g=>{const c=g.r&&g.cl!=null?g.cl:null;return{t:g.t,r:g.r||'',u:g.pl,clv:c==null?null:g.l-c,alt:{cl:c==null?null:paperGrade(c-g.h1)},live:Date.parse(g.t)<=now,game:gm(g),pick:`<b>Under ${f1(g.l)}</b>${od(g.od)} <span class="mut">${E(g.bk)}</span>`,close:c==null?null:f1(c),fin:g.h1,fg:g.fg,sh:g.sh}}),
  {main:'At your books',alt:[['cl','Vs the close','Vs close']],fin:'1H points',cols:[['Full game',b=>f1(b.fg)],['1H share',b=>pc(b.sh)]]});
}
async function load(){try{const r=await fetch('https://raw.githubusercontent.com/23aatrain/prop-card/nba-1h-data/halves.json?t='+Math.floor(Date.now()/6e4),{cache:'no-store'});if(!r.ok)throw 0;draw(await r.json())}catch(e){if(!el.innerHTML)el.innerHTML='<h3>1st half Unders</h3><p class="mut">The picks couldn’t be loaded.</p>'}}
load();setInterval(load,6e4);
})();
