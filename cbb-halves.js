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
css.textContent+=`#halves .hv-f{display:grid;gap:8px;max-width:340px;margin-top:8px}#halves .hv-f label{font-size:13px;color:var(--mut);display:grid;gap:2px}#halves .hv-f div{display:flex;gap:8px;align-items:flex-end}#halves .hv-f div>label{flex:1 1 0;min-width:76px}#halves .hv-f input,#halves .hv-f select{min-height:40px;font-size:16px;width:100%;box-sizing:border-box;background:var(--card);color:var(--ink);border:1px solid var(--line);border-radius:8px;padding:4px 8px}
#halves .hv-b{min-height:40px;font-size:14px;margin-top:8px}`;
document.head.append(css);
const e=x=>String(x??'').replace(/[&<>"]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));
const ET='America/New_York',dtm=s=>new Date(s).toLocaleString('en-US',{weekday:'short',month:'short',day:'numeric',hour:'numeric',minute:'2-digit',timeZone:ET}),tm=s=>new Date(s).toLocaleTimeString('en-US',{hour:'numeric',minute:'2-digit',timeZone:ET});
const od=o=>o==null?'':(o>0?'+':'−')+Math.abs(o),pc=v=>v==null?'–':(100*v).toFixed(1)+'%',size=v=>v==null?'–':v===0?'PK':String(Math.abs(v)),sg=u=>(u>0?'+':u<0?'−':'')+Math.abs(u).toFixed(2)+'u';
const RULES=[
 {k:'mv',name:'Moving cutoff',tag:'Best in backtest',bet:'1H Under',bt:'59.4%',bn:'344-235, +10.4%',fin:'1H points',
  sum:'1H Under when the first half is priced 1.2+ points above normal for the spread',
  groups:[['b2','2+ books pass'],['b1','One book passes'],['ag','Model agrees'],['dis','Model disagrees'],['s','Spread under 7'],['m','Spread 7 to 14.5'],['b','Spread 15+']],grp:a=>a<7?'s':a<15?'m':'b',
  about:'Late fouling adds second-half points in close games, so the first half is normally a smaller share of the total when the spread is small: about 46.5% in a pick’em, 47% at 10 and 47.7% at 25. The play is the 1H Under when a book’s first-half share is 1.2 points or more above that, so the cutoff is about 47.7% in a pick’em, 48.2% at 10 and 49% at 25. Backtest at these books from 2024-25 to Dec 16, 2026, counting each game once: 344-235 (59.4%), about +10.4%. By season: −0.7%, +18.3% and +7.7%. theScore’s saved lines start in 2025-26, and its own number went 112-59. By spread: under 7 went 231-159 (59.2%), 7 to 14.5 went 74-56 (56.9%) and 15+ went 39-20 (66.1%). Plays at Fanatics’ number went 84-80. The 1.2 was chosen after seeing the results, so expect less.<br><br><b>Discord:</b> a play is sent in the last 45 minutes before tip when FanDuel, BetMGM, Caesars or theScore passes on its own lines and the number is bettable. Those went 267-169 (61.2%).<br><br><b>Books passing</b> counts every book whose own lines pass, including DraftKings, bet365 and BetRivers, which can’t start a play. Plays with two or more went 110-54 (67.1%) in the backtest and plays with only one went 149-109 (57.8%). That split was found by looking back through the results, so expect less. Tracked from Dec 23, 2026.<br><br><b>Model agrees</b> means the totals model’s full-game total is under the play’s full-game total. At these books in 2024-25 and 2025-26 they went 55-37 (59.8%) when it agreed and 135-86 (61.1%) when it didn’t, so it doesn’t matter and both are still played. Tracked from Dec 23, 2026; earlier plays have no tag.'},
 {k:'h48',name:'Flat 48%',bet:'1H Under',bt:'56.1%',bn:'551-431, +4.3%',fin:'1H points',
  sum:'1H Under when the first half is 48%+ of the full-game total',
  groups:[['ag','Model agrees'],['dis','Model disagrees'],['s','Spread under 7'],['m','Spread 7 to 14.5'],['b','Spread 15+']],grp:a=>a<7?'s':a<15?'m':'b',
  about:'The original rule, kept so the moving cutoff has something to beat. When a book’s first-half total is 48% or more of its own full-game total, the play is that 1H Under. Backtest at these books from 2024-25 to Dec 16, 2026, counting each game once: 551-431 (56.1%), about +4.3%, and up in all three seasons. By spread: under 7 went 151-112 (57.4%), 7 to 14.5 went 127-109 (53.8%) and 15+ went 273-210 (56.5%).<br><br><b>Model agrees</b> means the totals model’s full-game total is under the play’s full-game total. At these books in 2024-25 and 2025-26 they went 95-75 (55.9%) when it agreed and 168-142 (54.2%) when it didn’t. Tracked from Dec 23, 2026; earlier plays have no tag.'},
 {k:'so',name:'2nd half Over',bet:'2H Over',bt:'55.1%',bn:'291-237, +3.4%',fin:'2H points',
  sum:'2H Over when the first half is 48%+ of the full-game total',
  groups:[['s','Spread under 8.5'],['b','Spread 8.5+']],grp:a=>a<8.5?'s':'b',
  about:'When a book’s first-half total is 48% or more of its full-game total, its second half is priced too low. The play is the 2H Over at that book’s pregame line. It’s the same mispricing as the 1H Under from the other side, so count them as one opinion. Backtest at FanDuel, BetMGM, Caesars and Fanatics from 2024-25 to Dec 16, 2026, counting each game once: 291-237 (55.1%), about +3.4%. It made 10% in each of the first two seasons and is down 2.9% this season. Some bad second-half lines had to be thrown out of that test, so trust it less. Graded at the final, and overtime counts.'},
 {k:'fn',name:'First number',bet:'1H Under',bt:'None',bn:'Lines not saved',fin:'1H points',
  sum:'The moving-cutoff Under at the number where it first passed, kept even if it stops passing',
  groups:[['still','Still passed at tip'],['gone','Stopped passing']],grp:()=>'',
  about:'Tests whether to bet early. Each moving-cutoff play is logged at the number and price where it first passed, up to a day before tip, and kept even if the game stops passing. The moving cutoff above uses the last number before tip, so comparing the two shows which timing is better. <b>Line move</b> is how far the middle of the books fell from then to tip, so a plus means the line moved the Under’s way. There’s no backtest because only the first and last lines of past games are saved. Betting the very first lines posted lost 4.1% (493-466).'}];
const mvd=g=>g.m0!=null&&g.cl!=null&&g.r?g.m0-g.cl:null,pm=v=>(v>0?'+':v<0?'−':'')+Math.abs(v).toFixed(1);
const moved=G=>{const x=Object.values(G).map(mvd).filter(v=>v!=null);return x.length?`${pm(x.reduce((a,b)=>a+b,0)/x.length)} on average`:'no results yet'};
const stats=(R,A,now)=>{const s=R.k==='so'?-1:1;return paperStats(A.filter(g=>g.l!=null).map(g=>{const c=g.r&&g.cl!=null?g.cl:null,p=g.pts??g.h1;return{t:g.t,r:g.r||'',u:g.pl,clv:c==null?null:(g.l-c)*s,alt:{cl:c==null?null:paperGrade((c-p)*s)},live:Date.parse(g.t)<=now,game:`${e(g.a)} @ ${e(g.h)}`,pick:`<b>${R.bet.slice(3)} ${g.l}</b> ${od(g.od)} <span class="mut">${e(g.bk)}</span>`,close:c,fin:p,fg:g.fg,sh:g.sh,sp:size(g.sp),mt:g.mt,g:[g.sp==null?'':R.grp(Math.abs(g.sp)),g.ag===1?'ag':g.ag===0?'dis':'',R.k==='fn'?(g.still?'still':'gone'):'',g.ps?(g.ps.length>1?'b2':'b1'):''],mv:mvd(g)}}),
 {main:'At your books',alt:[['cl','Vs the close','Vs close']],groups:R.groups,fin:R.fin,cols:[['Spread',b=>b.sp],['Full game',b=>b.fg],['1H share',b=>pc(b.sh)],...(R.k==='so'?[]:R.k==='fn'?[['Line move',b=>b.mv==null?null:pm(b.mv)]]:[['Model total',b=>b.mt]])]})};
const split=(G,v)=>{const x=Object.values(G).filter(g=>g.ag===v&&g.l!=null),n=c=>x.filter(g=>g.r===c).length,u=x.reduce((a,g)=>a+(g.r?g.pl||0:0),0),o=x.filter(g=>!g.r).length,d=x.length-o;return `${n('W')}-${n('L')}${n('P')?'-'+n('P'):''}`+(d?` (${sg(u)})`:'')+(o?`, ${o} open`:'')};
let last='',lastS=null,FORM=null;
// Add a moving-cutoff 1H Under to the CBB bet card (Aidan, Dec 23 2026: "give an option to add it to bet card"), from the button on a play or
// the link in its Discord message (#add1h=start~away~home~line~odds~book~full game~1H share). Only on a device connected in the Line Shop.
const LS=k=>{try{return localStorage.getItem(k)||''}catch(_){return ''}},conn=()=>LS('lineshop.cfbUrl')&&LS('lineshop.cfbKey');
const BK=['FanDuel','BetMGM','Caesars','Fanatics','theScore Bet','Novig'],AK='cbb1h:added',added=k=>{try{return (JSON.parse(LS(AK)||'{}'))[k]||''}catch(_){return ''}};
const fromHash=()=>{const m=/#add1h=(.+)$/.exec(location.hash);if(!m)return;try{const v=m[1].split('~').map(decodeURIComponent);if(v.length<8||isNaN(Date.parse(v[0])))return;FORM={link:1,t:v[0],a:v[1],h:v[2],line:v[3],odds:v[4],book:v[5]==='theScore'?'theScore Bet':v[5],fg:v[6],sh:v[7],u:'0.5'}}catch(_){}};
const fkey=f=>f.t+'|'+f.a+'|'+f.h;
const formHtml=f=>{const done=added(fkey(f)),st=Date.parse(f.t)<=Date.now();
 return `<div class="hv-f">${done?`<span class="hv-i" style="margin:0">On your card: ${e(done)}</span>`:''}${st?'<span class="hv-i" style="margin:0">This game has started.</span>':''}
 <label>Book<select data-f="book">${[...new Set([...BK,f.book])].map(b=>`<option${b===f.book?' selected':''}>${e(b)}</option>`).join('')}</select></label>
 <div><label>1H Under<input data-f="line" inputmode="decimal" value="${e(f.line)}"></label><label>Odds<input data-f="odds" value="${e(f.odds)}"></label><label>To win<select data-f="u">${['0.5','1'].map(u=>`<option value="${u}"${u===f.u?' selected':''}>${u}u</option>`).join('')}</select></label></div>
 <div><button type="button" class="hv-b" data-hv="save">Save to card</button><button type="button" class="hv-b" data-hv="cancel">Cancel</button></div>${f.msg?`<span class="hv-i" role="status" style="margin:0">${e(f.msg)}</span>`:''}</div>`};
const linkBox=()=>FORM&&FORM.link?`<div class="hv-c top1" id="add1h" style="margin:0 0 18px"><div class="hv-d">${dtm(FORM.t)} ET</div><div class="hv-m">Add to bet card: ${e(FORM.a)} @ ${e(FORM.h)}</div>${conn()?formHtml(FORM):'<div class="hv-i">This browser isn’t connected to your card. Open the link in the browser you use for the Line Shop.</div>'}</div>`:'';
const again=()=>{const s=lastS;last='';if(s)draw(s)};
const addBtn=(i,m,g)=>{if(!conn()||Date.parse(m.t)<=Date.now())return '';const k=(m.t+'|'+(g.as||g.a)+'|'+(g.hs||g.h)),d=added(k);if(FORM&&!FORM.link&&FORM.i===i)return formHtml(FORM);return (d?`<div class="hv-i" style="margin:6px 0 0">On your card: ${e(d)}</div>`:'')+`<button type="button" class="hv-b" data-hv="open" data-i="${e(i)}">${d?'Add again':'Add to card'}</button>`};
el.addEventListener('input',ev=>{const k=ev.target.dataset&&ev.target.dataset.f;if(k&&FORM)FORM[k]=ev.target.value});
el.addEventListener('click',async ev=>{const b=ev.target.closest('button[data-hv]');if(!b)return;const w=b.dataset.hv;
 if(w==='open'){const g=lastS?.mv?.games?.[b.dataset.i];if(!g)return;const q=g.now&&g.now.ok!==false&&g.now.l!=null?g.now:g;FORM={i:b.dataset.i,t:g.t,a:g.as||g.a,h:g.hs||g.h,line:String(q.l),odds:(q.od>0?'+':'')+q.od,book:q.bk==='theScore'?'theScore Bet':q.bk,fg:q.fg,sh:(100*q.sh).toFixed(1),u:'0.5'};again();return}
 if(w==='cancel'){if(FORM&&FORM.link)history.replaceState(null,'',location.pathname+location.search);FORM=null;again();return}
 const f=FORM;if(!f)return;const line=parseFloat(f.line),o=parseFloat(String(f.odds).replace('−','-')),u=+f.u||.5,say=m=>{f.msg=m;again()};
 if(!(line>=40&&line<=110)||isNaN(o)||Math.abs(o)<100)return say('Enter the 1st half total (e.g. 72.5) and American odds (e.g. -110).');
 b.disabled=true;b.textContent='Saving…';
 const ds=new Intl.DateTimeFormat('en-CA',{timeZone:ET}).format(new Date(f.t)).replace(/-/g,''),os=(o>0?'+':'')+o,risk=u*(o<0?-o/100:100/o);
 try{const v=await (await fetch(LS('lineshop.cfbUrl'))).json();if(!v||!v.cbb)throw new Error('update your Apps Script first');
  const r=await fetch(LS('lineshop.cfbUrl'),{method:'POST',body:JSON.stringify({sport:'ncaab',key:LS('lineshop.cfbKey'),date:ds,kickoff:tm(f.t),matchup:`${f.a} at ${f.h}`,away:f.a,home:f.h,bet:`1H Under ${line}`,type:'1H total',side:'Under',line:String(line),odds:os,book:f.book,note:`risk ${risk.toFixed(2)}u to win ${u.toFixed(2)}u`,
   why:`1st half Under, moving cutoff. The first half was priced at ${f.sh}% of the ${f.fg} full-game total, too high for the spread. These went 267-169 (61.2%) in the backtest. Graded on first-half points only.`})}),j=await r.json();
  if(!j.ok)throw new Error(j.error||'not added');
  try{const m=JSON.parse(LS(AK)||'{}');m[fkey(f)]=`1H Under ${line} ${os} ${f.book}, ${u}u`;localStorage.setItem(AK,JSON.stringify(m))}catch(_){}
  if(f.link){f.msg=j.duplicate?'Already on your card.':'Saved to your card.';again()}else{FORM=null;again()}
 }catch(err){say('Not saved: '+err.message+'. Try again.')}});
function draw(S){
 lastS=S;
 const now=Date.now(),D={h48:S.games||{},mv:S.mv?.games||{},so:S.so?.games||{},fn:S.fn?.games||{}},rec={h48:S.rec,mv:S.mv?.rec,so:S.so?.rec,fn:S.fn?.rec};
 // one card a game: every rule's open play on it, with rules that share the same number on one line
 const M={};for(const R of RULES)for(const[i,g]of Object.entries(D[R.k]))if(!g.r&&Date.parse(g.t)>now-4*36e5){const m=M[i]||={i,t:g.t,h:g.h,a:g.a,v:[]};m.v.push([R,g])}
 const L=Object.values(M).sort((a,b)=>a.t.localeCompare(b.t)),sig=S.updated+'|'+L.filter(m=>Date.parse(m.t)<=now).length;if(sig===last)return;last=sig;
 const play=m=>{const lines={};for(const[R,g]of m.v){const n=g.now||{},ok=g.l!=null,key=[R.bet,ok?g.l:n.l,ok?g.od:n.od,ok?g.bk:n.bk,ok].join('|');(lines[key]||={R,g,n,ok,tags:[]}).tags.push(R)}
  const w=m.v[0][1],f=w.l!=null?w:(w.now||{}),mv=D.mv&&m.v.find(x=>x[0].k==='mv'),nm=mv&&(mv[1].nm??mv[1].now?.nm),md=m.v.map(x=>x[1]).find(g=>g.mt!=null),up=Date.parse(m.t)>now;
  return `<div class="hv-c"><div class="hv-d">${up?'':'Started '}${dtm(m.t)} ET</div><div class="hv-m">${e(m.a)} @ ${e(m.h)}</div><div class="hv-i">Spread ${size(w.sp??f.sp)}, total ${f.fg??'–'}. First half ${m.v[0][0].k==='fn'?'was':'is'} ${pc(f.sh)} of it${m.v[0][0].k==='fn'?' when it first passed':''}${nm==null?'':` (normal ${pc(nm)})`}.</div>${md?`<div class="hv-i">Model total ${md.mt}, ${md.ag===1?'likes the Under':md.ag===0?'likes the Over':'same as the line'}.</div>`:''}`
  +Object.values(lines).map(x=>`<div class="hv-l">${x.ok?`<b>${x.R.bet} ${x.g.l} ${od(x.g.od)}</b> <span class="bk">${e(x.g.bk)}</span>${up&&x.n.l!=null&&(x.n.l!==x.g.l||x.n.od!==x.g.od||x.n.bk!==x.g.bk)?`<div class="hv-i" style="margin:2px 0 0">Best now ${x.n.l} ${od(x.n.od)} ${e(x.n.bk)}</div>`:''}`:`<b>${x.R.bet}</b> <span class="bk">too expensive: ${x.n.l} ${od(x.n.od)} ${e(x.n.bk)}</span>`}<div class="hv-t">${x.tags.map(R=>`<span class="${R.k==='mv'?'mv':''}">${R.name}</span>`).join('')}${x.tags.some(R=>R.k==='mv'||R.k==='h48')&&x.g.ag===1?'<span class="ag">Model agrees</span>':''}${x.tags.some(R=>R.k==='mv')&&(D.mv[m.i]?.ps||[]).length?`<span class="${D.mv[m.i].ps.length>1?'ag':''}">${D.mv[m.i].ps.length>1?D.mv[m.i].ps.length+' books pass':'1 book passes'}: ${D.mv[m.i].ps.map(e).join(', ')}</span>`:''}</div>${x.ok&&x.tags.some(R=>R.k==='mv')?addBtn(m.i,m,D.mv[m.i]):''}</div>`).join('')+'</div>'};
 const shut=k=>{try{return localStorage.getItem('pfold:'+location.pathname.split('/').pop()+':hv-'+k)!=='1'}catch(_){return true}};
 el.innerHTML='<h3 style="margin:22px 0 4px">1st and 2nd half totals (paper tracked)</h3>'
 +`<p class="mut no-fold">Four paper rules on first halves priced too high. FanDuel, BetMGM, Caesars, Fanatics or theScore has to start each play. 1H Unders then take the best number at any of those books or Novig, −130 or better, sized to win 1 unit. Moving-cutoff plays go to Discord near tip when bettable. Backtests don’t include Novig.${S.err_nv?' <b class="neg">Novig’s prices couldn’t be read on the last check.</b>':''} First halves are graded at halftime.${S.updated?` Checked ${tm(S.updated)} ET.`:''}${S.err||S.err_more?' <b class="neg">The last check had a problem reading lines.</b>':''}</p>`
 +'<div class="hv-r">'+RULES.map(R=>{const r=rec[R.k]||{w:0,l:0,p:0,u:0},n=r.w+r.l,o=Object.values(D[R.k]).filter(g=>g.l!=null&&!g.r).length;return `<div class="hv-c${R.k==='mv'?' top1':''}"><div class="hv-n"><span>${R.name}</span>${R.tag?`<small>${R.tag}</small>`:''}</div><div class="hv-w">${R.sum}</div><div class="hv-g"><div><b>${R.bt}</b><span>Backtest<br>${R.bn}</span></div><div><b class="${r.u>0?'pos':r.u<0?'neg':''}">${r.w}-${r.l}${r.p?'-'+r.p:''}</b><span>Live paper record<br>${n?`${(100*r.w/n).toFixed(1)}%, ${sg(r.u)}`:'No results yet'}${o?`, ${o} open`:''}</span></div></div>${R.k==='so'?'':R.k==='fn'?`<div class="hv-a">Line move to tip <b>${moved(D.fn)}</b></div>`:`<div class="hv-a">Model agrees <b>${split(D[R.k],1)}</b><br>Model disagrees <b>${split(D[R.k],0)}</b></div>`}</div>`}).join('')+'</div>'
 +`<p class="hv-h">Plays today and tomorrow</p>`+linkBox()+(L.length?`<div class="hv-p">${L.map(play).join('')}</div>`:'<p class="mut no-fold">No plays in the games left today and tomorrow.</p>')
 +RULES.map(R=>`<div class="hv-s${shut(R.k)?' pf-shut':''}" data-pfold="hv-${R.k}"><h3>${R.name}: results</h3><p class="mut">${R.about}</p>${stats(R,Object.values(D[R.k]),now)}<p class="mut no-fold">Close = the middle of the books’ last pregame ${R.k==='so'?'2nd':'1st'} half totals.</p></div>`).join('');
}
async function load(){try{const r=await fetch('https://raw.githubusercontent.com/23aatrain/prop-card/cbb-halves-data/halves.json?t='+Math.floor(Date.now()/3e5),{cache:'no-store'});if(!r.ok)throw 0;const j=await r.json();if(FORM&&last&&el.contains(document.activeElement)){lastS=j;return}   // don't redraw while he's typing in the add form
draw(j)}catch(_){if(!last)el.innerHTML='<h3 style="margin:22px 0 4px">1st and 2nd half totals (paper tracked)</h3><p class="mut">The plays couldn’t be loaded. Try again in a few minutes.</p>'}}
fromHash();addEventListener('hashchange',()=>{fromHash();again();document.getElementById('add1h')?.scrollIntoView({block:'center'})});
load().then(()=>{if(FORM)setTimeout(()=>document.getElementById('add1h')?.scrollIntoView({block:'center'}),400)});setInterval(load,3e5);
})();
