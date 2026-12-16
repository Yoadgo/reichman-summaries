/* כניסה עם Google, סנכרון התקדמות ורישום שימוש (Firebase).
   נטען בכל עמוד כ-module. בלי הגדרות Firebase הקובץ לא נטען בכלל (ראו build_site.py).
   מה נשמר, לכל משתמש רק תחת users/{uid}:
     users/{uid}                 שם, מייל, כניסה ראשונה ואחרונה, מספר ימי ביקור
     users/{uid}/progress/{id}   לכל סיכום: סימוני "נלמד", מתי נפתח, זמן קריאה מצטבר, עד איזה אחוז מהעמוד נגלל (dp)
     users/{uid}/days/{תאריך}     לכל יום: זמן קריאה ופתיחות, גם לפי סיכום (s, o), לפי שעה עגולה (h) ולפי סוג מכשיר (dv)
   לא נשמרים: חיפושים, מיקום, כתובת IP. */
const me = document.querySelector('script[data-x-auth]');
const ROOT = me.dataset.root || '', SDK = me.dataset.sdk, CFG = JSON.parse(me.dataset.cfg);
const OPEN = me.dataset.open === '1';                       // עמוד שפתוח גם בלי כניסה (מה נשמר)
const BASE = new URL(ROOT || './', location.href).pathname;
const html = document.documentElement;
const sumTag = document.querySelector('script[data-page="summary"]');
const ls = {
  get(k){ try{ return JSON.parse(localStorage.getItem(k) || 'null'); }catch(e){ return null; } },
  raw(k){ try{ return localStorage.getItem(k); }catch(e){ return null; } },
  set(k, v){ try{ rawSet.call(localStorage, k, typeof v === 'string' ? v : JSON.stringify(v)); }catch(e){} },
  del(k){ try{ localStorage.removeItem(k); }catch(e){} }
};
const rawSet = Storage.prototype.setItem;
const esc = s => String(s == null ? '' : s).replace(/[&<>"]/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));
const today = () => { const d = new Date(); return d.getFullYear() + '-' + ('0' + (d.getMonth() + 1)).slice(-2) + '-' + ('0' + d.getDate()).slice(-2); };
const dec = p => { try{ return decodeURIComponent(p); }catch(e){ return p; } };
async function idOf(p){                                      // מזהה קצר וקבוע לסיכום, מתוך הנתיב שלו
  const b = await crypto.subtle.digest('SHA-1', new TextEncoder().encode(p.split('/').map(x => { try{ return encodeURIComponent(decodeURIComponent(x)); }catch(e){ return x; } }).join('/')));
  return [...new Uint8Array(b)].slice(0, 10).map(x => ('0' + x.toString(16)).slice(-2)).join('');
}

let A, F, auth, db, user = null, synced = null, isAdmin = false;
let ready; window.xAuth = {ready: new Promise(r => { ready = r; })};   // admin.js מחכה לזה

/* ---------- מסך הכניסה ---------- */
let gateEl = null;
function gate(state, msg){
  if(state === 'off'){ html.classList.remove('x-lock'); if(gateEl){ gateEl.remove(); gateEl = null; } return; }
  html.classList.add('x-lock');
  if(!gateEl){ gateEl = document.createElement('div'); gateEl.className = 'x-gate'; gateEl.setAttribute('role', 'dialog'); gateEl.setAttribute('aria-modal', 'true'); gateEl.setAttribute('aria-label', 'כניסה לאתר'); document.body.appendChild(gateEl); }
  const G = '<svg viewBox="0 0 48 48" aria-hidden="true"><path fill="#EA4335" d="M24 9.5c3.5 0 6.6 1.2 9.1 3.6l6.8-6.8C35.8 2.4 30.3 0 24 0 14.6 0 6.5 5.4 2.6 13.2l7.9 6.2C12.4 13.7 17.7 9.5 24 9.5z"/><path fill="#4285F4" d="M46.5 24.5c0-1.6-.1-3.1-.4-4.5H24v9h12.7c-.6 3-2.3 5.5-4.8 7.2l7.6 5.9c4.5-4.100 7-10.200 7-17.600z"/><path fill="#FBBC05" d="M10.500 28.600A14.500 14.500 0 0 1 9.500 24c0-1.600.3-3.200.8-4.600l-7.900-6.200A24 24 0 0 0 0 24c0 3.900.9 7.500 2.600 10.800z"/><path fill="#34A853" d="M24 48c6.500 0 11.900-2.100 15.900-5.800l-7.600-5.900c-2.100 1.400-4.900 2.300-8.300 2.300-6.300 0-11.600-4.200-13.500-10l-7.900 6.200C6.500 42.600 14.600 48 24 48z"/></svg>';
  const body = {
    wait: '<p class="x-gate-s">מתחבר…</p>',
    in: CFG.gis && window.google && google.accounts ? '<div class="x-gate-g"></div>'
      : '<button class="x-gate-b" type="button" data-a="in">' + G + '<span>כניסה עם Google</span></button>',
    busy: '<button class="x-gate-b" type="button" disabled>' + G + '<span>ממתין לחלון הכניסה…</span></button>',
    fail: '<button class="x-gate-b" type="button" data-a="retry"><span>לנסות שוב</span></button>'
  }[state];
  gateEl.innerHTML = '<div class="x-gate-c"><div class="x-gate-i">📚</div><h1>סיכומי לימודים</h1>' +
    '<p>האתר פתוח לכולם. נכנסים עם חשבון Google כדי שההתקדמות שלך תישמר בכל מכשיר.</p>' + body +
    (msg ? '<p class="x-gate-e" role="alert">' + esc(msg) + '</p>' : '') +
    '<p class="x-gate-n">נשמרים: השם והמייל שלך, אילו סיכומים פתחת, זמן קריאה וסימוני "נלמד". בעל האתר רואה את הנתונים האלה. <a href="' + ROOT + 'privacy/index.html">מה נשמר ולמה</a></p></div>';
  const b = gateEl.querySelector('[data-a]');
  if(b) b.addEventListener('click', () => b.dataset.a === 'in' ? signIn() : location.reload());
  const g = gateEl.querySelector('.x-gate-g');
  if(g) google.accounts.id.renderButton(g, {type: 'standard', theme: 'outline', size: 'large', shape: 'pill', text: 'signin_with', locale: 'he', width: 260});
  if(state === 'in' && INAPP) gateEl.querySelector('.x-gate-c').insertAdjacentHTML('beforeend',
    '<p class="x-gate-e">נראה שהאתר פתוח בתוך אפליקציה. אם הכניסה לא עובדת: לפתוח את הקישור ב-Safari (⋯ ← "פתח בדפדפן").</p>');
}

/* כניסה בכפתור הרשמי של Google (Google Identity Services): החלון של Google מחזיר אסימון ישירות לעמוד,
   ו-Firebase מקבל אותו ב-signInWithCredential. אין מעבר בדף הביניים של firebaseapp.com, שנשבר באייפון
   כי Safari מפריד ומוחק את האחסון שלו ("missing initial state"). בלי CFG.gis, או אם הסקריפט של Google
   לא נטען, חוזרים לחלון הקופץ הרגיל של Firebase. */
const INAPP = /FBAN|FBAV|Instagram|Line\/|LinkedInApp|Snapchat|TikTok|musical_ly/i.test(navigator.userAgent);
function loadGis(){
  return new Promise(res => {
    if(!CFG.gis) return res(false);
    const s = document.createElement('script'); s.src = 'https://accounts.google.com/gsi/client'; s.async = true;
    s.onload = () => {
      try{
        google.accounts.id.initialize({client_id: CFG.gis, ux_mode: 'popup', auto_select: false, itp_support: true,
          use_fedcm_for_button: true, callback: onGis});
        res(true);
      }catch(e){ res(false); }
    };
    s.onerror = () => res(false);
    document.head.appendChild(s);
  });
}
let gisP = null;
const loadGisOnce = () => gisP || (gisP = loadGis());
async function onGis(r){
  gate('busy');
  try{ await A.signInWithCredential(auth, A.GoogleAuthProvider.credential(r.credential)); }
  catch(e){ gate('in', e && e.code === 'auth/network-request-failed' ? 'אין חיבור לרשת. בדוק את החיבור ונסה שוב.' : 'הכניסה לא הצליחה. נסה שוב.'); }
}
async function signIn(){
  gate('busy');
  try{
    const p = new A.GoogleAuthProvider(); p.setCustomParameters({prompt: 'select_account'});
    await A.signInWithPopup(auth, p);
  }catch(e){
    const c = e && e.code || '';
    gate('in', c === 'auth/popup-blocked' ? 'הדפדפן חסם את חלון הכניסה. צריך לאשר חלונות קופצים לאתר הזה ולנסות שוב.'
      : c === 'auth/popup-closed-by-user' || c === 'auth/cancelled-popup-request' ? 'חלון הכניסה נסגר לפני שהכניסה הושלמה.'
      : c === 'auth/network-request-failed' ? 'אין חיבור לרשת. בדוק את החיבור ונסה שוב.'
      : c === 'auth/unauthorized-domain' ? 'הכתובת הזו עוד לא מאושרת לכניסה (הגדרה חסרה ב-Firebase).'
      : 'הכניסה לא הצליחה. נסה שוב.');
  }
}

/* ---------- כפתור החשבון בסרגל העליון ---------- */
let btn = null, menu = null;
function account(){
  const bar = document.querySelector('.topbar .wrap'); if(!bar) return;
  if(!user){ if(btn){ btn.remove(); btn = null; } if(menu){ menu.remove(); menu = null; } return; }
  if(!btn){
    btn = document.createElement('button'); btn.type = 'button'; btn.className = 'tool x-acc';
    btn.setAttribute('aria-haspopup', 'true'); btn.setAttribute('aria-expanded', 'false');
    bar.appendChild(btn);
    btn.addEventListener('click', e => { e.stopPropagation(); menu && !menu.hidden ? closeMenu() : openMenu(); });
    document.addEventListener('click', e => { if(menu && !menu.hidden && !menu.contains(e.target)) closeMenu(); });
    document.addEventListener('keydown', e => { if(e.key === 'Escape') closeMenu(); });
  }
  const name = user.displayName || user.email || '';
  btn.setAttribute('aria-label', 'החשבון שלי: ' + name); btn.title = name;
  btn.innerHTML = '<span class="x-acc-a">' + esc((name.trim()[0] || '?').toUpperCase()) + '</span>' + (synced === false ? '<i class="x-acc-w" title="לא מסונכרן"></i>' : '');
}
function closeMenu(){ if(menu){ menu.hidden = true; btn.setAttribute('aria-expanded', 'false'); } }
function openMenu(){
  if(!menu){ menu = document.createElement('div'); menu.className = 'x-acc-m'; document.body.appendChild(menu); }
  menu.innerHTML = '<div class="x-acc-h"><b>' + esc(user.displayName || '') + '</b><small>' + esc(user.email || '') + '</small>' +
    '<small class="x-acc-s' + (synced === false ? ' bad' : '') + '">' + (synced === false ? 'לא מסונכרן כרגע. הסימונים נשמרים בדפדפן ויעלו כשהחיבור יחזור.' : synced ? 'ההתקדמות מסונכרנת ✓' : 'מסנכרן…') + '</small></div>' +
    (isAdmin ? '<a href="' + ROOT + 'admin/index.html">דשבורד</a>' : '') +
    '<a href="' + ROOT + 'privacy/index.html">מה נשמר עליי</a>' +
    '<button type="button" data-a="wipe">מחיקת הנתונים שלי</button>' +
    '<button type="button" data-a="out">התנתקות</button>';
  menu.hidden = false; btn.setAttribute('aria-expanded', 'true');
  menu.querySelector('[data-a="out"]').addEventListener('click', () => A.signOut(auth));
  const w = menu.querySelector('[data-a="wipe"]');
  w.addEventListener('click', async e => {
    e.stopPropagation();
    if(w.dataset.sure !== '1'){ w.dataset.sure = '1'; w.textContent = 'בטוח? לחיצה נוספת מוחקת את כל מה שנשמר עליך'; w.classList.add('bad'); return; }
    w.disabled = true; w.textContent = 'מוחק…';
    try{ await wipe(); }catch(err){ w.disabled = false; w.textContent = 'המחיקה נכשלה. נסה שוב'; }
  });
}
async function wipe(){
  const u = user.uid;
  for(const sub of ['progress', 'days']){
    const snap = await F.getDocs(F.collection(db, 'users', u, sub));
    for(const d of snap.docs) await F.deleteDoc(d.ref);
  }
  await F.deleteDoc(F.doc(db, 'users', u));
  ls.del('x-sync'); ls.del('x-seen'); sessionStorage.removeItem('x-pull');
  await A.signOut(auth);
}

/* ---------- סנכרון: סימוני "נלמד" ו"קראתי" בין מכשירים ----------
   כל סיכום שומר את המצב שלו ב-localStorage במפתח sum:<נתיב העמוד>. כאן הוא מועתק לענן ובחזרה.
   הכלל: לכל סיכום המצב החדש יותר מנצח. בפעם הראשונה שדפדפן פוגש חשבון, הסימונים מתאחדים. */
const keyOf = p => 'sum:' + BASE + p, pOf = k => k.slice(4 + BASE.length);
let meta = ls.get('x-sync') || {}, dirty = new Set(), timer = 0, pulling = false;
const refP = async p => F.doc(db, 'users', user.uid, 'progress', await idOf(p));
function nLearned(st){ const m = st && st.learned || {}; let n = 0; for(const k in m) if(m[k]) n++; return n; }
async function push(p, extra){
  const raw = ls.raw(keyOf(p)), st = raw ? JSON.parse(raw) : null;
  const data = Object.assign({p, t: meta[p] || Date.now()}, st ? {st: raw, n: nLearned(st)} : {}, extra || {});
  await F.setDoc(await refP(p), data, {merge: true});
}
async function flush(){
  const list = [...dirty]; dirty.clear();
  try{ for(const p of list) await push(p); setSync(true); }
  catch(e){ list.forEach(p => dirty.add(p)); setSync(false); }
}
function setSync(ok){ if(synced !== ok){ synced = ok; account(); } }
Storage.prototype.setItem = function(k, v){                  // כל שמירה של סיכום מסומנת להעלאה
  rawSet.apply(this, arguments);
  if(this === localStorage && user && !pulling && typeof k === 'string' && k.indexOf('sum:' + BASE) === 0){
    const p = pOf(k); meta[p] = Date.now(); ls.set('x-sync', meta); dirty.add(p);
    clearTimeout(timer); timer = setTimeout(flush, 1500);
  }
};
async function pull(){
  const snap = await F.getDocs(F.collection(db, 'users', user.uid, 'progress'));
  const visits = ls.get('x-visits') || {}; let changed = false, vch = false; const seen = {};
  pulling = true;
  try{
    for(const d of snap.docs){
      const r = d.data(), p = r.p; if(!p) continue; seen[p] = 1;
      const k = keyOf(p), localRaw = ls.raw(k);
      if(r.st && r.st !== localRaw){
        if(!(p in meta) && localRaw){                         // דפדפן ישן פוגש חשבון: איחוד
          const a = JSON.parse(localRaw), b = JSON.parse(r.st);
          a.learned = Object.assign({}, b.learned || {}, a.learned || {});
          ls.set(k, a); meta[p] = Date.now(); dirty.add(p); changed = true;
        }else if((r.t || 0) > (meta[p] || 0)){ ls.set(k, r.st); meta[p] = r.t; changed = true; }
        else if((meta[p] || 0) > (r.t || 0)) dirty.add(p);
      }else if(!(p in meta)) meta[p] = r.t || Date.now();
      if(r.v && r.v.u && (!visits[r.v.u] || (visits[r.v.u].t || 0) < r.v.t)){ visits[r.v.u] = {d: r.v.d, t: r.v.t, title: r.v.title, course: r.v.course, cu: r.v.cu}; vch = true; }
    }
  }finally{ pulling = false; }
  for(let i = 0; i < localStorage.length; i++){               // מה שיש רק בדפדפן הזה עולה לענן
    const k = localStorage.key(i);
    if(k && k.indexOf('sum:' + BASE) === 0){ const p = pOf(k); if(!seen[p] && !(p in meta)){ meta[p] = Date.now(); dirty.add(p); } }
  }
  ls.set('x-sync', meta); if(vch) ls.set('x-visits', visits);
  if(dirty.size) await flush();
  return changed || vch;
}

/* ---------- רישום שימוש: כניסה, פתיחת סיכום, זמן קריאה ---------- */
async function touchUser(){
  if(ls.raw('x-seen') === user.uid + ' ' + today()) return;   // פעם ביום לכל דפדפן
  const ref = F.doc(db, 'users', user.uid), snap = await F.getDoc(ref);
  const data = {name: user.displayName || '', email: user.email || '', photo: user.photoURL || '', last: F.serverTimestamp(),
    dev: matchMedia('(max-width: 760px)').matches ? 'טלפון' : 'מחשב', visits: F.increment(1)};
  if(!snap.exists()) data.first = F.serverTimestamp();
  await F.setDoc(ref, data, {merge: true});
  ls.set('x-seen', user.uid + ' ' + today());
}
async function reading(){
  if(!sumTag) return;
  const p = location.pathname.slice(BASE.length), id = await idOf(p), u = dec(sumTag.dataset.u || p);
  const v = {u, d: today(), t: Date.now(), title: sumTag.dataset.title || document.title, course: sumTag.dataset.course || '', cu: sumTag.dataset.cu || ''};
  const day = () => F.doc(db, 'users', user.uid, 'days', today());
  await push(p, {v, title: v.title, course: v.course, opens: F.increment(1), last: F.serverTimestamp()});
  await F.setDoc(day(), {d: today(), opens: F.increment(1), o: {[id]: F.increment(1)}}, {merge: true});
  let act = Date.now(), acc = 0;
  // עומק קריאה: האחוז הרחוק ביותר בעמוד שהמשתמש הגיע אליו (נשמר רק כשהוא גדל)
  const dps = ls.get('x-dp') || {}; let dp = dps[id] || 0, dpSent = dp;
  const depth = () => { const h = document.documentElement.scrollHeight; if(h > 0) dp = Math.max(dp, Math.min(100, Math.round(100 * (scrollY + innerHeight) / h))); };
  addEventListener('scroll', depth, {passive: true}); depth();
  const dev = matchMedia('(max-width: 760px)').matches ? 'm' : 'd';
  ['scroll', 'keydown', 'pointermove', 'pointerdown', 'touchstart'].forEach(ev => addEventListener(ev, () => { act = Date.now(); }, {passive: true}));
  setInterval(() => { if(document.visibilityState === 'visible' && Date.now() - act < 120000) acc += 15; }, 15000);
  async function beat(){
    if(!acc || !user) return; const n = acc; acc = 0;
    try{
      const b = F.writeBatch(db);
      const more = dp > dpSent ? {dp} : {};
      b.set(await refP(p), Object.assign({secs: F.increment(n)}, more), {merge: true});
      b.set(day(), {d: today(), secs: F.increment(n), s: {[id]: F.increment(n)}, h: {[new Date().getHours()]: F.increment(n)}, dv: {[dev]: F.increment(n)}}, {merge: true});
      await b.commit(); setSync(true);
      if(more.dp){ dpSent = dp; dps[id] = dp; ls.set('x-dp', dps); }
    }catch(e){ acc += n; setSync(false); }
  }
  setInterval(beat, 60000);
  document.addEventListener('visibilitychange', () => { if(document.visibilityState === 'hidden') beat(); });
}

async function start(){
  try{
    if(ls.raw('x-sync-uid') !== user.uid){                    // חשבון אחר בדפדפן הזה: מתחילים סנכרון מחדש
      meta = {}; ls.set('x-sync', meta); ls.set('x-sync-uid', user.uid); sessionStorage.removeItem('x-pull');
    }
    await touchUser();
    const lastPull = +sessionStorage.getItem('x-pull') || 0;
    if(Date.now() - lastPull > 600000){
      const changed = await pull(); sessionStorage.setItem('x-pull', Date.now());
      if(changed && !sessionStorage.getItem('x-rl')){ sessionStorage.setItem('x-rl', '1'); location.reload(); return; }
    }
    sessionStorage.removeItem('x-rl');
    setSync(true);
    await reading();
    if(sessionStorage.getItem('x-adm') == null){
      try{ await F.getDoc(F.doc(db, 'admin', 'access')); sessionStorage.setItem('x-adm', '1'); }catch(e){ sessionStorage.setItem('x-adm', '0'); }
    }
    isAdmin = sessionStorage.getItem('x-adm') === '1';
  }catch(e){ setSync(false); }
}

/* ---------- הפעלה ---------- */
(async function boot(){
  const known = !!ls.raw('x-uid');
  if(!known && !OPEN) gate('wait');
  try{
    const [app, a, f] = await Promise.all([import(SDK + 'firebase-app.js'), import(SDK + 'firebase-auth.js'), import(SDK + 'firebase-firestore-lite.js'), known || OPEN ? 0 : loadGisOnce()]);
    A = a; F = f; const fb = app.initializeApp(CFG); auth = A.getAuth(fb); db = F.getFirestore(fb);
    if(CFG.emu){ A.connectAuthEmulator(auth, 'http://127.0.0.1:' + CFG.emu[0], {disableWarnings: true}); F.connectFirestoreEmulator(db, '127.0.0.1', CFG.emu[1]); }
  }catch(e){
    // Firebase לא נטען (אין רשת או חוסם): מי שכבר נכנס בעבר ממשיך לקרוא, אחרים רואים הסבר
    ready(null);
    if(!known && !OPEN) gate('fail', 'לא הצלחנו לטעון את הכניסה. ייתכן שאין חיבור לרשת או שחוסם פרסומות עוצר אותה.');
    return;
  }
  A.onAuthStateChanged(auth, u => {
    user = u;
    if(u){ ls.set('x-uid', u.uid); gate('off'); account(); start().then(() => ready({user: u, db, F, A, auth, isAdmin})); }
    else{ ls.del('x-uid'); sessionStorage.removeItem('x-adm'); isAdmin = false; account(); if(!OPEN) loadGisOnce().then(() => gate('in')); }
  });
})();
