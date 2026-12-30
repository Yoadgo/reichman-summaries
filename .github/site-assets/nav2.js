/* Navigation v2: course rail + course tree (desktop), position bar + sheet (phone).
   Built by build_site.py (nav2_*) when the course is turned on with NAV2=...
   The page's own content is untouched: this file hides the old top bar, tabs and chips,
   and drives the summary's panes, topics and "learned" buttons from the tree. */
(function(){
'use strict';
var me=document.currentScript,ROOT=me.dataset.root||'',PAGE=me.dataset.page,CU=me.dataset.u;
var dataEl=document.getElementById('x2-data');if(!dataEl)return;
var D=JSON.parse(dataEl.textContent),C=D.c;
function $(s,r){return (r||document).querySelector(s);}
function $$(s,r){return [].slice.call((r||document).querySelectorAll(s));}
function esc(s){return String(s==null?'':s).replace(/[&<>"]/g,function(c){return {'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c];});}
function dec(p){try{return decodeURIComponent(p);}catch(e){return p;}}
function get(k,st){try{return JSON.parse((st||localStorage).getItem(k)||'null');}catch(e){return null;}}
function put(k,v,st){try{(st||localStorage).setItem(k,JSON.stringify(v));}catch(e){}}
function href(u){return ROOT+u;}
function today(){var d=new Date();return d.getFullYear()+'-'+('0'+(d.getMonth()+1)).slice(-2)+'-'+('0'+d.getDate()).slice(-2);}
var H=document.documentElement;H.classList.add('x2');if(PAGE==='home')H.classList.add('x2-hm');
var MOB=matchMedia('(max-width:699.98px)'),TAB=matchMedia('(min-width:700px) and (max-width:1099.98px)');

/* ---------- icons ---------- */
function sv(d,w){return '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="'+(w||1.8)+'" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">'+d+'</svg>';}
var I={home:sv('<path d="M4 11 12 4l8 7v9h-5v-6H9v6H4z"/>'),srch:sv('<circle cx="11" cy="11" r="7"/><path d="m20 20-4-4"/>',2),
  grid:sv('<rect x="4" y="4" width="7" height="7" rx="1.5"/><rect x="13" y="4" width="7" height="7" rx="1.5"/><rect x="4" y="13" width="7" height="7" rx="1.5"/><rect x="13" y="13" width="7" height="7" rx="1.5"/>'),
  az:sv('<path d="M5 5h10a4 4 0 0 1 4 4v10H9a4 4 0 0 1-4-4zM9 10h6M9 14h4"/>'),code:sv('<path d="m8 8-4 4 4 4M16 8l4 4-4 4M13 6l-2 12"/>'),
  doc:sv('<path d="M14 3H7a1 1 0 0 0-1 1v16a1 1 0 0 0 1 1h10a1 1 0 0 0 1-1V7zM14 3v4h4M9 12h6M9 16h6"/>'),list:sv('<path d="M4 6h16M4 12h16M4 18h10"/>'),brief:sv('<path d="M4 6h16M4 12h10M4 18h6"/>'),
  src:sv('<path d="M4 5h7a3 3 0 0 1 3 3v12a2 2 0 0 0-2-2H4zM20 5h-4"/>'),chk:sv('<path d="m5 12 5 5 9-10"/>'),
  moon:sv('<path d="M20 14A8 8 0 1 1 10 4a6 6 0 0 0 10 10z"/>'),side:sv('<rect x="3.5" y="5" width="17" height="14" rx="2.5"/><path d="M14.5 5v14"/>'),
  print:sv('<path d="M6 9V3h12v6M6 18H4v-7h16v7h-2M8 14h8v7H8z"/>'),more:'<svg viewBox="0 0 24 24" fill="currentColor" aria-hidden="true"><circle cx="5" cy="12" r="1.7"/><circle cx="12" cy="12" r="1.7"/><circle cx="19" cy="12" r="1.7"/></svg>',
  back:sv('<path d="m9 6 6 6-6 6"/>',2),task:sv('<path d="M8 4h8M9 4a1 1 0 0 0-1 1v1h8V5a1 1 0 0 0-1-1M6 6h12v14H6zM9 12l2 2 4-4"/>'),next:sv('<path d="m15 6-6 6 6 6"/>',2),x:sv('<path d="M6 6l12 12M18 6 6 18"/>',2)};
function glyph(g){return sv(D.glyphs[g]||'',1.7);}

/* ---------- what this browser saved (same keys as the summaries and site.js) ---------- */
var BASE=dec(new URL(ROOT||'./',location.href).pathname),learned={};
try{for(var i=0;i<localStorage.length;i++){var k=localStorage.key(i);if(k.indexOf('sum:')===0){var p=dec(k.slice(4));if(p.indexOf(BASE)===0)learned[p.slice(BASE.length)]=(get(k)||{}).learned||{};}}}catch(e){}
var visits=get('x-visits')||{},first=get('x-first')||today();
function nLearned(u){var m=learned[dec(u)]||{},n=0;for(var k in m)if(m[k])n++;return n;}
function isNew(x){var v=visits[dec(x.u)];if(!x.upd)return false;return v?x.upd>v.d:x.upd>first;}
function mark(x){if(x.u===CU)return '';var n=nLearned(x.u);if(x.tot&&n>=x.tot)return '<span class="x2-ok" title="נלמד">✓</span>';
  if(isNew(x))return '<span class="x2-dot" title="'+(visits[dec(x.u)]?'עודכן מאז הביקור':'חדש')+'"></span>';return '';}

/* ---------- the tree model ---------- */
var all=[];D.units.forEach(function(u){all.push(u);(u.kids||[]).forEach(function(k){k.par=u;all.push(k);});});
D.loose.forEach(function(k){all.push(k);});D.tasks=D.tasks||[];D.tasks.forEach(function(u){all.push(u);(u.kids||[]).forEach(function(k){k.par=u;all.push(k);});});D.pages=D.pages||[];D.pages.forEach(function(k){all.push(k);});
var cur=all.filter(function(x){return x.u===CU;})[0]||null;
var curUnit=cur?(cur.par||cur):null;
var pos=D.order.indexOf(CU),nextU=pos>=0?D.order[pos+1]:null,prevU=pos>0?D.order[pos-1]:null;
function byU(u){return all.filter(function(x){return x.u===u;})[0];}
function label(x){return (x.tag?x.tag+' · ':x.n?'שיעור '+x.n+' · ':'')+x.t;}

/* ---------- state of this page ---------- */
var S={pane:null,id:null};
var MEM='x2:'+CU;
function panes(){return $$('main .pane');}
function activePane(){var p=$('main .pane.on');return p?p.id:null;}
function partOf(pid){return cur&&cur.parts.filter(function(p){return p.p===pid;})[0];}
function selectPane(pid){var el=document.getElementById(pid);if(!el||!el.classList.contains('pane'))return false;
  panes().forEach(function(p){p.classList.toggle('on',p===el);});
  $$('.tabs [data-pane]').forEach(function(t){t.setAttribute('aria-selected',t.dataset.pane===pid?'true':'false');});
  S.pane=pid;H.classList.toggle('x2-wide',PAGE==='course'&&pid!=='ov'&&pid!=='p-syl');H.classList.toggle('x2-syl',pid==='p-syl');H.classList.toggle('x2-wb',PAGE==='summary'&&pid==='p-overview');return true;}
function topOfContent(){var t=$('main .pane.on');if(!t)return 0;var y=t.getBoundingClientRect().top+scrollY-(MOB.matches?64:28);return Math.max(0,y);}
function go(id,smooth){var el=document.getElementById(id);if(!el)return false;var pane=el.closest('.pane');if(pane)selectPane(pane.id);
  for(var d=el;d;d=d.parentElement&&d.parentElement.closest('details')){if(d.tagName==='DETAILS')d.open=true;}
  requestAnimationFrame(function(){var y=el.getBoundingClientRect().top+scrollY-(MOB.matches?64:24);scrollTo({top:y,behavior:smooth?'smooth':'auto'});
    el.classList.add('x2-flash');setTimeout(function(){el.classList.remove('x2-flash');},1600);});
  S.id=id;return true;}

/* ---------- render ---------- */
function learnedHere(id){var b=$('.learned[data-topic="'+id+'"]');return b&&b.getAttribute('aria-pressed')==='true';}
function outRows(part,live){
  return '<div class="x2-sub"><div class="x2-out">'+part.it.map(function(it,i){
    var h=live?'#'+it[0]:href(cur&&cur.par&&!live?cur.par.u:'')+'#'+it[0];
    var lab=part.kind==='c'?esc(it[1])+(it[2]?'<em dir="ltr">'+esc(it[2])+'</em>':''):part.kind==='k'?'<b class="x2-mono" dir="ltr">'+esc(it[1])+'</b>':esc((it[2]||i+1)+'. '+it[1]);
    var ok=live&&part.kind==='s'&&learnedHere(it[0])?'<em class="x2-ok">✓</em>':'';
    return '<a href="'+h+'" data-id="'+esc(it[0])+'" class="'+(live&&S.id===it[0]?'on':'')+'">'+'<span>'+lab+'</span>'+ok+'</a>';}).join('')+'</div></div>';}
function partsBlock(x,live){
  if(!x.parts.length)return '';
  var openP=live?S.pane:null;
  if(x.parts.length===1&&live)return outRows(x.parts[0],true);
  return x.parts.map(function(p){
    var h=live?'#'+p.p:href(x.u)+'#'+p.p,act=live&&openP===p.p;
    return '<a class="x2-tn x2-l2 x2-pt'+(act?' act':'')+'" href="'+h+'" data-pane="'+(live?p.p:'')+'">'+I[p.ic]+'<span class="x2-t">'+esc(p.t)+'</span><span class="x2-e">'+esc(p.n)+'</span></a>'+(act&&p.it.length?outRows(p,true):'');}).join('');}
function kidRow(k){var on=k.u===CU;
  return '<a class="x2-tn x2-l2'+(on?' on':'')+'" href="'+href(k.u)+'"'+(on?' aria-current="page"':'')+'><span class="x2-k'+(k.k==='reading'?' r':k.k==='guide'?' f':'')+'">'+esc(k.tag)+'</span><span class="x2-t">'+esc(k.t)+'</span><span class="x2-e">'+mark(k)+'</span></a>'+
    (on?'<div class="x2-kid">'+partsBlock(k,true)+'</div>':'');}
function unitHTML(u){var on=u.u===CU,isCur=u===curUnit,kids=u.kids||[];
  var h='<div class="x2-unit'+(isCur?' cur':'')+'"><a class="x2-tn x2-l1'+(on?' on':'')+'" href="'+href(u.u)+'"'+(on?' aria-current="page"':'')+'><i>'+esc(u.n||'·')+'</i><span class="x2-t">'+esc(u.tag&&!u.n?u.tag+' · '+u.t:u.t)+'</span><span class="x2-e">'+mark(u)+'</span>'+((isCur||kids.length)?'<span class="x2-chev" role="button" aria-label="הצגה והסתרה של תוכן השיעור"></span>':'')+'</a>';
  if(isCur||kids.length){h+='<div class="x2-kid">'+(isCur?partsBlock(u,on):'')+kids.map(kidRow).join('')+'</div>';}
  return h+'</div>';}
/* an assignment (מטלה): its row shows the due date and the days left; its kids are the guidelines PDF and its readings */
function dueLbl(iso){if(!iso)return '';var n=dayGap(iso),p=iso.split('-');
  var w=n<0?'עבר':n===0?'היום':n===1?'מחר':'עוד '+n+' ימים';return '<span class="x2-due'+(n>=0&&n<=3?' soon':n<0?' past':'')+'" title="'+esc(+p[2]+'.'+(+p[1])+'.'+p[0])+'">'+esc(+p[2]+'.'+(+p[1]))+' · '+w+'</span>';}
function taskHTML(u){var on=u.u===CU,isCur=u===curUnit,kids=u.kids||[];
  return '<div class="x2-unit x2-task'+(isCur?' cur':'')+'"><a class="x2-tn x2-l1'+(on?' on':'')+'" href="'+href(u.u)+'"'+(on?' aria-current="page"':'')+'><i>'+I.task+'</i><span class="x2-t">'+esc(u.t)+'</span><span class="x2-e">'+dueLbl(u.due)+'</span></a>'+
    (kids.length?'<div class="x2-kid">'+kids.map(kidRow).join('')+'</div>':'')+'</div>';}
/* lessons that were, the next one, and future ones (22.12). A lesson with no summary comes from D.sched (number + date).
   A summary whose lesson is still ahead (written early from the slides) stays with the future ones, as a link. */
var NOW=today();
function dm(iso){var p=iso.split('-');return (+p[2])+'.'+(+p[1]);}
function dayGap(iso){return Math.round((new Date(iso+'T12:00:00')-new Date(NOW+'T12:00:00'))/864e5);}
function dayLbl(iso){var g=dayGap(iso);return g===0?'היום':g===1?'מחר':dm(iso);}
function lessonNo(x){return +String(x.n).split('–')[0]||0;}
var LS=(function(){var sc=D.sched||[],past=[],ahead=[],rest=[],has=sc.length||D.units.some(function(u){return u.d;});
  D.units.forEach(function(u){if(u.k!=='lesson')rest.push(u);else(u.d&&u.d>NOW?ahead:past).push(u);});
  var any=D.units.some(function(u){return u.k==='lesson';});
  sc.forEach(function(s){if(s.d>=NOW)ahead.push(s);else if(any)past.push(s);});
  past.sort(function(a,b){return lessonNo(a)-lessonNo(b);});ahead.sort(function(a,b){return a.d<b.d?-1:a.d>b.d?1:0;});
  return {has:has,rest:rest,past:past,next:ahead[0]||null,later:ahead.slice(1)};})();
function schedRow(a,b,cls,e){var n=b.n>a.n?a.n+'–'+b.n:a.n;
  return '<div class="x2-unit x2-sc '+cls+'"><div class="x2-tn x2-l1"><i><bdi dir="ltr">'+esc(n)+'</bdi></i><span class="x2-t">'+esc(b!==a&&a.x&&a.t?a.t:b!==a||!a.t?(b!==a?'שיעורים ':'שיעור ')+n:a.t)+'</span><span class="x2-e x2-sd">'+esc(e)+'</span></div></div>';}
function aheadRow(x,cls){if(x.u)return unitHTML(x).replace('x2-unit','x2-unit '+cls).replace('<span class="x2-e">','<span class="x2-e x2-sd">'+dayLbl(x.d)+' ');return schedRow(x,x,cls,dayLbl(x.d));}
function lessonsHTML(){
  if(!LS.has)return D.units.length?'<div class="x2-tg">שיעורים</div>'+D.units.map(unitHTML).join(''):'';
  var h=LS.rest.map(unitHTML).join(''),i=0,P=LS.past;
  if(P.length)h+='<div class="x2-tg">שיעורים שהיו</div>';
  while(i<P.length){if(P[i].u){h+=unitHTML(P[i]);i++;continue;}
    var j=i;while(j+1<P.length&&!P[j+1].u&&P[j+1].n===P[j].n+1&&!P[j+1].x===!P[i].x&&(!P[i].x||P[j+1].t===P[i].t))j++;h+=schedRow(P[i],P[j],'was',P[i].x?'אין מה לסכם':'אין סיכום');i=j+1;}
  if(LS.next)h+='<div class="x2-tg x2-tgn">השיעור הבא</div>'+aheadRow(LS.next,'nx');
  if(LS.later.length)h+='<div class="x2-tg">שיעורים עתידיים</div>'+LS.later.map(function(x){return aheadRow(x,'fut');}).join('');
  return h;}
function courseProgress(){var n=0,t=0;all.forEach(function(x){t+=x.tot||0;n+=Math.min(nLearned(x.u)+(x.u===CU?0:0),x.tot||0);});return {n:n,t:t};}
function tile(r,on){return '<a class="x2-cr'+(on?' on':'')+'" href="'+href(r.u)+'" title="'+esc(r.name)+'" style="--h:'+r.h+'"'+(on?' aria-current="true"':'')+'><span class="x2-tile">'+glyph(r.g)+'</span><small>'+esc(r.s)+'</small></a>';}
function treeHTML(){
  var pr=courseProgress();
  var h='<div class="x2-chead" style="--h:'+C.h+'"><span class="x2-tile fill">'+glyph(C.g)+'</span><div><b>'+esc(C.name)+'</b><small>'+esc([C.lect,pr.n?Math.round(100*pr.n/pr.t)+'% נלמד':''].filter(Boolean).join(' · '))+'</small></div></div>';
  h+=C.links.map(function(l){var on=PAGE==='course'&&S.pane===l.id;
    return '<a class="x2-tn x2-lk'+(on?' on':'')+'" href="'+(PAGE==='course'?'':href(C.u))+'#'+l.id+'" data-cpane="'+l.id+'">'+I[l.ic]+'<span class="x2-t">'+esc(l.t)+'</span>'+(l.n?'<span class="x2-e">'+esc(l.n)+'</span>':'')+'</a>';}).join('');
  h+=D.pages.map(function(k){var on=k.u===CU;
    return '<a class="x2-tn x2-lk'+(on?' on':'')+'" href="'+href(k.u)+'"'+(on?' aria-current="page"':'')+'>'+I.list+'<span class="x2-t">'+esc(k.t)+'</span></a>'+(on&&k.parts.length?'<div class="x2-unit cur"><div class="x2-kid">'+partsBlock(k,true)+'</div></div>':'');}).join('');
  if(D.tasks.length)h+='<div class="x2-tg">מטלות ועבודות</div>'+D.tasks.map(taskHTML).join('');
  h+=lessonsHTML();
  if(D.loose.length)h+='<div class="x2-tg">כללי לקורס</div><div class="x2-unit'+(curUnit&&!curUnit.par&&D.loose.indexOf(curUnit)>=0?' cur':'')+'"><div class="x2-kid x2-loose">'+D.loose.map(kidRow).join('')+'</div></div>';
  return h;}
var aside=document.createElement('aside');aside.className='x2-pane';aside.id='x2';aside.setAttribute('aria-label','ניווט בקורס');
function railHTML(){
  return '<nav class="x2-rail" aria-label="קורסים">'+
    '<a class="x2-rb x2-home" href="'+ROOT+'index.html" title="דף הבית (g)" aria-label="דף הבית">'+I.home+'</a>'+
    '<button class="x2-rb" type="button" data-x-search data-scope="'+(PAGE==='summary'?'here':esc(C.name))+'" title="חיפוש (⌘K)" aria-label="חיפוש">'+I.srch+'</button>'+
    '<span class="x2-acc" id="x2-acc"></span>'+
    '<button class="x2-rb x2-fsb" type="button" data-a="view" title="תצוגה: גודל טקסט, מצב, הדפסה" aria-label="תצוגה" aria-haspopup="dialog"><span aria-hidden="true">A<small>a</small></span></button>'+
    '<button class="x2-rb x2-foldb" type="button" data-a="fold" title="הסתרת העץ" aria-label="הסתרת העץ">'+I.side+'</button>'+
    '<hr class="x2-hr">'+
    '<div class="x2-crs">'+D.rail.map(function(r){return tile(r,r.name===C.name);}).join('')+'</div></nav>';}
function mhHTML(){return '<div class="x2-mh"><button type="button" class="x2-mc" data-a="courses" aria-label="החלפת קורס"><span class="x2-tile fill" style="--h:'+C.h+'">'+glyph(C.g)+'</span><span class="x2-mn"><b>'+esc(C.name)+'</b><small>החלפת קורס <i aria-hidden="true">▾</i></small></span></button>'+
  '<a class="x2-mb" href="'+ROOT+'index.html" aria-label="דף הבית">'+I.home+'</a><span id="x2-macc"></span><button type="button" class="x2-mb" data-a="close" aria-label="סגירה">'+I.x+'</button></div>'+
  '<div class="x2-cs">'+D.rail.map(function(r){return '<a class="x2-cr2'+(r.name===C.name?' on':'')+'" href="'+href(r.u)+'" style="--h:'+r.h+'"><span class="x2-tile">'+glyph(r.g)+'</span><span>'+esc(r.name)+'</span></a>';}).join('')+'</div>';}
function footHTML(){return '';}
var treeBox;
function render(keepScroll){
  var st=treeBox?treeBox.scrollTop:0;
  if(!aside.firstChild){aside.innerHTML='<div class="x2-grab" aria-hidden="true"><i></i></div>'+mhHTML()+railHTML()+'<div class="x2-tc"><div class="x2-tree"></div>'+footHTML()+'</div>';treeBox=$('.x2-tree',aside);}
  treeBox.innerHTML=treeHTML();
  document.dispatchEvent(new Event('x2-tree'));   /* align.js מחזיר לראש העץ את כרטיס היישור קו */
  if(keepScroll)treeBox.scrollTop=st;else{var on=$('.x2-out a.on',treeBox)||$('.x2-tn.on',treeBox)||$('.x2-pt.act',treeBox);if(on)on.scrollIntoView({block:'nearest'});}
  paintFoot();paintPos();paintView();}
function paintFoot(){var al=$('.x2-all',aside);if(al)al.hidden=false;var b=$('[data-a="brief"]',aside);if(b)b.setAttribute('aria-pressed',document.body.classList.contains('brief'));
  var r=$('[data-a="src"]',aside),rs=$('.refsw');if(r&&rs)r.setAttribute('aria-pressed',rs.getAttribute('aria-pressed')==='true'||rs.classList.contains('on'));}

/* ---------- scroll spy: the green "you are here" line ---------- */
function spy(){
  if(PAGE!=='summary'||!cur)return;var part=partOf(S.pane)||(cur.parts.length===1?cur.parts[0]:null);if(!part)return;
  var best=null;part.it.forEach(function(it){var el=document.getElementById(it[0]);if(el&&el.offsetParent&&el.getBoundingClientRect().top<150)best=it[0];});
  if(!best&&part.it[0])best=null;
  if(best!==S.id){S.id=best;$$('.x2-out a',aside).forEach(function(a){var on=a.dataset.id===best;a.classList.toggle('on',on);
    if(on&&treeBox&&!MOB.matches){var r=a.getBoundingClientRect(),b=treeBox.getBoundingClientRect();if(r.top<b.top+40||r.bottom>b.bottom-40)a.scrollIntoView({block:'nearest'});}});
    paintPos();}
  saveMem();}
var memT=null;function saveMem(){clearTimeout(memT);memT=setTimeout(function(){put(MEM,{p:S.pane,id:S.id,y:scrollY,o:openTopics()},sessionStorage);},250);}
/* content cards (details.topic) start closed (יועד 16.12). They open only when he opens one himself, when a tree row or link
   points into one, or when he comes back to this page in the same session (the cards he had open come back open). */
function openTopics(){return $$('main details.topic[open]').map(function(d){return d.id;}).filter(Boolean);}
function openUp(el){for(var d=el;d;d=d.parentElement&&d.parentElement.closest('details')){if(d.tagName==='DETAILS')d.open=true;}}
document.addEventListener('toggle',function(e){if(e.target.matches&&e.target.matches('details.topic'))saveMem();},true);

/* ---------- phone: top bar, position bar, sheet ---------- */
var mtop=document.createElement('header');mtop.className='x2-mtop';
mtop.innerHTML='<a class="x2-mb" href="'+(PAGE==='course'?ROOT+'index.html':href(C.u))+'" aria-label="'+(PAGE==='course'?'לדף הבית':'לעמוד הקורס')+'">'+I.back+'</a><b>'+esc(PAGE==='course'?C.name:(cur?label(cur):C.name))+'</b>'+
  '<button class="x2-mb" type="button" data-x-search data-scope="'+(PAGE==='summary'?'here':esc(C.name))+'" aria-label="חיפוש">'+I.srch+'</button>';
mtop.addEventListener('click',function(e){if(e.target.closest('b'))scrollTo({top:0,behavior:'smooth'});});
if(PAGE==='home'){mtop.innerHTML='<b>סיכומי לימודים</b><button class="x2-mb" type="button" data-x-search data-scope="" aria-label="חיפוש">'+I.srch+'</button>'+
  '<button class="x2-mb x2-fsb" type="button" data-a="view" aria-label="תצוגה"><span aria-hidden="true">A<small>a</small></span></button><span id="x2-hacc"></span>';}
var mpos=document.createElement('nav');mpos.className='x2-pos';mpos.setAttribute('aria-label','מיקום בקורס');
mpos.innerHTML='<i class="x2-pbar"><b></b></i><button type="button" class="x2-tocb" data-a="tree" aria-label="תוכן הקורס">'+I.list+'<span>תוכן</span></button><button type="button" class="x2-where" data-a="tree" tabindex="-1" aria-hidden="true"><span class="x2-wt"><b></b><small></small></span></button><button type="button" class="x2-mb x2-fsb" data-a="view" aria-label="תצוגה"><span aria-hidden="true">A<small>a</small></span></button>';
function paintPos(){var b=$('.x2-wt b',mpos),s=$('.x2-wt small',mpos);if(!b)return;
  var part=PAGE==='summary'&&cur&&(partOf(S.pane)||cur.parts[0]),it=part&&S.id&&part.it.filter(function(x){return x[0]===S.id;})[0];
  b.textContent=it?(part.kind==='s'?(it[2]||'')+(it[2]?'. ':'')+it[1]:it[1]):(part?part.t:(PAGE==='course'?((C.links.filter(function(l){return l.id===S.pane;})[0]||{}).t||'עמוד הקורס'):C.name));
  s.textContent=PAGE==='course'?C.name:(cur?label(cur):'');}
function progress(){var h=document.documentElement.scrollHeight-innerHeight;var b=$('.x2-pbar b',mpos);if(b)b.style.width=(h>0?Math.min(100,scrollY/h*100):0)+'%';}
var scrim=document.createElement('div');scrim.className='x2-scrim';
var tools=document.createElement('div');tools.className='x2-tools';tools.setAttribute('role','dialog');tools.setAttribute('aria-label','כלים');
function seg(items,cur){return '<span class="x2-seg">'+items.map(function(x){return '<button type="button" data-a="'+x[0]+'" aria-pressed="'+(x[0]===cur)+'">'+x[1]+'</button>';}).join('')+'</span>';}
function themeMode(){var t=null;try{t=localStorage.getItem('sum-theme');}catch(e){}return t==='dark'?'th-night':t==='light'?'th-day':'th-auto';}
function setTheme(m){var r=H;try{if(m==='th-auto'){localStorage.removeItem('sum-theme');localStorage.removeItem('sum-theme-at');r.removeAttribute('data-theme');var h=new Date().getHours();if(h>=20||h<7)r.dataset.theme='dark';}
  else{r.dataset.theme=m==='th-night'?'dark':'light';localStorage.setItem('sum-theme',r.dataset.theme);localStorage.setItem('sum-theme-at',Date.now());}}catch(e){}}
function tog(a,name,hint,on){return '<div class="x2-vr"><span>'+name+(hint?'<small>'+hint+'</small>':'')+'</span><button type="button" class="x2-sw" role="switch" data-a="'+a+'" aria-checked="'+on+'" aria-label="'+name+'"></button></div>';}
function viewHTML(){var b=[];
  b.push('<h5>תצוגה</h5>');
  b.push('<div class="x2-vr"><span>גודל טקסט</span>'+(MOB.matches?seg(MSZ.map(function(v){return ['ms-'+v,v];}),'ms-'+MS()):seg([['fs-s','קטן'],['fs-m','רגיל']],H.classList.contains('x2-fs-s')?'fs-s':'fs-m'))+'</div>');
  if(document.querySelector('.modesw'))b.push(tog('brief','קריאה מהירה','רק שורת העיקר של כל פרק',document.body.classList.contains('brief')));
  if(window.xSlides&&!MOB.matches&&matchMedia('(min-width:900px)').matches)b.push(tog('slides','שקפים ליד הטקסט',window.xSlides.fits()?'שקפי המצגת לצד הסיכום':'המסך צר מדי להצגה כרגע',window.xSlides.on()));
  if(document.querySelector('.refsw')){var rs=$('.refsw');b.push(tog('src','מספרי מקור','שקף 4, כיתה 5 ליד כל טענה',rs.getAttribute('aria-pressed')==='true'||rs.classList.contains('on')));}
  b.push('<div class="x2-vr"><span>מצב</span>'+seg([['th-auto','אוטו'],['th-day','יום'],['th-night','לילה']],themeMode())+'</div>');
  b.push('<button type="button" class="x2-vp" data-a="print">'+I.print+'<span>הדפסה או PDF</span></button>');
  return b.join('');}
function toolsHTML(){return '<div class="x2-grab"><i></i></div><div class="x2-vbox">'+viewHTML()+'</div>';}
function paintView(){var bx=$('.x2-vbox',tools);if(bx)bx.innerHTML=viewHTML();var v=$$('[data-a="view"]');v.forEach(function(e){e.setAttribute('aria-pressed',H.classList.contains('x2-vw')||H.classList.contains('x2-sh-tools'));});}
function sheet(state){/* '', 'tree', 'tools' */
  H.classList.toggle('x2-sh-tree',state==='tree');H.classList.toggle('x2-sh-tools',state==='tools');if(state)H.classList.remove('x2-vw');
  H.classList.toggle('x2-sheet',!!state);if(state!=='tree')H.classList.remove('x2-cs-on');
  if(state==='tree'){var on=$('.x2-out a.on',aside)||$('.x2-tn.on',aside)||$('.x2-pt.act',aside)||$('.x2-unit.cur',aside);if(on)setTimeout(function(){on.scrollIntoView({block:'center'});},30);}}
function sheetState(){return H.classList.contains('x2-sh-tree')?'tree':H.classList.contains('x2-sh-tools')?'tools':'';}
/* drag down on the handle closes the sheet */
(function(){var y0=null;
  document.addEventListener('touchstart',function(e){var g=e.target.closest&&e.target.closest('.x2-grab');if(!g||!MOB.matches)return;y0=e.touches[0].clientY;},{passive:true});
  document.addEventListener('touchend',function(e){if(y0===null)return;var dy=e.changedTouches[0].clientY-y0;y0=null;if(dy>30||Math.abs(dy)<12)sheet('');},{passive:true});})();
var lastY=scrollY;
addEventListener('scroll',function(){var y=scrollY;if(MOB.matches&&!sheetState()){H.classList.toggle('x2-hide-top',y>lastY+4&&y>80);if(y<lastY-4)H.classList.remove('x2-hide-top');}lastY=y;progress();requestAnimationFrame(spy);},{passive:true});

/* ---------- phone text size: 11 / 12 / 13 / 14 (default 12) ---------- */
var MSZ=[11,12,13,14];
function MS(){var v=12;try{v=+localStorage.getItem('x2-ms')||12;}catch(e){}return MSZ.indexOf(v)<0?12:v;}
function setMS(v){H.setAttribute('data-ms',v);try{localStorage.setItem('x2-ms',v);}catch(e){}}
setMS(MS());
/* ---------- actions ---------- */
function act(a){
  if(a==='view'){if(MOB.matches){tools.innerHTML=toolsHTML();sheet(sheetState()==='tools'?'':'tools');}
    else{var on=!H.classList.contains('x2-vw');if(on){tools.innerHTML=toolsHTML();}H.classList.toggle('x2-vw',on);}paintView();return;}
  if(a==='close'){sheet('');return;}
  if(a==='courses'){H.classList.toggle('x2-cs-on');return;}
  if(a==='tree'){tools.innerHTML='';sheet(sheetState()==='tree'?'':'tree');return;}
  if(a.indexOf('ms-')===0){setMS(+a.slice(3));paintView();return;}
  if(a==='fs-s'||a==='fs-m'){var sm=a==='fs-s';H.classList.toggle('x2-fs-s',sm);try{localStorage.setItem('x2-fs',sm?'s':'m');}catch(e){}paintView();return;}
  if(a.indexOf('th-')===0){setTheme(a);paintView();return;}
  if(a==='fold'){if(TAB.matches){H.classList.toggle('x2-drawer');return;}var on1=!H.classList.contains('x2-fold');H.classList.toggle('x2-fold',on1);try{localStorage.setItem('x2-fold',on1?'1':'0');}catch(e){}return;}
  if(a==='print'){sheet('');H.classList.remove('x2-vw');setTimeout(function(){window.print();},50);return;}
  if(a==='brief'){var on2=!document.body.classList.contains('brief'),b=$('.modesw button[data-mode="'+(on2?'brief':'full')+'"]');if(b)b.click();setTimeout(paintView,30);return;}
  if(a==='slides'){if(window.xSlides)window.xSlides.toggle();setTimeout(paintView,30);return;}
  if(a==='src'){var r=$('.refsw');if(r)r.click();setTimeout(paintView,30);return;}
  }
addEventListener('click',function(e){
  var t=e.target.closest&&e.target.closest('[data-a]');
  if(t&&(aside.contains(t)||mpos.contains(t)||mtop.contains(t)||tools.contains(t))){e.preventDefault();e.stopPropagation();act(t.dataset.a);return;}
  if(H.classList.contains('x2-vw')&&!(e.target.closest&&e.target.closest('.x2-tools')))H.classList.remove('x2-vw');
  if(e.target===scrim){sheet('');H.classList.remove('x2-drawer');return;}
  if(e.target.closest&&e.target.closest('.x2-tools'))return;
  var a=e.target.closest&&e.target.closest('#x2 a');if(!a)return;
  if(MOB.matches&&e.target.closest('.x2-chev')){var un=a.parentNode;e.preventDefault();e.stopPropagation();
    var isCur=un.classList.contains('cur'),was=isCur?!un.classList.contains('x2-cl'):un.classList.contains('x2-op');
    $$('.x2-unit.x2-op',aside).forEach(function(u){u.classList.remove('x2-op');});
    if(isCur){un.classList.toggle('x2-cl',was);}
    else{var cu=$('.x2-unit.cur',aside);if(cu)cu.classList.toggle('x2-cl',!was);if(!was)un.classList.add('x2-op');}
    setTimeout(function(){un.scrollIntoView({block:'nearest',behavior:'smooth'});},30);return;}
  /* a part of this page: switch the pane, keep the sheet open */
  if(a.dataset.pane){e.preventDefault();selectPane(a.dataset.pane);S.id=null;history.pushState({x2:1},'','#'+a.dataset.pane);scrollTo({top:topOfContent()});render(true);saveMem();e.stopPropagation();return;}
  /* a section / concept / command of this page */
  if(a.dataset.id&&a.getAttribute('href').charAt(0)==='#'){e.preventDefault();history.pushState({x2:1},'','#'+a.dataset.id);go(a.dataset.id,!MOB.matches);render(true);sheet('');H.classList.remove('x2-drawer');e.stopPropagation();return;}
  /* a course link on the course page */
  if(PAGE==='course'&&a.dataset.cpane){e.preventDefault();selectPane(a.dataset.cpane);history.pushState({x2:1},'','#'+a.dataset.cpane);scrollTo({top:0});render(true);sheet('');H.classList.remove('x2-drawer');e.stopPropagation();return;}
  sheet('');},true);
addEventListener('keydown',function(e){if(e.key==='Escape'&&H.classList.contains('x2-vw')){H.classList.remove('x2-vw');paintView();}});
addEventListener('popstate',function(){var id=dec(location.hash.slice(1));
  if(!id){if(PAGE==='course')selectPane('ov');}
  else if(document.getElementById(id)&&document.getElementById(id).classList.contains('pane')){selectPane(id);S.id=null;scrollTo({top:PAGE==='course'?0:topOfContent()});}
  else go(id);render(true);});
/* the arrows and "next" follow the tree order (lesson, its practice, next lesson...) */
addEventListener('keydown',function(e){if(e.key!=='ArrowLeft'&&e.key!=='ArrowRight')return;
  var a=document.activeElement||{};if(/input|textarea|select/i.test(a.tagName||'')||a.isContentEditable||e.metaKey||e.ctrlKey||e.altKey||document.querySelector('.x-ov.on,.figov.on'))return;
  var u=e.key==='ArrowLeft'?nextU:prevU;e.stopImmediatePropagation();if(u){e.preventDefault();location.href=href(u);}},true);

/* ---------- account button (auth.js puts it in the old top bar): moved to the rail / tools sheet ---------- */
function moveAcc(){var b=document.querySelector('.x-acc');if(!b)return;var slot=document.getElementById(MOB.matches?(PAGE==='home'?'x2-hacc':'x2-macc'):'x2-acc');if(slot&&b.parentNode!==slot)slot.appendChild(b);}
new MutationObserver(moveAcc).observe(document.body,{childList:true,subtree:true});

/* ---------- the brief of a reading: source, extracts and the link to the lesson move into it (יועד 16.12). Nothing is deleted, only moved. Same class names as skill 1.22 ---------- */
function readingBrief(ov){
  var mk=function(tag,cls,html){var e=document.createElement(tag);if(cls)e.className=cls;if(html!=null)e.innerHTML=html;return e;};
  var sub=function(t,em){return mk('span','x2-sub',esc(t)+(em?' <em>· '+esc(em)+'</em>':''));};
  var src=document.getElementById('p-source'),ex=document.getElementById('p-extract'),ls=document.getElementById('p-lesson');
  var h2=ov.querySelector(':scope > h2');if(h2)h2.textContent='בריף';
  var kids=[].slice.call(ov.children),gist=ov.querySelector(':scope > .gist'),qt=ov.querySelector(':scope > .card.qt');
  var main=kids.filter(function(k){return k.classList.contains('card')&&k.querySelector('ol.ideas');})[0];
  var deck=kids.filter(function(k){return k.classList.contains('card')&&k.querySelector('.deck');})[0];
  if(!main){main=mk('div','card','<h3></h3>');}
  main.classList.add('brief-main');var mh=main.querySelector('h3');if(mh)mh.textContent='הרעיונות המרכזיים';
  var at=mh;[gist,qt].forEach(function(el){if(!el)return;if(el===qt){el.className='qt';$$(':scope > p',el).forEach(function(q){var l=q.querySelector(':scope > .lbl');if(!l)return;var w=mk('span','x2-qb');while(l.nextSibling)w.appendChild(l.nextSibling);q.appendChild(w);l.textContent=l.textContent.replace(/^שאלת הטקסט$/,'השאלה').replace(/^הטענה המרכזית$/,'הטענה');});}if(at)at.insertAdjacentElement('afterend',el);else main.insertBefore(el,main.firstChild);at=el;});
  if(deck)deck.classList.add('brief-concepts');
  /* about the source */
  var about=null,rest=[],fact2=null;
  if(src){about=mk('div','card brief-source','<h3>על המקור</h3>');about.id='p-source';
    var why=[],ext=[],cites=[],notes=[],other=[];
    [].slice.call(src.children).forEach(function(k){
      if(k.tagName==='H2')return;
      if(k.classList.contains('source'))cites.push(k);
      else if(k.matches('ul.facts')){var hero=$('main .hero');if(hero){k.classList.add('hero-facts');hero.appendChild(k);hero.classList.add('x2-rh');fact2=k;
          var first=ls&&[].slice.call(ls.querySelectorAll('a.read')).filter(function(x){return /שיעור/.test(dec(x.getAttribute('href')||''));})[0];$$('li',k).forEach(function(li){var b=li.querySelector('b');if(first&&b&&/שייך/.test(b.textContent)&&!li.querySelector('a')){
            var a=mk('a');a.href=first.getAttribute('href');while(b.nextSibling)a.appendChild(b.nextSibling);li.appendChild(a);li.classList.add('lk');}});}else other.push(k);}
      else if(k.classList.contains('external'))ext.push(k);
      else if(k.matches('.box.flag'))notes.push(k);
      else if(k.classList.contains('card')&&k.querySelector('.why'))why.push(k);
      else other.push(k);});
    why.concat(other).forEach(function(c){var h=c.querySelector(':scope > h3');if(h){about.appendChild(sub(h.textContent));h.hidden=true;}
      if(c.classList.contains('card')){c.className='x2-in';}about.appendChild(c);});
    ext.forEach(function(b){var l=b.querySelector(':scope > .lbl'),t=(l?l.textContent:'על הכותבים').split('·');about.appendChild(sub(t[0].trim(),t.slice(1).join('·').trim()));if(l)l.hidden=true;about.appendChild(b);});
    if(cites.length){about.appendChild(sub('הפניה'));cites.forEach(function(c){var p=c.querySelector('.cite'),b=c.querySelector('.copy');
      if(p&&b){b.setAttribute('aria-label','העתק הפניה');b.title='העתק הפניה (APA)';b.classList.add('x2-cp');p.appendChild(document.createTextNode(' '));p.appendChild(b);}about.appendChild(c);});}
    notes.forEach(function(f){var d=mk('details','srcnote x2-srcnote'),lb=f.querySelector('.lbl'),t=lb?lb.textContent.replace(/^[\s⚠]+/,''):'הערה על המקור';if(lb)lb.hidden=true;
      d.innerHTML='<summary><span aria-hidden="true">⚠</span> '+esc(t)+'</summary>';d.appendChild(f);about.appendChild(d);});
    src.remove();}
  if(fact2){var lis=[].slice.call(fact2.querySelectorAll('li')),hero2=fact2.parentNode;
    var panel=mk('div','x2-fpanel');panel.id='x2-fpanel';panel.hidden=true;var dl=mk('ul');
    lis.forEach(function(li){var c=li.cloneNode(true);c.classList.remove('lk');dl.appendChild(c);});panel.appendChild(dl);
    lis.forEach(function(li){if(!li.classList.contains('lk'))li.remove();});
    var la=fact2.querySelector('li.lk a');if(la){var lt=la.textContent,lm=lt.indexOf('. ');if(lm>8&&lm<lt.length-2){la.title=lt;la.textContent=lt.slice(0,lm);}}
    var hl=mk('div','x2-hl'),fb=mk('button','x2-fbtn','פרטי הטקסט <span aria-hidden="true">▾</span>');fb.type='button';fb.setAttribute('aria-expanded','false');fb.setAttribute('aria-controls','x2-fpanel');
    fb.onclick=function(){panel.hidden=!panel.hidden;fb.setAttribute('aria-expanded',!panel.hidden);fb.lastChild.textContent=panel.hidden?'▾':'▴';};
    if(fact2.children.length)hl.appendChild(fact2);else fact2.remove();hl.appendChild(fb);hero2.appendChild(hl);hero2.appendChild(panel);}
  /* quotes, data, figures: three folds side by side */
  var folds=null;
  if(ex){folds=mk('div','brief-folds');folds.id='p-extract';
    [].slice.call(ex.children).forEach(function(c){if(c.tagName==='H2')return;var h=c.querySelector(':scope > h3');
      if(!c.classList.contains('card')||!h){rest.push(c);return;}
      var t=h.textContent.trim(),kind=/ציטוט/.test(t)?'quotes':/נתונ/.test(t)?'data':'figs',n=0;
      if(kind==='quotes')n=c.querySelectorAll('.box.quote').length||c.querySelectorAll('blockquote').length;
      else if(kind==='data'){n=c.querySelectorAll('.box.data').length;if(!n&&c.querySelectorAll(':scope > p').length<3&&/אין /.test(c.textContent)){rest.push(c);c.hidden=true;return;}}
      var d=mk('details','brief-fold');d.dataset.kind=kind;d.innerHTML='<summary><b>'+esc(t)+(n?' <small>· '+n+'</small>':'')+'</b></summary>';
      var inn=mk('div','in'+(kind==='quotes'?' two':''));h.remove();while(c.firstChild)inn.appendChild(c.firstChild);d.appendChild(inn);folds.appendChild(d);});
    ex.remove();}
  /* the link to the lesson: one row per meeting point, opens on click */
  var les=null;
  if(ls){les=mk('div','card brief-lesson');les.id='p-lesson';var head=mk('h3','x2-lh','<span>קשר לשיעור</span>'),reads=mk('span','x2-reads'),body=mk('div'),n=0,hs=ls.querySelectorAll('.card > h3').length;
    [].slice.call(ls.children).forEach(function(c){if(c.tagName==='H2')return;
      if(c.matches('.box.flag')){body.appendChild(c);return;}
      if(!c.classList.contains('card')){body.appendChild(c);return;}
      [].slice.call(c.children).forEach(function(k){
        if(k.matches('a.read')){reads.appendChild(k);return;}
        if(k.tagName==='H3'){if(hs>1&&c.querySelector('p'))body.appendChild(sub(k.textContent));return;}
        var b=k.tagName==='P'&&k.firstElementChild&&k.firstElementChild.tagName==='B'&&!k.textContent.indexOf(k.firstElementChild.textContent)?k.firstElementChild:null;
        if(!b){body.appendChild(k);return;}
        n++;var d=mk('details','brief-link'),sm=mk('summary'),tags={};
        b.textContent=b.textContent.replace(/[.:]\s*$/,'');sm.appendChild(b);
        $$('a[href]',k).forEach(function(a){var m=a.textContent.trim().match(/^[^,]+,\s*[\d.]+/),t=m?m[0].replace(/,\s*/,' · '):a.textContent.trim().slice(0,26);if(tags[t])return;tags[t]=1;sm.appendChild(mk('span','to',esc(t)));});
        d.appendChild(sm);d.appendChild(k);body.appendChild(d);});});
    if(n)head.appendChild(mk('small',null,'· '+n+' נקודות מפגש'));head.appendChild(mk('span','sp'));head.appendChild(reads);
    les.appendChild(head);les.appendChild(body);ls.remove();}
  $$('.tabs [data-pane="p-source"],.tabs [data-pane="p-extract"],.tabs [data-pane="p-lesson"]').forEach(function(t){t.remove();});
  var cols=mk('div','brief-cols x2-duo'),col=mk('div','brief-col');col.appendChild(main);if(about)col.appendChild(about);cols.appendChild(col);if(deck)cols.appendChild(deck);
  var after=h2||null;[cols,folds].concat(rest).concat([les]).filter(Boolean).forEach(function(el){if(after)after.insertAdjacentElement('afterend',el);else ov.insertBefore(el,ov.firstChild);after=el;});
  ov.classList.add('x2-brief','x2-rdb');H.classList.add('x2-rdp');}

/* ---------- the brief ("עיקרי השיעור"): one line, main ideas, compact concepts; the guide and the note on sources fold away ---------- */
(function(){var ov=document.getElementById('p-overview');if(!ov||PAGE!=='summary')return;
  if(ov.hasAttribute('data-brief')){var bc=ov.querySelector('.brief-cols');if(bc)bc.classList.add('x2-duo');
    var bg=ov.querySelector('.brief-main > .gist');if(bg)bg.classList.add('x2-lead');ov.classList.add('x2-brief');return;}
  if(document.getElementById('p-source')||document.getElementById('p-lesson')){readingBrief(ov);return;}
  var h2=ov.querySelector(':scope > h2');if(h2)h2.textContent='עיקרי השיעור';
  var kids=[].slice.call(ov.children),gist=ov.querySelector(':scope > .gist'),flag=ov.querySelector(':scope > .box.flag'),guide=ov.querySelector(':scope > .guide');
  var ideas=kids.filter(function(k){return k.classList.contains('card')&&k.querySelector('ol.ideas');})[0];
  var deck=kids.filter(function(k){return k.classList.contains('card')&&k.querySelector('.deck');})[0];
  if(gist&&ideas){gist.classList.add('x2-lead');ideas.insertBefore(gist,ideas.firstChild);gist=null;}
  var duo=null;if(ideas&&deck){duo=document.createElement('div');duo.className='x2-duo';duo.appendChild(ideas);duo.appendChild(deck);}
  var order=(duo?[gist,duo]:[gist,ideas,deck]).filter(Boolean);
  if(guide){var g=document.createElement('details');g.className='x2-fold-box';var gh=guide.querySelector('h4');
    g.innerHTML='<summary>'+esc(gh?gh.textContent:'מדריך')+'</summary>';g.appendChild(guide);order.push(g);}
  if(flag){var f=document.createElement('details');f.className='x2-srcnote';var lb=flag.querySelector('.lbl');if(lb)lb.remove();
    f.innerHTML='<summary><span aria-hidden="true">⚠</span> הערות על המקורות</summary>';f.appendChild(flag);order.push(f);}
  var after=h2||null;order.forEach(function(el){if(after)after.insertAdjacentElement('afterend',el);else ov.insertBefore(el,ov.firstChild);after=el;});
  ov.classList.add('x2-brief');})();

/* ---------- inside the text: "mark as learned" at the end of every section, and "next" at the end ---------- */
function paintDone(){$$('.x2-done').forEach(function(b){var on=learnedHere(b.dataset.topic);b.setAttribute('aria-pressed',on);b.innerHTML=I.chk+'<span>'+(on?'הפרק סומן כנלמד':b.dataset.nx?'סיימתי · לפרק הבא':'סמן את הפרק כנלמד')+(on||!b.dataset.nx?'':' <span aria-hidden="true">←</span>')+'</span>';});}
if(PAGE==='summary'){
  $$('details.topic').forEach(function(t){var body=$('.body',t),lb=$('.learned[data-topic="'+t.id+'"]');if(!body||!lb)return;
    var b=document.createElement('button');b.type='button';b.className='x2-done';b.dataset.topic=t.id;var all2=$$('details.topic'),nx2=all2[all2.indexOf(t)+1];if(nx2)b.dataset.nx=nx2.id;body.appendChild(b);});
  document.addEventListener('click',function(e){var b=e.target.closest&&e.target.closest('.x2-done');if(b){var lb=$('.learned[data-topic="'+b.dataset.topic+'"]'),was=learnedHere(b.dataset.topic);if(lb)lb.click();
      if(!was&&b.dataset.nx&&document.getElementById(b.dataset.nx)){var cd=document.getElementById(b.dataset.topic);if(cd)cd.open=false;setTimeout(function(){go(b.dataset.nx,true);render(true);},30);}}
    if(e.target.closest&&e.target.closest('.learned,.x2-done'))setTimeout(function(){paintDone();learned[dec(CU)]=(get('sum:'+location.pathname)||{}).learned||{};render(true);},20);});
  paintDone();
  var hero=$('main .hero'),pv=prevU&&byU(prevU),nx0=nextU&&byU(nextU);
  if(hero&&(pv||nx0)){var hn=document.createElement('nav');hn.className='x2-hnav';hn.setAttribute('aria-label','מעבר בין סיכומים');
    hn.innerHTML=(pv?'<a href="'+href(pv.u)+'" aria-label="הקודם: '+esc(label(pv))+'" title="הקודם: '+esc(label(pv))+'"><span aria-hidden="true">→</span> הקודם</a>':'')+
      (nx0?'<a class="nx" href="'+href(nx0.u)+'" aria-label="הבא: '+esc(label(nx0))+'" title="הבא: '+esc(label(nx0))+'"><small>הבא</small><b>'+esc(label(nx0))+'</b><span aria-hidden="true">←</span></a>':'');
    (hero.querySelector(':scope > .x2-hl')||hero).appendChild(hn);}
  var nx=nextU&&byU(nextU);
  if(nx){var nav=document.createElement('nav');nav.className='x2-next wrap';nav.setAttribute('aria-label','הבא בקורס');
    nav.innerHTML='<a href="'+href(nx.u)+'"><small>הבא בקורס ←</small><b>'+esc(label(nx))+'</b></a>';
    var f=document.querySelector('body > footer');if(f)f.parentNode.insertBefore(nav,f);else document.body.appendChild(nav);}
}

/* ---------- course page: continue, what's new ---------- */
if(PAGE==='course'){
  var nl0=$('#x2-nextl'),nx1=LS.next;
  if(nl0&&nx1){var g1=dayGap(nx1.d);
    nl0.innerHTML='<i><bdi dir="ltr">'+esc(nx1.n)+'</bdi></i><span><small>השיעור הבא</small><b>'+esc(nx1.t||'שיעור '+nx1.n)+'</b></span><em>'+(g1<2?dayLbl(nx1.d)+' · ':'')+dm(nx1.d)+(g1>1?' · בעוד '+g1+' ימים':'')+'</em>';nl0.hidden=false;}
  var mine=Object.keys(visits).filter(function(u){return all.some(function(x){return dec(x.u)===u;});}).sort(function(a,b){return visits[b].t-visits[a].t;});
  var cont=$('#x2-cont');
  if(cont){var target=mine[0]?byU(all.filter(function(x){return dec(x.u)===mine[0];})[0].u):all[0];
    if(target){var pp=get('sum-pos:'+new URL(href(target.u),location.href).pathname),at=null;
      if(pp&&pp.id)target.parts.forEach(function(p){p.it.forEach(function(it){if(it[0]===pp.id)at=it[1];});});
      cont.href=href(target.u)+(pp&&pp.id?'#'+pp.id:'');$('small',cont).textContent=mine[0]?'להמשיך מאיפה שעצרת':'להתחיל מההתחלה';
      $('b',cont).textContent=label(target);$('em',cont).textContent=at?'בפרק: '+at:'';cont.hidden=false;}}
  var news=all.filter(isNew);
  if(news.length){var nl=$('#x2-new');$('#x2-new-h').hidden=false;nl.hidden=false;
    nl.innerHTML=news.map(function(x){return '<a class="x2-li" href="'+href(x.u)+'"><span class="x2-n">'+esc(x.n||(x.tag||'').replace(/[^\d]/g,'')||'·')+'</span><span class="x2-tx"><b>'+esc(x.t)+'</b><small>'+esc(x.tag||'שיעור')+(x.par?' של שיעור '+esc(x.par.n):'')+' · '+(x.parts[0]&&x.parts[0].n||'')+'</small></span><span class="x2-dot"></span></a>';}).join('');}
  var pr=courseProgress(),pe=$('[data-x2-prog]');if(pe&&pr.t)pe.textContent=pr.n+' מתוך '+pr.t+' פרקים נלמדו';
}

/* ---------- start ---------- */
document.body.appendChild(aside);document.body.appendChild(scrim);document.body.appendChild(mtop);document.body.appendChild(mpos);document.body.appendChild(tools);
var hid=dec(location.hash.slice(1)),mem=get(MEM,sessionStorage),restored=false;
if(PAGE==='summary'){
  $$('main details.topic[open]').forEach(function(d){d.open=false;});
  if(hid&&document.getElementById(hid)){var he=document.getElementById(hid);if(he.classList.contains('pane'))selectPane(hid);else{var pn=he.closest('.pane');if(pn)selectPane(pn.id);S.id=hid;openUp(he);}}
  else if(mem&&mem.p&&selectPane(mem.p)){S.id=mem.id;restored=true;(mem.o||[]).forEach(function(id){var t=document.getElementById(id);if(t)openUp(t);});}
  else if(!(cur&&cur.parts[0]&&selectPane(cur.parts[0].p)))S.pane=activePane();
  S.pane=S.pane||activePane();
} else {selectPane(hid&&document.getElementById(hid)?hid:'ov');}
/* glossary (course page): sort by unit or alphabet; hide groups the search emptied */
(function(){var box=document.getElementById('x-gloss');if(!box||PAGE!=='course')return;
  var unit=$$('.x2-gg',box),em=$('.x-empty',box),bt=$$('[data-x2-sort]'),inp=$('.x-filter[data-for="x-gloss"] input');
  function tidy(){$$('.x2-gg',box).forEach(function(g){g.hidden=!$('.x-term:not([hidden])',g);});}
  function set(m){$$('.x2-gg',box).forEach(function(g){g.remove();});var gs=unit;
    if(m==='az'){var by={};$$('.x-term',{querySelectorAll:function(s){var r=[];unit.forEach(function(g){r=r.concat($$(s,g));});return r;}}).forEach(function(a){
        var k=(a.dataset.t||'').replace(/^[^א-תA-Za-z0-9]+/,'').charAt(0).toUpperCase()||'#';if(/[A-Z0-9]/.test(k))k='A–Z';(by[k]=by[k]||[]).push(a.cloneNode(true));});
      gs=Object.keys(by).sort(function(a,b){return a.localeCompare(b,'he');}).map(function(k){var s=document.createElement('section');s.className='x2-gg x2-az';
        s.innerHTML='<h3><b>'+k+'</b><em>'+by[k].length+'</em></h3><div class="x2-gr"></div>';
        by[k].sort(function(a,b){return a.dataset.t.localeCompare(b.dataset.t,'he');}).forEach(function(a){s.lastChild.appendChild(a);});return s;});}
    gs.forEach(function(g){box.insertBefore(g,em);});
    bt.forEach(function(b){b.setAttribute('aria-pressed',b.dataset.x2Sort===m);});try{localStorage.setItem('x2-gsort',m);}catch(e){}
    if(inp)inp.dispatchEvent(new Event('input'));}
  bt.forEach(function(b){b.addEventListener('click',function(){set(b.dataset.x2Sort);});});
  if(inp)inp.addEventListener('input',function(){setTimeout(tidy,0);});
  var m0;try{m0=localStorage.getItem('x2-gsort');}catch(e){}if(m0==='az')set('az');})();
render(false);moveAcc();progress();
if(restored)requestAnimationFrame(function(){scrollTo({top:mem.y||0});var r=document.querySelector('.resume');if(r)r.remove();});
else if(PAGE==='summary'&&!hid)scrollTo({top:0});
setTimeout(spy,120);

})();
