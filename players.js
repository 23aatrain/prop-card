/* Player Grades (Aidan, Dec 17 2026: "For each sport can you make a separate player grades tab that ranks the best players
   at their position by GmSc?"). One script for CBB, WCBB, NBA and NHL; each page sets <html data-sport="...">.
   Reads the same files the Team Grades pages read (rebuilt by each sport's daily workflow), so it updates itself:
     cbb  -> cbb-data/rotations.json (+ conferences from cbb-grades.html)
     wcbb -> wcbb-data/profiles.json + grades.json
     nba  -> nba-data/profiles.json + grades.json
     nhl  -> nhl-data/profiles.json + grades.json
   GmSc = average Game Score per game. Basketball: Hollinger's formula (already in the data).
   NHL: Dom Luszczyszyn's hockey Game Score, simplified to the stats we have (see NOTE below). */
(function(){
const S=document.documentElement.dataset.sport;
const $=id=>document.getElementById(id);
const esc=s=>String(s??'').replace(/[&<>"]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));
const v=Math.floor(Date.now()/3e5), J=u=>fetch(u+(u.includes('?')?'&':'?')+'t='+v,{cache:'no-store'}).then(r=>{if(!r.ok)throw new Error(r.status);return r.json()});
const f1=x=>x==null||isNaN(x)?'–':(+x).toFixed(1), pc=x=>x==null||isNaN(x)?'–':(x>1?x:x*100).toFixed(1);
const BB={G:'G',PG:'G',SG:'G',F:'F',SF:'F',PF:'F',C:'C'};
const POS=S==='nhl'?[['C','Centers'],['LW','Left wings'],['RW','Right wings'],['D','Defense'],['G','Goalies']]:[['G','Guards'],['F','Forwards'],['C','Centers']];
const NOTE={
 cbb:'Players with 10+ minutes a game who have played in at least 40% of their team\u2019s games. GmSc = average Game Score per game (Hollinger\u2019s one-number box score: about 10 is a solid starter, 15+ is a star). Positions are ESPN\u2019s (G, F, C). Updated every morning with the CBB team profiles.',
 wcbb:'Players with 10+ minutes a game who have played in at least 40% of their team\u2019s games. GmSc = average Game Score per game (about 10 is a solid starter, 15+ is a star). Positions are ESPN\u2019s (G, F, C). Updated with the WCBB team grades.',
 nba:'Rotation players (each team\u2019s top 13) with 10+ minutes a game who have played in at least 40% of their team\u2019s games. GmSc = average Game Score per game (about 10 is average, 20+ is an All-Star level night every night). Positions are ESPN\u2019s (G, F, C). <b class="out">Out</b> = on ESPN\u2019s injury report as out. Updated overnight with the NBA team grades.',
 nhl:'Skaters who have played in at least 40% of their team\u2019s games; goalies with 25%+ of the starts. GmSc = average hockey Game Score per game (Dom Luszczyszyn\u2019s formula; about 0.5 is a solid regular, 1.0+ is elite). It\u2019s simplified to the stats in our data: goals \u00d70.75, assists \u00d70.625, shots \u00d70.075, blocks \u00d70.05 and +/\u2212 \u00d70.15 for skaters; for goalies, saves \u00d70.1 and goals allowed \u00d7\u22120.75, from save % and the team\u2019s shots against per game. Faceoffs, penalties and shot attempts aren\u2019t in it. <b class="out">Out</b> = on the injury report. Updated with the NHL team grades.'
}[S];
let P=[],TEAMS={},CONF=new Set(),pos='',conf='',q='',shown=100,sortK='gsc';

function rankPos(){const by={};P.filter(p=>p.pos).sort((a,b)=>b.gsc-a.gsc).forEach(p=>{by[p.pos]=(by[p.pos]||0)+1;p.pr=by[p.pos]})}
const elig=(gp,games,mpg)=>gp>=Math.max(3,Math.ceil(.4*games))&&(mpg==null||mpg>=10);

async function loadCBB(){
 const R=await J('cbb-data/rotations.json'),L=await J('cbb-data/logos.json').catch(()=>({}));
 for(const [t,x] of Object.entries(R.teams||{})){TEAMS[t]={n:t,lg:L[t]?'cbb-data/logos/'+L[t]:''};
  for(const p of [...x.start,...x.bench]){if(!elig(p.gp,x.gp,p.mpg))continue;
   P.push({id:p.id,n:p.n,j:p.j,pos:BB[p.pos]||'',cl:p.cl,t,gp:p.gp,mpg:p.mpg,a:p.ppg,b:p.rpg,c:p.apg,d:p.fg,e:p.fg3,gsc:p.gsc,
    hs:p.img?'headshots/cbb/'+p.id+'.jpg':'https://a.espncdn.com/i/headshots/mens-college-basketball/players/full/'+p.id+'.png'})}}
 $('asof').textContent='Updated '+(R.updated||R.date||'');
 // Conferences come from the Team Grades page's data (one line, const D={...};). Loaded after the table so it shows first.
 fetch('cbb-grades.html?t='+v).then(r=>r.text()).then(h=>{const m=h.match(/\nconst D=(\{.*\});\s*\n/);if(!m)return;const D=JSON.parse(m[1]);
  for(const g of D.g||[])if(TEAMS[g.t]){TEAMS[g.t].c=g.c;CONF.add(g.c)}fillConf();draw()}).catch(()=>{});
}
async function loadPro(dir){
 const [pf,g]=await Promise.all([J(dir+'/profiles.json'),J(dir+'/grades.json')]);
 for(const t of g.g||[]){TEAMS[t.t]={n:S==='wcbb'?t.n:t.n,sn:t.sn,lg:t.lg,c:t.c};if(t.c)CONF.add(t.c)}
 const seen={};
 for(const [t,x] of Object.entries(pf.prof||{})){const r=x.rot||{},games=r.games||(x.res||[]).length||0;
  const out=new Set((x.inj||[]).filter(i=>/out|injured reserve|ir\b/i.test(i.st||'')).map(i=>i.n));
  const isOut=n=>out.has(n)||[...out].some(o=>{const s=o.split(' ');return n===s[0][0]+'. '+s.slice(1).join(' ')});
  if(S==='nhl'){const sa=(x.stats&&x.stats.sa&&x.stats.sa[0])||28;
   for(const p of r.players||[]){if(!(p.gp>=Math.max(3,Math.ceil(.4*games))))continue;
    const gs=(.75*p.g+.625*p.a+.075*p.sog+.05*(p.blk||0)+.15*(p.pm||0))/p.gp;
    P.push({id:p.id,n:p.n,j:p.j,pos:{L:'LW',R:'RW'}[p.pos]||p.pos,t,gp:p.gp,mpg:p.toi,a:p.g,b:p.a,c:p.p,d:p.sog,e:p.pm,gsc:gs,hs:p.hs,out:isOut(p.n)})}
   for(const p of r.goalies||[]){if(!(p.gs>=Math.max(3,Math.ceil(.25*games))))continue;
    const gs=sa*(.1*p.sv-.75*(1-p.sv));
    P.push({id:p.id,n:p.n,pos:'G',t,gp:p.gp,gst:p.gs,sv:p.sv,gsax:p.gsax,gsc:gs,hs:p.hs,out:isOut(p.n),goalie:true})}
  }else{
   for(const p of r.players||[]){if(!elig(p.gp,games,p.mpg))continue;
    if(seen[p.id]&&seen[p.id].gp>=p.gp)continue;
    const o={id:p.id,n:p.n,j:p.j,pos:BB[p.pos]||'',t,gp:p.gp,mpg:p.mpg,a:p.ppg,b:p.rpg,c:p.apg,d:p.fg,e:p.tp,gsc:p.gsc,hs:p.hs,out:S==='nba'&&isOut(p.n)};
    if(seen[p.id])P.splice(P.indexOf(seen[p.id]),1);seen[p.id]=o;P.push(o)}}
 }
 $('asof').textContent='Updated '+(pf.updated||'');
}
function fillConf(){const s=$('cf');if(!s||!CONF.size)return;const lab=S==='nba'||S==='nhl'?'Both conferences':'All conferences';
 s.innerHTML=`<option value="">${lab}</option>`+[...CONF].sort().map(c=>`<option${c===conf?' selected':''}>${esc(c)}</option>`).join('');s.hidden=false}

const COLS=S==='nhl'
 ?(pos==='G'?[['gp','GP'],['gst','GS'],['sv','SV%'],['gsax','GSAx']]:[['gp','GP'],['mpg','TOI'],['a','G'],['b','A'],['c','P'],['d','SOG'],['e','+/−']])
 :[['gp','GP'],['mpg','MIN'],['a','PTS'],['b','REB'],['c','AST'],['d','FG%'],['e','3P%']];
function cell(k,p){const x=p[k];if(x==null)return'–';
 if(S==='nhl'){if(k==='sv')return x.toFixed(3).replace(/^0/,'');if(k==='mpg'){const m=Math.floor(x),s=Math.round((x-m)*60);return m+':'+String(s).padStart(2,'0')}
  if(k==='gsax')return (x>0?'+':'')+x.toFixed(1);if(k==='e')return (x>0?'+':'')+x;return String(x)}
 if(k==='gp')return String(x);if(k==='d'||k==='e')return pc(x);return f1(x)}

function draw(){
 const cols=(S==='nhl'&&pos==='G')?[['gp','GP'],['gst','GS'],['sv','SV%'],['gsax','GSAx']]:(S==='nhl'?[['gp','GP'],['mpg','TOI'],['a','G'],['b','A'],['c','P'],['d','SOG'],['e','+/−']]:COLS);
 const ql=q.trim().toLowerCase();
 let L=P.filter(p=>(!pos||p.pos===pos)&&(!conf||(TEAMS[p.t]||{}).c===conf)&&(!ql||p.n.toLowerCase().includes(ql)||((TEAMS[p.t]||{}).n||p.t).toLowerCase().includes(ql)));
 if(S==='nhl'&&!pos)L=L.filter(p=>!p.goalie);   // goalies have their own scale-safe list
 const dir=sortK==='n'?1:-1;L.sort((a,b)=>sortK==='n'?a.n.localeCompare(b.n):((b[sortK]??-1e9)-(a[sortK]??-1e9))||(b.gsc-a.gsc));
 const max=Math.max(...P.filter(p=>!pos||p.pos===pos).map(p=>p.gsc),1e-9),min=Math.min(0,...P.map(p=>p.gsc));
 const dec=S==='nhl'?2:1;
 $('cnt').textContent=L.length+' player'+(L.length===1?'':'s')+(pos?' · '+POS.find(x=>x[0]===pos)[1].toLowerCase():'')+(conf?' · '+conf:'');
 $('th').innerHTML=`<tr><th class="r">#</th><th data-k="n">Player</th><th>Pos</th><th data-k="gsc" class="gsh">GmSc</th>${cols.map(([k,l])=>`<th class="r" data-k="${k}">${l}</th>`).join('')}</tr>`;
 $('th').querySelectorAll('th[data-k]').forEach(th=>{if(th.dataset.k===sortK)th.classList.add('on')});
 $('pb').innerHTML=L.slice(0,shown).map((p,i)=>{const T=TEAMS[p.t]||{n:p.t};const w=Math.max(2,Math.round(70*(p.gsc-min)/(max-min||1)));
  return `<tr><td class="r mut">${i+1}</td><td class="pl"><div class="pw"><img src="${esc(p.hs||'')}" alt="" loading="lazy" onerror="this.outerHTML='<span class=&quot;hs0&quot;></span>'"><span><b>${esc(p.n)}</b>${p.j?` <span class="mut">#${esc(p.j)}</span>`:''}${p.out?' <span class="out">Out</span>':''}<br><span class="tm">${T.lg?`<img class="lg" src="${esc(T.lg)}" alt="" loading="lazy">`:''}${esc(T.n||p.t)}${p.cl?` · ${esc(p.cl)}`:''}</span></span></div></td>
  <td>${p.pos?`<b>${esc(p.pos)}</b> <span class="mut">#${p.pr}</span>`:'<span class="mut">–</span>'}</td><td class="gs"><span class="bar" style="width:${w}px"></span><b>${p.gsc.toFixed(dec)}</b></td>${cols.map(([k])=>`<td class="r num">${cell(k,p)}</td>`).join('')}</tr>`}).join('')||`<tr><td colspan="${cols.length+4}" class="mut">No players match.</td></tr>`;
 $('more').hidden=L.length<=shown;$('more').textContent=`Show ${Math.min(100,L.length-shown)} more`;
}
async function boot(){
 const tag={cbb:'Men\u2019s college basketball',wcbb:'Women\u2019s college basketball',nba:'NBA',nhl:'NHL'}[S];
 $('eb').textContent=tag+' \u00b7 player grades';$('note').innerHTML=NOTE;
 $('chips').innerHTML=[['','All'+(S==='nhl'?' skaters':'')],...POS].map(([k,l])=>`<button type="button" data-p="${k}" aria-pressed="${k===pos}">${l}</button>`).join('');
 try{
  const h=location.hash.slice(1).toUpperCase();if(POS.some(x=>x[0]===h))pos=h;
  if(S==='cbb')await loadCBB();else await loadPro(S+'-data');
  rankPos();fillConf();
  $('chips').querySelectorAll('button').forEach(b=>b.setAttribute('aria-pressed',b.dataset.p===pos));draw();
 }catch(e){$('asof').textContent='Couldn\u2019t load the players: '+e.message}
 $('chips').addEventListener('click',e=>{const b=e.target.closest('button');if(!b)return;pos=b.dataset.p;shown=100;
  if(sortK!=='gsc'&&sortK!=='n'&&!(S==='nhl'?(pos==='G'?['gp','gst','sv','gsax']:['gp','mpg','a','b','c','d','e']):['gp','mpg','a','b','c','d','e']).includes(sortK))sortK='gsc';
  if(S==='nhl')sortK='gsc';
  $('chips').querySelectorAll('button').forEach(x=>x.setAttribute('aria-pressed',x===b));history.replaceState(null,'',pos?'#'+pos.toLowerCase():location.pathname);draw()});
 $('cf').addEventListener('change',e=>{conf=e.target.value;shown=100;draw()});
 $('q').addEventListener('input',e=>{q=e.target.value;shown=100;draw()});
 $('th').addEventListener('click',e=>{const th=e.target.closest('th[data-k]');if(!th)return;sortK=th.dataset.k;draw()});
 $('more').addEventListener('click',()=>{shown+=100;draw()});
}
boot();
})();
