/* Player Grades (Aidan, Dec 17 2026: "For each sport can you make a separate player grades tab that ranks the best players
   at their position by GmSc?"). One script for CBB, WCBB, NBA and NHL; each page sets <html data-sport="...">.
   Reads the same files the Team Grades pages read (rebuilt by each sport's daily workflow), so it updates itself:
     cbb  -> cbb-data/rotations.json (+ conferences from cbb-grades.html)
     wcbb -> wcbb-data/profiles.json + grades.json
     nba  -> nba-data/profiles.json + grades.json
     nhl  -> nhl-data/profiles.json + grades.json
   Grade = {sport}-data/player_grades.json (tools/player_grades.py, Dec 22 2026: "improve what it misses"): 50 = average, 10 = one SD.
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
const BBF='<b>GmSc</b> (Hollinger\u2019s Game Score, averaged per game) = points + 0.4 \u00d7 shots made \u2212 0.7 \u00d7 shots attempted \u2212 0.4 \u00d7 missed free throws + 0.7 \u00d7 offensive rebounds + 0.3 \u00d7 defensive rebounds + steals + 0.7 \u00d7 assists + 0.7 \u00d7 blocks \u2212 0.4 \u00d7 fouls \u2212 turnovers. ',
 SC='<b>Grade</b> is on one scale for every sport: 50 is the average listed player and every 10 points is one standard deviation, so 60 is better than about 5 in 6 and 70 is a star. It isn\u2019t capped at 100. ',
 COL=(w,r)=>SC+'<br><br><b>How the grade is built</b><br>1. GmSc in every game, adjusted for the opponent\u2019s defense and home court.<br>2. Divided by minutes, so playing more doesn\u2019t raise it (<b>Adj/40</b>, per 40 minutes). 150 minutes at the level last season\u2019s grade predicts are mixed in, transfers included, so a hot start in a few minutes doesn\u2019t outrank a full season. Players who missed last season use the one before, and freshmen and other newcomers start from the average newcomer. <b>Last yr</b> is last season\u2019s grade.<br>3. Plus half his team\u2019s defense, split five ways (<b>Team D</b>): how far it holds opponents\u2019 GmSc below average, adjusted for who they played.<br><br>'.replace(/his team/g,w+' team')+BBF+'About 10 is a solid starter and 15+ is a star.<br><br><b>Does it work better?</b> In a test on 2023-24 to Dec 22, 2026, '+r+'<br><br><b>Still missing.</b> Team D is the same for every teammate, because free college box scores have no plus/minus.<br><br><b>Who\u2019s listed.</b> 10+ minutes a game in at least 40% of the team\u2019s games. Positions are ESPN\u2019s (G, F, C). Updated every morning.';
const NOTE={
 cbb:COL('his','it predicted later game margins better than GmSc (correlation 0.54 vs 0.45) and transfers\u2019 next-season play better (0.59 vs 0.37). Starting from last season helped again in all three seasons: grades after about 4 games matched later play better (0.66 vs 0.57), and after about 17 games a little better (0.62 vs 0.60).'),
 wcbb:COL('her','it predicted later game margins better than GmSc (correlation 0.70 vs 0.65) and transfers\u2019 next-season play better (0.74 vs 0.56). Starting from last season helped again in all three seasons: grades after about 4 games matched later play better (0.76 vs 0.67), and after about 17 games a little better (0.76 vs 0.74).'),
 nba:SC+'<br><br><b>How the grade is built</b><br>1. GmSc divided by minutes, so playing more doesn\u2019t raise it (<b>GmSc/40</b>, per 40 minutes). 150 minutes at the level his preseason NBA 2K rating predicts are mixed in, so a hot start in a few minutes doesn\u2019t outrank a full season.<br>2. Plus half his team\u2019s defense, split five ways (<b>Team D</b>): how far it holds opponents\u2019 GmSc below average.<br>3. Plus 30% of his plus/minus per 40 against his own team\u2019s average (<b>+/\u2212</b>), pulled toward zero for small samples. This catches defense the box score doesn\u2019t.<br><br>'+BBF+'About 10 is average and 20+ is an All-Star level.<br><br><b>Does it work better?</b> In a test on 2023-24 to Dec 22, 2026, it predicted later game margins better than GmSc (correlation 0.40 vs 0.35) and the next season of players who changed teams better (0.70 vs 0.62). The 2K starting point was checked on this season only: grades from the first 15% of games matched later play much better (0.72 vs 0.62), and from halfway a little better (0.77 vs 0.74). The <b>2K</b> column is today\u2019s rating, shown for comparison; changes during the season aren\u2019t used, because they follow the same box scores. Opponent adjustment was tried and left out: NBA schedules are so even that it didn\u2019t help.<br><br><b>Who\u2019s listed.</b> Each team\u2019s top 13 with 10+ minutes a game in at least 40% of its games. Positions are ESPN\u2019s (G, F, C). <b class="out">Out</b> = out on ESPN\u2019s injury report. Updated overnight.',
 nhl:SC+'Forwards, defensemen and goalies are each graded against their own group.<br><br><b>How the grade is built</b><br><b>Skaters:</b> GmSc per game, minus 0.15 for each minor penalty\u2019s worth of minutes, plus credit for how few shots his team allows (0.04 per shot below average per 60 minutes, by his ice time). Sixteen games at the level his EA NHL 27 launch rating predicts are mixed in to steady small samples (<b>EA</b> column). EA only publishes its top 360, so everyone else starts at the average of the players it leaves out.<br><b>Goalies:</b> goals saved per shot compared with the league-average goalie, with 2,000 average shots mixed in, because save % is mostly luck over a few months.<br><br><b>GmSc</b> (Dom Luszczyszyn\u2019s hockey Game Score, simplified to our stats, per game). Skaters: 0.75 \u00d7 goals + 0.625 \u00d7 assists + 0.075 \u00d7 shots + 0.05 \u00d7 blocks + 0.15 \u00d7 plus/minus. About 0.5 is a solid regular and 1.0+ is elite. Goalies: 0.1 \u00d7 saves \u2212 0.75 \u00d7 goals allowed, from save % and the team\u2019s shots against.<br><br><b>Does it work better?</b> For skaters, a little: later game margins, correlation 0.23 vs 0.19 for GmSc. It\u2019s no better for players who changed teams. The EA starting point was checked on this season only: grades from the first 20% of games matched later play better (0.76 vs 0.63), and from halfway a little better (0.75 vs 0.72). Opponent adjustment and per-minute rates were tried and left out because they didn\u2019t help, so ice time still counts.<br><br><b>Still missing.</b> Faceoffs, shot attempts and shot quality.<br><br><b>Who\u2019s listed.</b> Skaters in at least 40% of their team\u2019s games and goalies with 25%+ of the starts. <b class="out">Out</b> = on the injury report. Updated through the day.'
}[S];
let P=[],TEAMS={},CONF=new Set(),pos='',conf='',q='',shown=100,sortK='gr';

function rankPos(){const by={};P.filter(p=>p.pos).sort((a,b)=>(b.gr??-1e9)-(a.gr??-1e9)||b.gsc-a.gsc).forEach(p=>{by[p.pos]=(by[p.pos]||0)+1;p.pr=by[p.pos]})}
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
 :[...(S==='nba'?[['vg','2K'],['r40','GmSc/40'],['td','Team D'],['pmv','+/−']]:[['lg','Last yr'],['r40','Adj/40'],['td','Team D']]),['gp','GP'],['mpg','MIN'],['a','PTS'],['b','REB'],['c','AST'],['d','FG%'],['e','3P%']];
function cell(k,p){const x=p[k];if(x==null)return'–';
 if(k==='vg')return String(x);if(S==='nhl'){if(k==='sv')return x.toFixed(3).replace(/^0/,'');if(k==='mpg'){const m=Math.floor(x),s=Math.round((x-m)*60);return m+':'+String(s).padStart(2,'0')}
  if(k==='gsax')return (x>0?'+':'')+x.toFixed(1);if(k==='e')return (x>0?'+':'')+x;return String(x)}
 if(k==='gp')return String(x);if(k==='lg')return x.toFixed(1);if(k==='td'||k==='pmv')return (x>0?'+':'')+x.toFixed(1);if(k==='d'||k==='e')return pc(x);return f1(x)}

function draw(){
 const cols=(S==='nhl'&&pos==='G')?[['gp','GP'],['gst','GS'],['sv','SV%'],['gsax','GSAx']]:(S==='nhl'?[['vg','EA'],['gp','GP'],['mpg','TOI'],['a','G'],['b','A'],['c','P'],['d','SOG'],['e','+/−']]:COLS);
 const ql=q.trim().toLowerCase();
 let L=P.filter(p=>(!pos||p.pos===pos)&&(!conf||(TEAMS[p.t]||{}).c===conf)&&(!ql||p.n.toLowerCase().includes(ql)||((TEAMS[p.t]||{}).n||p.t).toLowerCase().includes(ql)));
 if(S==='nhl'&&!pos)L=L.filter(p=>!p.goalie);   // goalies have their own scale-safe list
 const dir=sortK==='n'?1:-1;L.sort((a,b)=>sortK==='n'?a.n.localeCompare(b.n):((b[sortK]??-1e9)-(a[sortK]??-1e9))||((b.gr??-1e9)-(a.gr??-1e9))||(b.gsc-a.gsc));
 const max=Math.max(...P.map(p=>p.gr??0),1),min=20;
 const dec=S==='nhl'?2:1;
 $('cnt').textContent=L.length+' player'+(L.length===1?'':'s')+(pos?' · '+POS.find(x=>x[0]===pos)[1].toLowerCase():'')+(conf?' · '+conf:'');
 $('th').innerHTML=`<tr><th class="r">#</th><th data-k="n">Player</th><th>Pos</th><th data-k="gr" class="gsh">Grade</th><th class="r" data-k="gsc">GmSc</th>${cols.map(([k,l])=>`<th class="r" data-k="${k}">${l}</th>`).join('')}</tr>`;
 $('th').querySelectorAll('th[data-k]').forEach(th=>{if(th.dataset.k===sortK)th.classList.add('on')});
 $('pb').innerHTML=L.slice(0,shown).map((p,i)=>{const T=TEAMS[p.t]||{n:p.t};const w=Math.max(2,Math.round(70*((p.gr??min)-min)/(max-min||1)));
  return `<tr><td class="r mut">${i+1}</td><td class="pl"><div class="pw"><img src="${esc(p.hs||'')}" alt="" loading="lazy" onerror="this.outerHTML='<span class=&quot;hs0&quot;></span>'"><span><b>${esc(p.n)}</b>${p.j?` <span class="mut">#${esc(p.j)}</span>`:''}${p.out?' <span class="out">Out</span>':''}<br><span class="tm">${T.lg?`<img class="lg" src="${esc(T.lg)}" alt="" loading="lazy">`:''}${esc(T.n||p.t)}${p.cl?` · ${esc(p.cl)}`:''}</span></span></div></td>
  <td>${p.pos?`<b>${esc(p.pos)}</b> <span class="mut">#${p.pr}</span>`:'<span class="mut">–</span>'}</td><td class="gs"><span class="bar" style="width:${w}px"></span><b>${p.gr==null?'–':p.gr.toFixed(1)}</b></td><td class="r num">${p.gsc.toFixed(dec)}</td>${cols.map(([k])=>`<td class="r num">${cell(k,p)}</td>`).join('')}</tr>`}).join('')||`<tr><td colspan="${cols.length+5}" class="mut">No players match.</td></tr>`;
 $('more').hidden=L.length<=shown;$('more').textContent=`Show ${Math.min(100,L.length-shown)} more`;
}
async function boot(){
 const tag={cbb:'Men\u2019s college basketball',wcbb:'Women\u2019s college basketball',nba:'NBA',nhl:'NHL'}[S];
 $('eb').textContent=tag+' \u00b7 player grades';$('note').innerHTML=NOTE;
 $('chips').innerHTML=[['','All'+(S==='nhl'?' skaters':'')],...POS].map(([k,l])=>`<button type="button" data-p="${k}" aria-pressed="${k===pos}">${l}</button>`).join('');
 try{
  const h=location.hash.slice(1).toUpperCase();if(POS.some(x=>x[0]===h))pos=h;
  if(S==='cbb')await loadCBB();else await loadPro(S+'-data');
  const PG=await J(S+'-data/player_grades.json').catch(()=>({p:{}}));   // the grade itself; without the file the page still lists GmSc
  for(const p of P){const g=PG.p[p.id];if(g){p.gr=g.g;p.r40=g.r40;p.td=g.d;p.pmv=g.pm;p.vg=g.vg;p.lg=g.lg}}
  if(!P.some(p=>p.gr!=null))sortK='gsc';
  rankPos();fillConf();
  $('chips').querySelectorAll('button').forEach(b=>b.setAttribute('aria-pressed',b.dataset.p===pos));draw();
 }catch(e){$('asof').textContent='Couldn\u2019t load the players: '+e.message}
 $('chips').addEventListener('click',e=>{const b=e.target.closest('button');if(!b)return;pos=b.dataset.p;shown=100;
  if(S==='nhl')sortK=P.some(p=>p.gr!=null)?'gr':'gsc';
  $('chips').querySelectorAll('button').forEach(x=>x.setAttribute('aria-pressed',x===b));history.replaceState(null,'',pos?'#'+pos.toLowerCase():location.pathname);draw()});
 $('cf').addEventListener('change',e=>{conf=e.target.value;shown=100;draw()});
 $('q').addEventListener('input',e=>{q=e.target.value;shown=100;draw()});
 $('th').addEventListener('click',e=>{const th=e.target.closest('th[data-k]');if(!th)return;sortK=th.dataset.k;draw()});
 $('more').addEventListener('click',()=>{shown+=100;draw()});
}
boot();
})();
