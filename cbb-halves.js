// CBB first- and second-half paper tests on Potential bets, one section (Aidan, Dec 23 2026: "Redesign the GitHub to show this update").
// Three rules compared up top, then every play once with the rules that picked it, then each rule's own stats.
// Data: halves.json on the cbb-halves-data branch (tools/cbb_halves.py = flat 48%, tools/cbb_halves_more.py = moving cutoff and 2H Overs).
// Paper only, never a bet or alert.
(()=>{
const el=document.getElementById('halves');if(!el)return;
const css=document.createElement('style');
css.textContent=`#halves .hv-r{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(260px,100%),1fr));gap:10px;margin:12px 0 18px}
#halves .hv-c{background:var(--card);border:1px solid var(--line);border-radius:12px;padding:12px 14px}#halves .hv-c.top1{border-color:var(--or)}
#halves .hv-n{display:flex;justify-content:space-between;align-items:baseline;gap:8px;font-weight:600}#halves .hv-n small{font-size:12px;font-weight:600;color:var(--or);white-space:nowrap}
#halves .hv-w{font-size:14px;color:var(--mut);margin:2px 0 10px}
#halves .hv-g{display:grid;grid-template-columns:1fr 1fr;gap:10px}#halves .hv-g b{display:block;font-family:"Bebas Neue","Barlow Condensed","Arial Narrow",Impact,sans-serif;font-size:24px;font-weight:400;letter-spacing:.02em;line-height:1.1}
#halves .hv-g span{display:block;font-size:13px;color:var(--mut);line-height:1.35}
#halves .hv-h{margin:0 0 8px;font-size:18px;font-weight:600}
#halves .hv-p{display:grid;grid-template-columns:repeat(auto-fill,minmax(min(320px,100%),1fr));gap:10px;margin-bottom:20px}
#halves .hv-m{font-weight:600;line-height:1.35}#halves .hv-d{font-size:13px;color:var(--mut)}#halves .hv-p{align-items:start}
#halves .hv-i{font-size:14px;color:var(--mut);margin:2px 0 8px}
#halves .hv-l{border-top:1px solid var(--line);padding:8px 0 0;margin-top:8px}#halves .hv-l .bk{color:var(--mut)}
#halves .hv-t{display:flex;flex-wrap:wrap;gap:6px;margin-top:5px}#halves .hv-t span{font-size:12px;font-weight:600;border:1px solid var(--line);border-radius:999px;padding:1px 9px;color:var(--mut)}#halves .hv-t span.mv{border-color:var(--or);color:var(--or)}
#halves .hv-t span.ag{border-color:var(--good);color:var(--good)}#halves .hv-a{border-top:1px solid var(--line);margin-top:10px;padding-top:8px;font-size:14px;color:var(--mut)}#halves .hv-a b{color:var(--ink);font-weight:600}
#halves .hv-s{border-top:1px solid var(--line);padding-top:10px}#halves .hv-s>h3{margin:4px 0 8px;font-size:18px}
#halves .pos{color:var(--good)}#halves .neg{color:var(--bad)}`;
document.head.append(css);
const e=x=>String(x??'').replace(/[&<>"]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));
const ET='America/New_York',dtm=s=>new Date(s).toLocaleString('en-US',{weekday:'short',month:'short',day:'numeric',hour:'numeric',minute:'2-digit',timeZone:ET}),tm=s=>new Date(s).toLocaleTimeString('en-US',{hour:'numeric',minute:'2-digit',timeZone:ET});
const od=o=>o==null?'':(o>0?'+':'−')+Math.abs(o),pc=v=>v==null?'–':(100*v).toFixed(1)+'%',size=v=>v==null?'–':v===0?'PK':String(Math.abs(v)),sg=u=>(u>0?'+':u<0?'−':'')+Math.abs(u).toFixed(2)+'u';
const RULES=[
 {k:'mv',name:'Moving cutoff',tag:'Best in backtest',bet:'1H Under',bt:'59.6%',bn:'415-281, +10.1%',fin:'1H points',
  sum:'1H Under when the first half is priced 1.2+ points above normal for the spread',
  groups:[['ag','Model agrees'],['dis','Model disagrees'],['s','Spread under 7'],['m','Spread 7 to 14.5'],['b','Spread 15+']],grp:a=>a<7?'s':a<15?'m':'b',
  about:'Late fouling adds second-half points in close games, so the first half is normally a smaller share of the total when the spread is small: about 46.5% in a pick’em, 47% at 10 and 47.7% at 25. The play is the 1H Under when a book’s first-half share is 1.2 points or more above that, so the cutoff is about 47.7% in a pick’em, 48.2% at 10 and 49% at 25. Backtest from 2024-25 to Dec 16, 2026, counting each game once: 415-281 (59.6%), and up 8% or more in all three seasons. The 1.2 was chosen after seeing the results, so expect less.<br><br><b>Model agrees</b> means the totals model’s full-game total is under the play’s full-game total. In 2024-25 and 2025-26 these went 113-57 (66.5%) when it agreed and 201-142 (58.6%) when it didn’t. A gap that size comes up by luck about 11% of the time, so both are still played on paper. Tracked from Dec 23, 2026; earlier plays have no tag.'},
 {k:'h48',name:'Flat 48%',bet:'1H Under',bt:'55.6%',bn:'700-559, +2.8%',fin:'1H points',
  sum:'1H Under when the first half is 48%+ of the full-game total',
  groups:[['ag','Model agrees'],['dis','Model disagrees'],['s','Spread under 7'],['m','Spread 7 to 14.5'],['b','Spread 15+']],grp:a=>a<7?'s':a<15?'m':'b',
  about:'The original rule, kept so the moving cutoff has something to beat. When a book’s first-half total is 48% or more of its own full-game total, the play is that 1H Under. Backtest from 2024-25 to Dec 16, 2026, counting each game once: 700-559 (55.6%), about +2.8%. Counting every book’s own line it went 1017-784 (56.5%), about +4%. By spread: under 7 went 194-132 (59.5%), 7 to 14.5 went 165-148 (52.7%) and 15+ went 339-281 (54.7%).<br><br><b>Model agrees</b> means the totals model’s full-game total is under the play’s full-game total. In 2024-25 and 2025-26 these went 186-136 (57.8%) when it agreed and 287-248 (53.6%) when it didn’t. Tracked from Dec 23, 2026; earlier plays have no tag.'},
 {k:'so',name:'2nd half Over',bet:'2H Over',bt:'58.4%',bn:'181-129, +9.7%',fin:'2H points',
  sum:'2H Over when the first half is 48%+ of the full-game total',
  groups:[['s','Spread under 8.5'],['b','Spread 8.5+']],grp:a=>a<8.5?'s':'b',
  about:'When a book’s first-half total is 48% or more of its full-game total, its second half is priced too low. The play is the 2H Over at that book’s pregame line. It’s the same mispricing as the 1H Under from the other side, so count them as one opinion. Backtest from 2024-25 to Dec 16, 2026, counting each game once: 181-129 (58.4%), up in all three seasons and best at spreads of 8.5 or more (143-97). Some bad second-half lines had to be thrown out of that test, so trust it less. Graded at the final, and overtime counts.'}];
const stats=(R,A,now)=>{const s=R.k==='so'?-1:1;return paperStats(A.filter(g=>g.l!=null).map(g=>{const c=g.r&&g.cl!=null?g.cl:null,p=g.pts??g.h1;return{t:g.t,r:g.r||'',u:g.pl,clv:c==null?null:(g.l-c)*s,alt:{cl:c==null?null:paperGrade((c-p)*s)},live:Date.parse(g.t)<=now,game:`${e(g.a)} @ ${e(g.h)}`,pick:`<b>${R.bet.slice(3)} ${g.l}</b> ${od(g.od)} <span class="mut">${e(g.bk)}</span>`,close:c,fin:p,fg:g.fg,sh:g.sh,sp:size(g.sp),mt:g.mt,g:[g.sp==null?'':R.grp(Math.abs(g.sp)),g.ag===1?'ag':g.ag===0?'dis':'']}}),
 {main:'At your books',alt:[['cl','Vs the close','Vs close']],groups:R.groups,fin:R.fin,cols:[['Spread',b=>b.sp],['Full game',b=>b.fg],['1H share',b=>pc(b.sh)],...(R.k==='so'?[]:[['Model total',b=>b.mt]])]})};
const split=(G,v)=>{const x=Object.values(G).filter(g=>g.ag===v&&g.l!=null),n=c=>x.filter(g=>g.r===c).length,u=x.reduce((a,g)=>a+(g.r?g.pl||0:0),0),o=x.filter(g=>!g.r).length,d=x.length-o;return `${n('W')}-${n('L')}${n('P')?'-'+n('P'):''}`+(d?` (${sg(u)})`:'')+(o?`, ${o} open`:'')};
let last='';
function draw(S){
 const now=Date.now(),D={h48:S.games||{},mv:S.mv?.games||{},so:S.so?.games||{}},rec={h48:S.rec,mv:S.mv?.rec,so:S.so?.rec};
 // one card a game: every rule's open play on it, with rules that share the same number on one line
 const M={};for(const R of RULES)for(const[i,g]of Object.entries(D[R.k]))if(!g.r&&Date.parse(g.t)>now-4*36e5){const m=M[i]||={t:g.t,h:g.h,a:g.a,v:[]};m.v.push([R,g])}
 const L=Object.values(M).sort((a,b)=>a.t.localeCompare(b.t)),sig=S.updated+'|'+L.filter(m=>Date.parse(m.t)<=now).length;if(sig===last)return;last=sig;
 const play=m=>{const lines={};for(const[R,g]of m.v){const n=g.now||{},ok=g.l!=null,key=[R.bet,ok?g.l:n.l,ok?g.od:n.od,ok?g.bk:n.bk,ok].join('|');(lines[key]||={R,g,n,ok,tags:[]}).tags.push(R)}
  const w=m.v[0][1],f=w.l!=null?w:(w.now||{}),mv=D.mv&&m.v.find(x=>x[0].k==='mv'),nm=mv&&(mv[1].nm??mv[1].now?.nm),md=m.v.map(x=>x[1]).find(g=>g.mt!=null),up=Date.parse(m.t)>now;
  return `<div class="hv-c"><div class="hv-d">${up?dtm(m.t)+' ET':'Started'}</div><div class="hv-m">${e(m.a)} @ ${e(m.h)}</div><div class="hv-i">Spread ${size(w.sp??f.sp)}, total ${f.fg??'–'}. First half is ${pc(f.sh)} of it${nm==null?'':` (normal ${pc(nm)})`}.</div>${md?`<div class="hv-i">Model total ${md.mt}, ${md.ag===1?'likes the Under':md.ag===0?'likes the Over':'same as the line'}.</div>`:''}`
  +Object.values(lines).map(x=>`<div class="hv-l">${x.ok?`<b>${x.R.bet} ${x.g.l} ${od(x.g.od)}</b> <span class="bk">${e(x.g.bk)}</span>${up&&x.n.l!=null&&(x.n.l!==x.g.l||x.n.od!==x.g.od||x.n.bk!==x.g.bk)?`<div class="hv-i" style="margin:2px 0 0">Best now ${x.n.l} ${od(x.n.od)} ${e(x.n.bk)}</div>`:''}`:`<b>${x.R.bet}</b> <span class="bk">too expensive: ${x.n.l} ${od(x.n.od)} ${e(x.n.bk)}</span>`}<div class="hv-t">${x.tags.map(R=>`<span class="${R.k==='mv'?'mv':''}">${R.name}</span>`).join('')}${x.R.k!=='so'&&x.g.ag===1?'<span class="ag">Model agrees</span>':''}</div></div>`).join('')+'</div>'};
 const shut=k=>{try{return localStorage.getItem('pfold:'+location.pathname.split('/').pop()+':hv-'+k)!=='1'}catch(_){return true}};
 el.innerHTML='<h3 style="margin:22px 0 4px">1st and 2nd half totals (paper only, not bets)</h3>'
 +`<p class="mut no-fold">Three rules on first halves priced too high. Best of FanDuel, BetMGM, Caesars and Fanatics, −130 or better, sized to win 1 unit. First halves are graded at halftime.${S.updated?` Checked ${tm(S.updated)} ET.`:''}${S.err||S.err_more?' <b class="neg">The last check had a problem reading lines.</b>':''}</p>`
 +'<div class="hv-r">'+RULES.map(R=>{const r=rec[R.k]||{w:0,l:0,p:0,u:0},n=r.w+r.l,o=Object.values(D[R.k]).filter(g=>g.l!=null&&!g.r).length;return `<div class="hv-c${R.k==='mv'?' top1':''}"><div class="hv-n"><span>${R.name}</span>${R.tag?`<small>${R.tag}</small>`:''}</div><div class="hv-w">${R.sum}</div><div class="hv-g"><div><b>${R.bt}</b><span>Backtest<br>${R.bn}</span></div><div><b class="${r.u>0?'pos':r.u<0?'neg':''}">${r.w}-${r.l}${r.p?'-'+r.p:''}</b><span>Live paper record<br>${n?`${(100*r.w/n).toFixed(1)}%, ${sg(r.u)}`:'No results yet'}${o?`, ${o} open`:''}</span></div></div>${R.k==='so'?'':`<div class="hv-a">Model agrees <b>${split(D[R.k],1)}</b><br>Model disagrees <b>${split(D[R.k],0)}</b></div>`}</div>`}).join('')+'</div>'
 +`<p class="hv-h">Plays today and tomorrow</p>`+(L.length?`<div class="hv-p">${L.map(play).join('')}</div>`:'<p class="mut no-fold">No plays in the games left today and tomorrow.</p>')
 +RULES.map(R=>`<div class="hv-s${shut(R.k)?' pf-shut':''}" data-pfold="hv-${R.k}"><h3>${R.name}: results</h3><p class="mut">${R.about}</p>${stats(R,Object.values(D[R.k]),now)}<p class="mut no-fold">Close = the middle of the books’ last pregame ${R.k==='so'?'2nd':'1st'} half totals.</p></div>`).join('');
}
async function load(){try{const r=await fetch('https://raw.githubusercontent.com/23aatrain/prop-card/cbb-halves-data/halves.json?t='+Math.floor(Date.now()/3e5),{cache:'no-store'});if(!r.ok)throw 0;draw(await r.json())}catch(_){if(!last)el.innerHTML='<h3 style="margin:22px 0 4px">1st and 2nd half totals (paper only, not bets)</h3><p class="mut">The plays couldn’t be loaded. Try again in a few minutes.</p>'}}
load();setInterval(load,3e5);
})();
