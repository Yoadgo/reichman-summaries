/* מצגות השיעור באתר: כפתור מצגת בשורת השיעור בעץ, ושקפים לצד הסיכום.
   המצגות שמורות ב-Firestore (decks/...) ונקראות רק אחרי כניסה; אין כאן שום קובץ מצגת. מי שמעלה אותן: decks.py במק.
   הקישור שקף -> טקסט נקרא מהעמוד עצמו: תוויות המקור ("שקף 9", "מצגת 4, שקפים 6–7").
   At rest: only the slides of the text, each beside its own paragraph. Scrolling over them turns them into a strip of the whole deck. */
(function(){
'use strict';
var me=document.currentScript,H=document.documentElement,ROOT=me.dataset.root||'';
function $(s,r){return (r||document).querySelector(s);}
function $$(s,r){return [].slice.call((r||document).querySelectorAll(s));}
function el(t,c,h){var e=document.createElement(t);if(c)e.className=c;if(h!=null)e.innerHTML=h;return e;}
function sv(d){return '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">'+d+'</svg>';}
var ICO=sv('<rect x="3" y="4.5" width="18" height="12" rx="1.5"/><path d="M12 16.5v3M8.5 20.5 12 19l3.5 1.5M7.5 9h6M7.5 12h4"/>');
function get(k){try{return localStorage.getItem(k);}catch(e){return null;}}
function put(k,v){try{localStorage.setItem(k,v);}catch(e){}}
var WIDE=matchMedia('(min-width:900px)');

/* ---------- the data: Firestore, with a copy kept in the browser so a deck is downloaded once ---------- */
var ctx=null,INDEX={};
/* "<תיקיית קורס>/<שם הקובץ>" מתוך כתובת העמוד: .../<קורס>/סיכומים/<סוג>/<שם>.html */
function keyOf(u){try{var p=decodeURIComponent(new URL(u,location.href).pathname).normalize('NFC').split('/');
  return p[p.length-3]==='סיכומים'?p[p.length-4].trim()+'/'+p[p.length-1].replace(/\.html$/,''):'';}catch(e){return '';}}
function read(path){var F=ctx.F;return F.getDoc(F.doc.apply(null,[ctx.db].concat(path))).then(function(d){return d.exists()?d.data():null;});}
var metas={};
function meta(id){return metas[id]||(metas[id]=read(['decks',id]));}
function chunk(id,kind,k,v){
  var name=String(k);while(name.length<3)name='0'+name;
  var req=ROOT+'_deck/'+id+'/'+kind+'/'+name+'?v='+v;
  var net=function(c){return read(['decks',id,kind,name]).then(function(d){if(!d||d.v!==v)throw new Error('deck');var b=d.d.toUint8Array(),lens=d.lens||[];
      if(c)c.put(req,new Response(b,{headers:{'x-lens':lens.join(',')}})).catch(function(){});return {b:b,lens:lens};});};
  if(!window.caches)return net(null);
  return caches.open('x-decks').then(function(c){return c.match(req).then(function(hit){if(!hit)return net(c);
    return hit.arrayBuffer().then(function(a){return {b:new Uint8Array(a),lens:(hit.headers.get('x-lens')||'').split(',').filter(Boolean).map(Number)};});});},function(){return net(null);});}
function parts(id,kind,n,v){var a=[];for(var k=0;k<n;k++)a.push(chunk(id,kind,k,v));return Promise.all(a);}
function images(id){return meta(id).then(function(m){return parts(id,'img',m.img,m.v).then(function(cs){var out=[];
  cs.forEach(function(c){var at=0;c.lens.forEach(function(len){out.push(URL.createObjectURL(new Blob([c.b.subarray(at,at+len)],{type:'image/webp'})));at+=len;});});return out;});});}
var pdfs={};
function pdfUrl(id){return pdfs[id]||(pdfs[id]=meta(id).then(function(m){return parts(id,'pdf',m.pdf,m.v).then(function(cs){return URL.createObjectURL(new Blob(cs.map(function(c){return c.b;}),{type:'application/pdf'}));});}));}
function openPdf(id){
  var w=window.open('','_blank');                 /* נפתח מיד בלחיצה, אחרת הדפדפן חוסם */
  var say=function(t){if(w)w.document.body.innerHTML='<p dir="rtl" style="font:16px system-ui;padding:24px">'+t+'</p>';};
  if(w){w.document.title='מצגת';say('טוען את המצגת…');}
  pdfUrl(id).then(function(u){if(w)w.location.replace(u);else location.href=u;},function(){delete pdfs[id];say('לא הצלחתי לטעון את המצגת. כדאי לבדוק את החיבור ולנסות שוב.');});}

/* ---------- the button at the end of every lesson row in the tree ---------- */
function treeButtons(){
  $$('a.x2-tn[href]').forEach(function(a){
    var e=$('.x2-e',a);if(!e||$('.x2-deck',e))return;var m=INDEX[keyOf(a.href)];if(!m||!m[''])return;
    var d=el('span','x2-deck',ICO);d.setAttribute('role','button');d.tabIndex=0;d.dataset.deck=m[''];d.title='מצגת השיעור (PDF)';d.setAttribute('aria-label','מצגת השיעור (PDF)');e.appendChild(d);});}
function deckClick(e){var d=e.target.closest&&e.target.closest('.x2-deck');if(!d||(e.type==='keydown'&&e.key!=='Enter'&&e.key!==' '))return;e.preventDefault();e.stopImmediatePropagation();openPdf(d.dataset.deck);}
addEventListener('click',deckClick,true);addEventListener('keydown',deckClick,true);

/* ---------- the syllabus pane of the course page: its PDF pages as cards, like the guidelines of an assignment ---------- */
function syllabus(){
  var box=$('[data-syl]'),pane=box&&box.closest('.pane');if(!box)return;
  var id=(INDEX[box.dataset.syl]||{})[''],dl=$('[data-syl-dl]',pane),cnt=$('[data-syl-n]',pane),busy=false;
  function fail(){busy=false;box.innerHTML='<p class="x2-none">הסילבוס לא נטען. אפשר להוריד אותו מאתר האוניברסיטה בכפתור למעלה.</p>';}
  function show(){if(busy||!pane.classList.contains('on'))return;busy=true;if(!id)return fail();
    images(id).then(function(s){cnt.textContent=s.length+' עמודים';cnt.hidden=false;
      box.innerHTML=s.map(function(u,i){return '<figure class="x2-gpage"><img src="'+u+'" alt="עמוד '+(i+1)+' מתוך '+s.length+'"><figcaption>עמוד '+(i+1)+'</figcaption></figure>';}).join('');},fail);}
  dl.addEventListener('click',function(e){if(!id||dl.download)return;e.preventDefault();var far=dl.href;
    pdfUrl(id).then(function(u){dl.href=u;dl.download='סילבוס · '+box.dataset.syl.split('/')[0]+'.pdf';dl.click();},function(){delete pdfs[id];location.href=far;});});
  new MutationObserver(show).observe(pane,{attributes:true,attributeFilter:['class']});show();}

/* ---------- this page: which decks its text cites ---------- */
var LABEL=/^\s*(?:מצגת\s+([^,]+?)\s*,\s*)?שק(?:ף|פים)\s+(.*)$/;
function full(r){return ($('.rf',r)||r).textContent;}   /* the site shows a short mark; the full label is inside */
function clean(t){return t.replace(/[\u2066-\u2069\u200e\u200f]/g,'');}
function lesson(mine){
  var pane=$('#p-content');if(!pane||!mine)return;
  var keys=[''];$$('.ref',pane).forEach(function(r){var m=LABEL.exec(clean(full(r)));if(m&&m[1]&&mine[m[1]]&&keys.indexOf(m[1])<0)keys.push(m[1]);});
  var ids=[],at={};keys.forEach(function(k){var id=mine[k];if(!id)return;var i=ids.indexOf(id);at[k]=i<0?ids.push(id)-1:i;});
  if(!ids.length)return;
  Promise.all(ids.map(meta)).then(function(ms){
    if(ms.some(function(m){return !m;}))return;
    var start=0,list=ids.map(function(id,i){var m=ms[i],k=keys.filter(function(k){return mine[k]===id&&k;})[0]||'';var o={id:id,start:start,pages:m.pages,w:m.w,h:m.h,tag:i?k:''};start+=m.pages;return o;});
    slides(pane,list,at,start);});}

/* ---------- the slides of one page. Numbers below are positions in all its decks, one after the other ---------- */
function slides(pane,list,AT,TOTAL){
var deck=null,wait=null,MAIN=list[0];
function load(cb){if(deck)return cb();if(wait)return wait.push(cb);wait=[cb];
  Promise.all(list.map(function(d){return images(d.id);})).then(function(all){deck={w:MAIN.w,h:MAIN.h,s:[].concat.apply([],all)};var w=wait;wait=null;w.forEach(function(f){f();});},
    function(){wait=null;});}
function part(n){for(var i=list.length-1;i>0;i--)if(n>list[i].start)return list[i];return list[0];}
function local(n){return n-part(n).start;}
function label(n){var p=part(n);return (p.tag?p.tag+'·':'')+(n-p.start);}
function longName(n){var p=part(n);return (p.tag?'מצגת '+p.tag+', ':'')+'שקף '+(n-p.start);}

/* ---------- the map: slide number -> the blocks of text that cite it ---------- */
function nums(t){var m=LABEL.exec(clean(t));if(!m)return [];var i=AT[m[1]||''];if(i===undefined)return [];   /* a deck that is not stored: skipped */
  var p=list[i],out=[];m[2].replace(/(\d+)(?:\s*[–-]\s*(\d+))?/g,function(_,a,b){a=+a;b=+(b||a);for(var k=a;k<=b&&k<a+40;k++)if(k>=1&&k<=p.pages)out.push(p.start+k);});return out;}
var map={},blocks=[],topics=pane?$$('details.topic',pane):[];
topics.forEach(function(t){$$('.body .ref',t).forEach(function(r){
  var ns=nums(full(r));if(!ns.length)return;
  r.classList.add('sl-ref');r.addEventListener('click',function(e){e.preventDefault();e.stopPropagation();open(ns[0]);});
  r.addEventListener('mouseenter',function(){heat(ns);});r.addEventListener('mouseleave',function(){heat([]);});
  var b=r.closest('li,.side,figure,tr,.formula,p,h4')||r.parentNode,brief=!!r.closest('p.brief');
  var k=blocks.filter(function(x){return x.b===b;})[0];if(!k){k={b:b,t:t,n:[]};blocks.push(k);}
  ns.forEach(function(n){if(k.n.indexOf(n)<0)k.n.push(n);(map[n]=map[n]||[]).push({b:b,t:t,brief:brief});});});});
/* the slide's home: the first full paragraph that cites it (the one-line digest only if there is no other) */
function home(n){var l=map[n];if(!l)return null;return l.filter(function(x){return !x.brief&&x.t===l[0].t;})[0]||l[0];}
function chapter(n){var h=home(n);return h?$('summary h3',h.t).textContent:'לא מוזכר בסיכום';}

/* one line per slide in every part (h4) of a chapter: from the first full paragraph that cites it, not from each repeat */
var links=[];(function(){var seen={};
  function sec(b){var e=b;while(e&&e.parentElement&&!e.parentElement.classList.contains('body'))e=e.parentElement;while(e&&e.tagName!=='H4')e=e.previousElementSibling;return e;}
  var ids=[];function id(e){var i=ids.indexOf(e);return i<0?ids.push(e)-1:i;}
  [false,true].forEach(function(brief){blocks.forEach(function(k){var isB=k.b.matches('p.brief');if(isB!==brief)return;var key=k.t.id+'/'+id(sec(k.b));
    k.n.forEach(function(n){var q=key+'/'+n;if(seen[q])return;seen[q]=1;var l=links.filter(function(x){return x.b===k.b;})[0];if(!l){l={b:k.b,t:k.t,n:[]};links.push(l);}l.n.push(n);});});});
  topics.forEach(function(t){var ns=Object.keys(map).map(Number).filter(function(n){return home(n).t===t;}).sort(function(a,b){return a-b;});if(ns.length)links.push({b:$('summary',t),t:t,n:ns,shut:true});});
  links.forEach(function(l){l.n.sort(function(a,b){return a-b;});});})();

/* ---------- state ---------- */
var on=false,strip=null,inner=null,lines=null,grip=null,raf=0,cols=1,cur=null,rest=null,rlines=null,run=false,W=200,LEFT=0;
var WANT=+get('sl-w')||0;                       /* the width he dragged to, 0 = automatic */
function visible(){return on&&WIDE.matches&&pane&&pane.classList.contains('on');}
function clear(){[strip,lines,grip,rest,rlines].forEach(function(x){if(x)x.remove();});strip=inner=lines=grip=rest=rlines=null;run=false;H.classList.remove('sl-run');cur=null;hidePop();mark(null);}
var GAP=52,ROW=16,MINW=120,BASE=0,fit=true,SAMPLE='הידע כמערכת חוקים: לומדים את היריב לעומק, מפענחים דפוסים, ומחנכים את הקברניט. עובדת ברוב הימים';
/* הכלל: בשורת טקסט נשארים לפחות 85 תווים (ואם יש מקום, אותו רוחב כמו בלי שקפים). השקפים מקבלים רק את מה שנשאר, ואם לא נשאר מספיק הם לא מוצגים.
   הבלוק כולו (שקפים, רווח, טקסט) ממורכז בשטח שליד העץ. */
function sizes(){
  var tree=parseFloat(getComputedStyle(document.body).paddingInlineStart)||0,room=H.clientWidth-tree,small=H.classList.contains('x2-fs-s');
  var m=$('main.wrap'),z=parseFloat(getComputedStyle(m).zoom)||1,probe=el('span');probe.style.cssText='position:absolute;visibility:hidden;width:85ch;font:'+getComputedStyle(m).font;document.body.appendChild(probe);var base=Math.round((probe.offsetWidth+32)*(small?1:z));   /* רוחב העמודה בלי שקפים */
  probe.style.width='auto';probe.style.whiteSpace='nowrap';probe.textContent=SAMPLE.slice(0,85);var floor=Math.min(base,Math.ceil((probe.offsetWidth+100)*z));probe.remove();   /* 85 תווים בפועל בשורה, כולל השוליים של הכרטיס */
  GAP=Math.round(Math.max(40,Math.min(64,room*.045)));
  fit=room-floor-GAP-20>=MINW;if(!fit)return false;
  var main=base,side=Math.max(12,Math.min(28,room*.02)),pad=Math.max(12,Math.min(22,room*.016)),free=room-pad-side-Math.round(Math.max(56,Math.min(76,room*.055)));
  var most=Math.max(210,room*.28),auto=Math.max(148,Math.min(16+.8*(Math.max(Math.min(210,free*.26),Math.min(free-main,most))-16),free-420));
  var want=Math.max(MINW,WANT||auto);main=Math.round(Math.max(floor,Math.min(base,room-GAP-20-want)));   /* כשצפוף: הטקסט מוותר על האוויר, לא על 85 התווים */
  var w=Math.round(Math.max(MINW,Math.min(want,room-main-GAP-20))),edge=Math.floor((room-w-GAP-main)/2);
  W=w;LEFT=edge;BASE=room-main-GAP;cols=1;
  var nz=function(q){var e=$(q);return e&&parseFloat(getComputedStyle(e).zoom)||1;};
  var set=function(k,v){H.style.setProperty(k,v+'px');};
  set('--sl-pad',edge/z);set('--sl-main',main/z);set('--sl-next',main/nz('.x2-next'));set('--sl-nextpad',edge/nz('.x2-next'));
  set('--sl-w',w);set('--sl-left',LEFT);set('--sl-mainpx',main/nz('body>footer'));set('--sl-footpad',edge/nz('body>footer'));set('--sl-gap',GAP);H.style.setProperty('--sl-cols',cols);return true;}
function paint(){cancelAnimationFrame(raf);raf=requestAnimationFrame(draw);}
function draw(){
  var v=visible()&&sizes();H.classList.toggle('sl-on',v);
  if(!v){clear();return;}
  if(!deck){load(paint);return;}
  if(!strip)build();drawRest();if(run)wires();here();}
function thumb(n){var t=el('button','sl-t','<img alt="" loading="lazy" src="'+deck.s[n-1]+'"><b>'+label(n)+'</b>');t.type='button';t.dataset.n=n;t.style.aspectRatio=deck.w+'/'+deck.h;t.setAttribute('aria-label',longName(n)+': '+chapter(n));return t;}
function build(){
  strip=el('section','sl-strip','<header class="sl-head"><b>מצגת</b><small></small>'+'<span class="x2-deck sl-pdf" role="button" tabindex="0" data-deck="'+MAIN.id+'" title="פתיחת המצגת (PDF)" aria-label="פתיחת המצגת (PDF)">'+sv('<path d="M14 4h6v6M20 4l-8 8M10 5H5v14h14v-5"/>')+'</span>'+'<button type="button" data-s="x" title="חזרה לשקפים שליד הטקסט" aria-label="חזרה לשקפים שליד הטקסט">'+sv('<path d="M6 6l12 12M18 6 6 18"/>')+'</button></header><div class="sl-in"></div><button type="button" class="sl-back">'+sv('<path d="M12 19V5M6 11l6-6 6 6"/>')+'<span></span></button>');
  strip.setAttribute('aria-label','שקפי המצגת');inner=$('.sl-in',strip);
  deck.s.forEach(function(_,i){inner.appendChild(thumb(i+1));});
  lines=document.createElementNS('http://www.w3.org/2000/svg','svg');lines.setAttribute('class','sl-lines');
  grip=el('div','sl-grip','<i></i>');grip.setAttribute('role','separator');grip.setAttribute('aria-orientation','vertical');grip.setAttribute('aria-label','שינוי רוחב השקפים');grip.tabIndex=0;grip.title='גרירה משנה את רוחב השקפים. לחיצה כפולה מחזירה לברירת המחדל';
  document.body.appendChild(strip);document.body.appendChild(lines);document.body.appendChild(grip);
  $('[data-s=x]',strip).addEventListener('click',function(){runOff();});
  inner.addEventListener('scroll',function(){hidePop();requestAnimationFrame(wires);},{passive:true});
  grip.addEventListener('pointerdown',function(e){e.preventDefault();grip.setPointerCapture(e.pointerId);H.classList.add('sl-drag');});
  grip.addEventListener('pointermove',function(e){if(grip.hasPointerCapture(e.pointerId))width(2*(e.clientX-GAP/2)-BASE);   /* the block stays centred, so the edge moves at half speed */});
  ['pointerup','pointercancel'].forEach(function(k){grip.addEventListener(k,function(){H.classList.remove('sl-drag');});});
  grip.addEventListener('dblclick',function(){width(0);});
  grip.addEventListener('keydown',function(e){var d=e.key==='ArrowRight'?20:e.key==='ArrowLeft'?-20:0;if(d){e.preventDefault();e.stopPropagation();width(strip.offsetWidth+d);}});}
function width(w){WANT=w?Math.max(MINW,Math.round(w)):0;put('sl-w',WANT);paint();}

/* ---------- at rest: every slide beside its paragraph ---------- */
var SVG='http://www.w3.org/2000/svg',GX=10,GY=10,X0=10;
function drawRest(){
  var sy=scrollY,ar=deck.h/deck.w,X=LEFT+X0,w=W-X0-6,h=w*ar,cards=[],out='';
  if(rest)rest.remove();if(rlines)rlines.remove();
  rest=el('div','sl-rest');rest.setAttribute('aria-label','שקפים ליד הטקסט');rlines=document.createElementNS(SVG,'svg');rlines.setAttribute('class','sl-lines sl-abs');
  function P(d,n){return '<path d="'+d+'" data-n="'+n+'"/>';}
  function wire(g,y,n){var xe=X+w+3,mx=(xe+g.x)/2;return P('M'+g.x+' '+g.mid+' C'+mx+' '+g.mid+' '+mx+' '+y+' '+xe+' '+y,n);}
  /* one column. The slides of a paragraph stand apart when there is room and close into a pile (titles showing) when there is not */
  function place(gs,top,bb,peek,hard,k){var h=w*k*ar,y=top,a=gs.map(function(g,i){var next=i+1<gs.length?gs[i+1].y:g.bot,n=g.n.length;y=Math.max(y,g.y);
      var st=n>1?Math.max(peek,Math.min(h+GY,(next-y-GY-h)/(n-1))):0,p={g:g,y:y,st:st,sp:(n-1)*st};y+=p.sp+(hard?peek+6:h+GY);return p;}),lim=bb-h,lag=0;
    for(var i=a.length-1;i>=0;i--){a[i].y=Math.min(a[i].y,lim-a[i].sp);lim=a[i].y-(hard?peek+6:h+GY);lag=Math.max(lag,Math.abs(a[i].y-a[i].g.y));}
    return {a:a,k:k,ok:!a.length||a[0].y>=top-1,lag:lag};}
  topics.forEach(function(t){
    var ls=links.filter(function(l){return l.t===t&&!!l.shut===!t.open;});if(!ls.length)return;
    var tr=t.getBoundingClientRect(),top=tr.top+sy,bot=tr.bottom+sy;
    if(!t.open){                                     /* a closed chapter: one row of its slides, as many as fit */
      var mh=Math.min(tr.height-12,52),l=ls[0],mw=Math.min(mh/ar,w,Math.max(64,LEFT+X0+w-86)),yy;mh=mw*ar;yy=top+(tr.height-mh)/2;
      cards.push({n:l.n[0],l:l,x:X+w-mw,y:yy,w:mw,h:mh,mini:l.n.length});
      if(l.n.length>1&&LEFT+X0+w-mw-82>=2){var m=el('button','sl-more',l.n.length+' שקפים');m.type='button';m.title='פתיחת הפרק';m.style.cssText='left:'+(X+w-mw-82)+'px;top:'+(yy+mh/2-13)+'px';m.addEventListener('click',function(){t.open=true;});rest.appendChild(m);}
      out+=P('M'+(tr.left-2)+' '+(yy+mh/2)+' H'+(X+w+(l.n.length>1?8:4)),l.n[0]);return;}
    var gs=ls.map(function(l){var r=l.b.getBoundingClientRect();return {l:l,n:l.n.slice(),y:r.top+sy,x:r.left-7,mid:r.top+sy+Math.min(r.height/2,14),bot:bot-6};}).sort(function(a,b){return a.y-b.y;});
    /* a slide that already stands close by is not shown twice: the second paragraph gets its own line to it */
    var seen={};gs.forEach(function(g){g.also=[];g.n=g.n.filter(function(n){var q=seen[n];if(q&&g.y-q.y<innerHeight*.7){g.also.push(n);return false;}seen[n]=g;return true;});});
    var full=gs.filter(function(g){return g.n.length;}),bb=bot-4,best=null;
    /* the biggest slide that fits the chapter with every number showing; among equals, the one nearest its text */
    [.16,.13,.11].some(function(q){[0,1].forEach(function(hd){var p=place(full,top+6,bb,Math.max(34,w*q),hd,1);if(p.ok&&p.lag<=320&&(!best||p.lag<best.lag-60))best=p;});return best;});   /* first try: the titles show too */
    if(!best)[1,.92,.85,.77,.7].some(function(k){[[34,0],[28,0],[34,1],[28,1],[24,1]].forEach(function(q){var p=place(full,top+6,bb,q[0],q[1],k);if(!best||(p.ok&&!best.ok)||(p.ok&&p.lag<best.lag-60))best=p;});return best.ok;});
    if(!best.ok)[18,14].some(function(q){best=place(full,top+6,bb,q,1,.7);return best.ok;});
    var at={},cwd=w*best.k,h=cwd*ar;best.a.forEach(function(p){var g=p.g;p.y=Math.max(top+4,p.y);
      g.n.forEach(function(n,i){var y=p.y+i*p.st;cards.push({n:n,l:g.l,x:X+w-cwd,y:y,w:cwd,h:h});at[n]=y+(i<g.n.length-1?Math.min(p.st,h)/2:h/2);});
      /* one line for each part; slides that stand apart get their own */
      if(p.st<h)out+=wire(g,Math.max(p.y+10,Math.min(p.y+p.sp+h-10,g.mid)),g.n[0]);else g.n.forEach(function(n){out+=wire(g,at[n],n);});});
    gs.forEach(function(g){g.also.forEach(function(n){if(at[n]!=null)out+=wire(g,at[n],n);});out+='<circle cx="'+g.x+'" cy="'+g.mid+'" r="2.4" data-n="'+g.l.n[0]+'"/>';});});
  cards.forEach(function(k,i){var t=thumb(k.n);t.style.cssText='left:'+k.x+'px;top:'+k.y+'px;width:'+k.w+'px;height:'+k.h+'px;z-index:'+(i+1);if(k.mini)t.classList.add('mini',k.mini>1?'pile':'one');t._l=k.l;rest.appendChild(t);});
  rlines.innerHTML=out;document.body.appendChild(rlines);document.body.appendChild(rest);}
/* the part being read now gets the course colour */
function here(){var y0=innerHeight*.36,bd=1e9;cur=null;shown().forEach(function(l){var d=l.r.top>y0?l.r.top-y0:l.r.bottom<y0?y0-l.r.bottom:0;if(d<bd){bd=d;cur=l;}});
  if(rest)$$('.sl-t',rest).forEach(function(t){t.classList.toggle('now',!!cur&&!cur.shut&&cur.t===t._l.t&&cur.n.indexOf(+t.dataset.n)>=0);});}
function shown(){return links.filter(function(l){if(l.shut?l.t.open:!l.t.open)return false;var r=l.b.getBoundingClientRect();l.r=r;return r.height&&r.bottom>24&&r.top<innerHeight-10;});}

/* ---------- the gesture: scroll over the slides = run through the whole deck ---------- */
var calm=0,offT=0,lastRun=0;
function rects(box){var m={};$$('.sl-t',box).forEach(function(t){var r=t.getBoundingClientRect();if(r.bottom>-50&&r.top<innerHeight+50&&!m[t.dataset.n])m[t.dataset.n]=r;});return m;}
function fly(box,from){if(matchMedia('(prefers-reduced-motion:reduce)').matches)return;var to=rects(box);$$('.sl-t',box).forEach(function(t){var b=to[t.dataset.n],a=from[t.dataset.n];if(!b)return;
    if(a)t.animate([{transformOrigin:'0 0',transform:'translate('+(a.left-b.left)+'px,'+(a.top-b.top)+'px) scale('+a.width/b.width+')'},{transformOrigin:'0 0',transform:'none'}],{duration:240,easing:'cubic-bezier(.2,.8,.2,1)'});
    else t.animate([{opacity:0},{}],{duration:240});});}
function runOn(y){if(run||!strip)return;hidePop();mark(null);clearTimeout(offT);var from=rects(rest),best=null,bd=1e9,k;
  for(k in from){var c=from[k].top+from[k].height/2,d=Math.abs(c-y);if(d<bd){bd=d;best=k;}}
  run=true;H.classList.add('sl-run');$$('.sl-tip').forEach(function(x){x.remove();});put('sl-seen',(+get('sl-seen')||0)+1);
  if(best){var t=inner.children[best-1];inner.scrollTop=t.offsetTop+t.offsetHeight/2-(y-inner.getBoundingClientRect().top);}
  fly(inner,from);wires();}
function runOff(){if(!run)return;hidePop();var from=rects(inner);run=false;H.classList.remove('sl-run');here();fly(rest,from);}
function over(x){return on&&rest&&x>=LEFT-12&&x<LEFT+W+8;}
document.addEventListener('wheel',function(e){if(box){if(e.ctrlKey){e.preventDefault();if(e.deltaY>4)shut();}return;}
  if(!over(e.clientX))return;e.preventDefault();clearTimeout(offT);
  if(e.ctrlKey){var t=e.target.closest&&e.target.closest('.sl-t');if(t&&e.deltaY<-2)open(+t.dataset.n);return;}     /* pinch = full screen */
  if(Math.abs(e.deltaY)<Math.abs(e.deltaX))return;
  if(!run){calm+=Math.abs(e.deltaY);if(calm<12)return;runOn(e.clientY);}
  calm=0;lastRun=Date.now();inner.scrollTop+=e.deltaMode===1?e.deltaY*24:e.deltaY;},{passive:false,capture:true});
document.addEventListener('mousemove',function(e){if(!run||box)return;if(over(e.clientX)){clearTimeout(offT);offT=0;}else if(!offT)offT=setTimeout(function(){offT=0;runOff();},280);});
(function(){var y=null;document.addEventListener('touchstart',function(e){var t=e.touches[0];y=over(t.clientX)&&!box?t.clientY:null;if(y===null&&run&&!box)runOff();},{passive:true});
  document.addEventListener('touchmove',function(e){if(y===null)return;var t=e.touches[0];e.preventDefault();if(!run&&Math.abs(t.clientY-y)>8)runOn(t.clientY);if(run){inner.scrollTop+=y-t.clientY;y=t.clientY;}},{passive:false});})();

/* ---------- the lines: every part on the screen -> its slides ---------- */
function wires(vis){if(!run)return;if(!vis||!vis.forEach)vis=shown();
  var out='',near={},now={},S=inner.getBoundingClientRect(),edge=S.right,up=[],down=[];
  function P(d,n,c){return '<path d="'+d+'" data-n="'+n+'" class="'+c+'"/>';}
  vis.forEach(function(l){var miss=[[],[]],c=l===cur?'now':'',x2=l.r.left-(l.shut?0:7),y2=Math.max(14,Math.min(innerHeight-14,l.r.top+Math.min(l.r.height/2,l.shut?99:14))),mx;
    (l.shut?l.n.slice(0,1):l.n).forEach(function(n){var t=inner.children[n-1];if(!t)return;near[n]=1;if(l===cur)now[n]=1;
      var r=t.getBoundingClientRect(),off=r.top+r.height*.6<S.top?-1:r.top+r.height*.4>S.bottom?1:0;
      if(off){miss[off<0?0:1].push(n);return;}
      var last=r.right>edge-r.width*.6,y1=last?Math.max(S.top+8,Math.min(S.bottom-8,r.top+r.height/2)):r.bottom+ROW/2;mx=edge+(x2-edge)*.5;
      out+=P('M'+x2+' '+y2+' C'+mx+' '+y2+' '+mx+' '+y1+' '+edge+' '+y1+(last?' H'+(r.right+2):' H'+(r.right-14)+' Q'+(r.right-22)+' '+y1+' '+(r.right-22)+' '+(r.bottom+1)),n,c);});
    miss.forEach(function(m,i){if(m.length)(i?down:up).push({n:m[0],z:m[m.length-1],x:x2,y:y2,c:c});});
    out+='<circle cx="'+x2+'" cy="'+y2+'" r="'+(l===cur?3.2:2.4)+'" data-n="'+l.n[0]+'" class="'+c+'"/>';});
  /* a slide that is scrolled out of the strip: its line ends at the edge with the slide's number; a click brings it */
  [[up,S.top+13,1],[down,S.bottom-13,-1]].forEach(function(g){var by={},ks;g[0].forEach(function(o){var k=label(o.n)+(o.z!==o.n?'–'+local(o.z):'');(by[k]=by[k]||[]).push(o);});ks=Object.keys(by).sort(function(a,b){return g[2]*(by[a][0].n-by[b][0].n);});
    ks.forEach(function(k,i){var q=k.length>2?20:13,y=g[1]+g[2]*i*22,x=edge+q+2,nw=by[k].some(function(o){return o.c;});by[k].forEach(function(o){var mx=x+q+(o.x-x-q)*.5;out+=P('M'+o.x+' '+o.y+' C'+mx+' '+o.y+' '+mx+' '+y+' '+(x+q)+' '+y,o.n,o.c);});
      out+='<g class="sl-chip'+(nw?' now':'')+'" data-go="'+by[k][0].n+'"><rect x="'+(x-q)+'" y="'+(y-9)+'" width="'+2*q+'" height="18" rx="9"/><text x="'+x+'" y="'+(y+4)+'" direction="ltr">'+k+'</text></g>';});});
  lines.innerHTML=out;
  $$('.sl-t',inner).forEach(function(t){var n=t.dataset.n;t.classList.toggle('near',!!near[n]);t.classList.toggle('now',!!now[n]);});
  var k=Object.keys(now).map(Number),any=k.some(function(n){var r=inner.children[n-1].getBoundingClientRect();return r.bottom>S.top+r.height*.4&&r.top<S.bottom-r.height*.4;});
  var P0=k.length?part(k[0]):MAIN;
  $('.sl-head b',strip).textContent='מצגת'+(P0.tag?' '+P0.tag:'');
  $('small',strip).textContent=(k.length?(k.length>1?local(k[0])+'–'+local(k[k.length-1]):local(k[0]))+'/':'')+P0.pages;$('small',strip).dir='ltr';
  var b=$('.sl-back',strip);b.classList.toggle('in',!!k.length&&!any);
  if(k.length&&!any){b.dataset.go=k[0];b.classList.toggle('dn',inner.children[k[0]-1].getBoundingClientRect().top>S.top);$('span',b).textContent='חזרה לשקף '+label(k[0]);}}

/* ---------- light up slide + line + paragraph together ---------- */
var marked=null;
function mark(b){if(marked)marked.classList.remove('sl-mark');marked=b;if(b)b.classList.add('sl-mark');}
function heat(ns){[strip,rest].forEach(function(bx){if(bx)$$('.sl-t',bx).forEach(function(t){t.classList.toggle('hot',ns.indexOf(+t.dataset.n)>=0);});});
  [lines,rlines].forEach(function(bx){if(bx)$$('path',bx).forEach(function(p){p.classList.toggle('hot',!!p.dataset.n&&ns.indexOf(+p.dataset.n)>=0);});});}

/* ---------- enlarge ---------- */
var pop=null,popT=0;
function showPop(t){var n=+t.dataset.n;clearTimeout(popT);popT=setTimeout(function(){hidePop();var r=t.getBoundingClientRect(),w=Math.min(680,innerWidth*.44),h=w*deck.h/deck.w;
    pop=el('div','sl-pop','<img alt="" src="'+deck.s[n-1]+'">');pop.style.cssText='width:'+w+'px;left:'+(r.right+14)+'px;top:'+Math.max(10,Math.min(innerHeight-h-10,r.top+r.height/2-h/2))+'px';
    document.body.appendChild(pop);requestAnimationFrame(function(){if(pop)pop.classList.add('in');});},run?420:220);}
function hidePop(){clearTimeout(popT);if(pop)pop.remove();pop=null;}
document.addEventListener('mouseover',function(e){var t=e.target.closest&&e.target.closest('.sl-t');if(!t||t.contains(e.relatedTarget))return;var n=+t.dataset.n,h=t._l&&!t._l.shut?t._l:home(n);if(run&&Date.now()-lastRun<150)return;heat([n]);if(h&&h.t.open)mark(h.b);tip();if(matchMedia('(hover:hover)').matches)showPop(t);});
document.addEventListener('mouseout',function(e){var t=e.target.closest&&e.target.closest('.sl-t');if(!t||t.contains(e.relatedTarget))return;heat([]);mark(null);hidePop();});
/* the first times: say what the gesture is */
var tipped=false;function tip(){if(tipped||run||(+get('sl-seen')||0)>=2||!matchMedia('(hover:hover)').matches)return;tipped=true;var d=el('div','sl-tip','גלילה כאן מריצה את כל המצגת');d.style.width=W-16+'px';d.style.left=LEFT+8+'px';document.body.appendChild(d);setTimeout(function(){d.remove();},4200);}
var box=null,at=0,back=null;
function open(n){load(function(){hidePop();mark(null);heat([]);back=document.activeElement;at=Math.max(1,Math.min(deck.s.length,n));if(!box){box=el('div','sl-box');box.setAttribute('role','dialog');box.setAttribute('aria-modal','true');box.setAttribute('aria-label','שקף מוגדל');document.body.appendChild(box);box.addEventListener('click',boxClick);}show();});}
function show(){box.innerHTML='<div class="sl-bar"><b>'+longName(at)+' מתוך '+part(at).pages+'</b><small></small>'+(map[at]?'<button type="button" data-b="go">למקום בסיכום</button>':'')+'<button type="button" data-b="x" aria-label="סגירה">'+sv('<path d="M6 6l12 12M18 6 6 18"/>')+'</button></div>'+
  '<div class="sl-stage"><button type="button" data-b="p" aria-label="השקף הקודם"'+(at<2?' disabled':'')+'>'+sv('<path d="m9 6 6 6-6 6"/>')+'</button><div class="im"><img alt="'+longName(at)+'" src="'+deck.s[at-1]+'"></div><button type="button" data-b="n" aria-label="השקף הבא"'+(at>=deck.s.length?' disabled':'')+'>'+sv('<path d="m15 6-6 6 6 6"/>')+'</button></div>';
  $('small',box).textContent=chapter(at);$('[data-b=x]',box).focus();}
function shut(){if(box)box.remove();box=null;if(back&&back.focus)back.focus({preventScroll:true});}
function step(d){var k=at+d;if(k>=1&&k<=deck.s.length){at=k;show();}}
function jump(n){var h=home(n);if(!h)return;h.t.open=true;setTimeout(function(){scrollTo({top:h.b.getBoundingClientRect().top+scrollY-innerHeight*.3,behavior:'smooth'});mark(h.b);setTimeout(function(){mark(null);},1800);},60);}
function boxClick(e){var b=e.target.closest('[data-b]'),k=b&&b.dataset.b;if(k==='p')step(-1);else if(k==='n')step(1);else if(k==='go'){var n=at;shut();jump(n);}else if(k==='x'||(!b&&e.target.tagName!=='IMG'&&!e.target.closest('.sl-bar')))shut();}
document.addEventListener('keydown',function(e){if(!box){if(run&&e.key==='Escape')runOff();return;}if(e.key==='Escape')shut();else if(e.key==='ArrowLeft')step(1);else if(e.key==='ArrowRight')step(-1);else return;e.preventDefault();e.stopImmediatePropagation();},true);
document.addEventListener('click',function(e){var c=e.target.closest&&e.target.closest('.sl-chip,.sl-back');if(c){var q=inner.children[+c.dataset.go-1];inner.scrollTo({top:q.offsetTop-inner.clientHeight/2+q.offsetHeight/2,behavior:'smooth'});return;}
  var t=e.target.closest&&e.target.closest('.sl-t');if(t){e.preventDefault();open(+t.dataset.n);}});

/* ---------- on / off ---------- */
function set(v){on=v;put('sl-on',on?'1':'0');
  if(on&&pane&&!pane.classList.contains('on')){var a=$('#x2 a[data-pane="p-content"]');if(a)a.click();}paint();}
if(pane&&Object.keys(map).length){
  /* הכיבוי וההדלקה: בחלון "תצוגה" שליד העץ (nav2.js קורא את window.xSlides) */
  window.xSlides={on:function(){return on;},fits:function(){sizes();return fit;},toggle:function(){set(!on);}};
  var ro=new ResizeObserver(function(){if(visible())paint();});ro.observe(pane);
  addEventListener('resize',paint);addEventListener('load',paint);
  addEventListener('scroll',function(){hidePop();if(rest)requestAnimationFrame(function(){if(!on)return;here();if(run&&Date.now()-lastRun>400)wires();});},{passive:true});
  document.addEventListener('toggle',function(){if(on)paint();},true);
  new MutationObserver(function(){if(on)paint();}).observe(pane,{attributes:true,attributeFilter:['class']});
  var seen=H.className;new MutationObserver(function(){var c=H.className.replace(/\s*\b(sl-on|sl-drag|sl-run|x2-hide-top|x2-vw)\b/g,'');if(c!==seen){seen=c;if(on)paint();}}).observe(H,{attributes:true,attributeFilter:['class']});
  document.body.addEventListener('transitionend',function(e){if(e.target===document.body&&on)paint();});
  on=get('sl-on')!=='0';paint();}
}

/* ---------- start: after sign-in ---------- */
function css(){if($('link[data-slides]'))return;var l=el('link');l.rel='stylesheet';l.href=ROOT+'slides.css';l.setAttribute('data-slides','');document.head.appendChild(l);return l;}
(function start(n){
  if(!window.xAuth){if(n<100)setTimeout(function(){start(n+1);},100);return;}   /* auth.js הוא module ונטען אחרינו */
  window.xAuth.ready.then(function(c){if(!c)return;ctx=c;
    return read(['decks','_index']).then(function(d){if(!d)return;INDEX=JSON.parse(d.json||'{}');
      var go=function(){treeButtons();new MutationObserver(treeButtons).observe(document.body,{childList:true,subtree:true});lesson(INDEX[keyOf(location.href)]);syllabus();};
      var l=css();if(l){l.onload=go;l.onerror=go;}else go();});}).catch(function(){});
})(0);
})();
