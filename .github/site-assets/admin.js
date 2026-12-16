/* הדשבורד האחורי. הנתונים מוגנים בכללי Firestore: רק בעל האתר יכול לקרוא אותם,
   ולכן העמוד הזה ריק לכל מי שאינו בעל האתר, גם אם הגיע לכתובת.
   שלוש לשוניות שימוש (סקירה / משתמשים / תוכן) עם בורר תקופה משותף, ולשוניות חיצוניות:
   קובץ admin-<שם>.js ליד הקובץ הזה, שמייצא default function(el, ctx). */
const me = document.querySelector('script[data-x-admin]'), ROOT = me.dataset.root || '';
const BASE = new URL(ROOT || './', location.href).pathname;
const box = document.getElementById('x-admin');
const esc = s => String(s == null ? '' : s).replace(/[&<>"]/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));
const DAY = 864e5;
const dur = s => { s = s || 0; if(s < 60) return s ? 'פחות מדקה' : '0'; const m = Math.round(s / 60); return m < 60 ? m + ' דק׳' : Math.floor(m / 60) + ':' + ('0' + m % 60).slice(-2) + ' שע׳'; };
const when = t => { if(!t) return ''; const d = t.toDate ? t.toDate() : new Date(t), now = new Date();
  const hm = ('0' + d.getHours()).slice(-2) + ':' + ('0' + d.getMinutes()).slice(-2), k = dayKey(d);
  return (k === dayKey(now) ? 'היום' : k === dayKey(new Date(now - DAY)) ? 'אתמול' : d.getDate() + '.' + (d.getMonth() + 1)) + ' ' + hm; };
const dayKey = d => d.getFullYear() + '-' + ('0' + (d.getMonth() + 1)).slice(-2) + '-' + ('0' + d.getDate()).slice(-2);
const ago = n => dayKey(new Date(Date.now() - n * DAY));
const sum = (a, f) => a.reduce((x, y) => x + (f(y) || 0), 0);
const vals = o => Object.values(o || {});
const state = (el, cls, text) => { el.innerHTML = '<p class="x-adm-state ' + cls + '">' + text + '</p>'; };
const KIND = {lesson: 'שיעור', reading: 'קריאה', practice: 'תרגול', combined: 'סיכום כולל', page: 'עמוד קורס'};
async function idOf(p){ const b = await crypto.subtle.digest('SHA-1', new TextEncoder().encode(p.split('/').map(x => { try{ return encodeURIComponent(decodeURIComponent(x)); }catch(e){ return x; } }).join('/')));
  return [...new Uint8Array(b)].slice(0, 10).map(x => ('0' + x.toString(16)).slice(-2)).join(''); }

/* ---------- טבלה עם מיון בלחיצה על כותרת ----------
   cols: [כותרת, פונקציית ערך למיון, פונקציית תצוגה (לא חובה)]. */
function table(el, cols, rows, opt){
  opt = opt || {}; let by = opt.by == null ? -1 : opt.by, dir = -1, full = !opt.limit || rows.length <= opt.limit;
  function draw(){
    let list = by < 0 ? rows : rows.slice().sort((a, b) => { const x = cols[by][1](a), y = cols[by][1](b); return (x > y ? 1 : x < y ? -1 : 0) * dir; });
    if(!full) list = list.slice(0, opt.limit);
    el.innerHTML = '<div class="x-adm-tw"><table class="x-adm-t"><thead><tr>' + cols.map((c, i) => '<th><button type="button" data-c="' + i + '"' + (i === by ? ' class="on"' : '') + '>' + c[0] + (i === by ? (dir < 0 ? ' ↓' : ' ↑') : '') + '</button></th>').join('') +
      '</tr></thead><tbody>' + list.map(r => '<tr' + (opt.click ? ' data-r="' + rows.indexOf(r) + '" tabindex="0"' : '') + '>' + cols.map(c => '<td>' + (c[2] || c[1])(r) + '</td>').join('') + '</tr>').join('') + '</tbody></table></div>' +
      (full ? '' : '<button type="button" class="x-adm-more">להציג את כל ' + rows.length + ' השורות</button>');
    const more = el.querySelector('.x-adm-more'); if(more) more.addEventListener('click', () => { full = true; draw(); });
    el.querySelectorAll('th button').forEach(b => b.addEventListener('click', () => { const i = +b.dataset.c; if(i === by) dir = -dir; else { by = i; dir = typeof cols[i][1](rows[0]) === 'string' ? 1 : -1; } draw(); }));
    if(opt.click) el.querySelectorAll('tr[data-r]').forEach(tr => { const go = () => opt.click(rows[+tr.dataset.r]); tr.addEventListener('click', go); tr.addEventListener('keydown', e => { if(e.key === 'Enter') go(); }); });
  }
  draw();
}
const bars = (items, fmt) => { const max = Math.max(1, ...items.map(i => i[1]));   // עמודות אופקיות להשוואה
  return '<div class="x-adm-hb">' + items.map(i => '<div><span>' + esc(i[0]) + '</span><i><b style="width:' + Math.max(1, Math.round(100 * i[1] / max)) + '%"></b></i><em>' + fmt(i[1]) + (i[2] ? '<small>' + i[2] + '</small>' : '') + '</em></div>').join('') + '</div>'; };

/* ---------- טעינה אחת לכל הלשוניות ---------- */
let DATA = null, PERIOD = 7;
async function load({db, F}){
  const [us, idx] = await Promise.all([F.getDocs(F.collection(db, 'users')), fetch(ROOT + 'admin-index.json').then(r => r.ok ? r.json() : []).catch(() => [])]);
  const users = await Promise.all(us.docs.map(async d => {
    const [pr, dy] = await Promise.all([F.getDocs(F.collection(db, 'users', d.id, 'progress')),
      F.getDocs(F.query(F.collection(db, 'users', d.id, 'days'), F.orderBy('d', 'desc'), F.limit(180)))]);
    const u = Object.assign({id: d.id, prog: pr.docs.map(x => Object.assign({id: x.id}, x.data())), days: dy.docs.map(x => x.data())}, d.data());
    u.lastMs = u.last && u.last.toMillis ? u.last.toMillis() : 0; u.firstMs = u.first && u.first.toMillis ? u.first.toMillis() : 0;
    return u;
  }));
  const sums = {};                                            // כל סיכום באתר, לפי המזהה שלו
  for(const s of idx){ const p = new URL(ROOT + s.u, location.href).pathname.slice(BASE.length); sums[await idOf(p)] = {title: s.t, course: s.c, kind: s.k, total: s.n, site: true}; }
  users.forEach(u => u.prog.forEach(p => { if(!sums[p.id]) sums[p.id] = {title: p.title || p.p, course: p.course || '', kind: '', total: 0}; }));
  DATA = {users, sums};
}
/* מה שקרה בתקופה: לכל משתמש הימים שבטווח, ולכל סיכום קוראים / פתיחות / זמן */
function slice(period){
  const from = period ? ago(period - 1) : '', prevFrom = period ? ago(2 * period - 1) : '';
  const inP = d => !period || d.d >= from, inPrev = d => period && d.d >= prevFrom && d.d < from;
  const users = DATA.users.map(u => {
    const days = u.days.filter(inP), ids = {};
    if(period) days.forEach(d => { for(const k in d.s || {}) ids[k] = 1; for(const k in d.o || {}) ids[k] = 1; });
    else u.prog.forEach(p => { if(p.opens) ids[p.id] = 1; });
    return {u, days, secs: period ? sum(days, d => d.secs) : sum(u.prog, p => p.secs), opens: period ? sum(days, d => d.opens) : sum(u.prog, p => p.opens), read: Object.keys(ids), prev: u.days.filter(inPrev)};
  });
  const sums = {};
  for(const id in DATA.sums) sums[id] = Object.assign({id, readers: 0, opens: 0, secs: 0, dps: [], marked: 0}, DATA.sums[id]);
  users.forEach(x => x.read.forEach(id => { const s = sums[id]; if(!s) return; const p = x.u.prog.find(p => p.id === id) || {};
    s.readers++; if(p.dp) s.dps.push(p.dp); if(p.n) s.marked++;
    s.secs += period ? sum(x.days, d => (d.s || {})[id]) : p.secs || 0;
    s.opens += period ? sum(x.days, d => (d.o || {})[id]) : p.opens || 0; }));
  vals(sums).forEach(s => { s.avg = s.readers ? Math.round(s.secs / s.readers) : 0; s.dp = s.dps.length ? Math.round(sum(s.dps, x => x) / s.dps.length) : 0; s.mark = s.readers ? Math.round(100 * s.marked / s.readers) : 0; });
  return {period, from, users, sums};
}
const tagOf = u => { const d14 = u.days.filter(d => d.d >= ago(13)).length;
  return d14 >= 3 ? ['קבוע', 'a'] : u.lastMs < Date.now() - 14 * DAY ? ['לא פעיל', 'd'] : u.days.length <= 1 && (u.visits || 0) <= 1 ? ['חד פעמי', 'c'] : ['חוזר', 'b']; };
const pName = () => PERIOD ? 'ב-' + PERIOD + ' הימים האחרונים' : 'מאז ההתחלה';

/* ---------- סקירה: מה קורה באתר ---------- */
function overview(el){
  const S = slice(PERIOD), act = S.users.filter(x => x.days.length || (!PERIOD && x.u.lastMs));
  const k = (now, prev, label, fmt) => { fmt = fmt || (x => x); let d = '';
    if(PERIOD && prev != null){ const diff = now - prev; d = '<small class="' + (diff > 0 ? 'up' : diff < 0 ? 'down' : '') + '">' + (diff > 0 ? '▲ ' : diff < 0 ? '▼ ' : '') + (diff ? fmt(Math.abs(diff)) : 'בלי שינוי') + ' מהתקופה הקודמת</small>'; }
    return '<div><b>' + fmt(now) + '</b><span>' + label + '</span>' + d + '</div>'; };
  const fromMs = PERIOD ? Date.now() - PERIOD * DAY : 0, prevMs = Date.now() - 2 * PERIOD * DAY;
  const n = PERIOD || 30, days = [];
  for(let i = n - 1; i >= 0; i--){ const d = new Date(Date.now() - i * DAY), key = dayKey(d), us = DATA.users.filter(u => u.days.some(x => x.d === key));
    days.push({label: d.getDate() + '.' + (d.getMonth() + 1), n: us.length, secs: sum(us, u => u.days.find(x => x.d === key).secs)}); }
  const maxS = Math.max(1, ...days.map(d => d.secs));
  const heat = [...Array(7)].map(() => Array(24).fill(0)); let hAny = 0; const dv = {m: 0, d: 0};
  S.users.forEach(x => x.days.forEach(d => { const wd = new Date(d.d + 'T12:00').getDay(); for(const h in d.h || {}){ heat[wd][+h] += d.h[h]; hAny += d.h[h]; } dv.m += (d.dv || {}).m || 0; dv.d += (d.dv || {}).d || 0; }));
  const maxH = Math.max(1, ...heat.flat()), WD = ['א׳', 'ב׳', 'ג׳', 'ד׳', 'ה׳', 'ו׳', 'ש׳'], dvT = dv.m + dv.d;
  el.innerHTML = '<div class="x-adm-k">' +
    k(act.length, S.users.filter(x => x.prev.length).length, 'משתמשים שקראו ' + pName()) +
    k(DATA.users.filter(u => u.firstMs >= fromMs).length, PERIOD ? DATA.users.filter(u => u.firstMs >= prevMs && u.firstMs < fromMs).length : null, 'משתמשים חדשים') +
    k(sum(S.users, x => x.secs), sum(S.users, x => sum(x.prev, d => d.secs)), 'זמן קריאה', dur) +
    k(sum(S.users, x => x.opens), sum(S.users, x => sum(x.prev, d => d.opens)), 'פתיחות סיכום') + '</div>' +
    '<h2>פעילות יומית' + (PERIOD ? '' : ' (30 הימים האחרונים)') + '</h2><div class="x-adm-bars' + (n > 14 ? ' many' : '') + '">' + days.map(d => '<div title="' + d.label + ': ' + d.n + ' משתמשים, ' + dur(d.secs) + '"><i style="height:' + Math.round(100 * d.secs / maxS) + '%"></i><b>' + (d.n || '') + '</b><span>' + d.label + '</span></div>').join('') + '</div>' +
    '<p class="x-adm-note">גובה העמודה: זמן קריאה. המספר מעליה: כמה משתמשים קראו באותו יום. הימים מתקדמים משמאל לימין.</p>' +
    '<h2>מתי קוראים</h2>' + (hAny ? '<div class="x-adm-tw ltr"><div class="x-adm-heat"><div class="hd"><span></span>' + [...Array(24)].map((_, h) => '<span>' + (h % 3 ? '' : h) + '</span>').join('') + '</div>' +
      heat.map((row, i) => '<div><span>' + WD[i] + '</span>' + row.map((v, h) => '<i title="יום ' + WD[i] + ' ' + h + ':00, ' + dur(v) + '" style="--v:' + (v ? Math.max(12, Math.round(100 * v / maxH)) : 0) + '"></i>').join('') + '</div>').join('') + '</div></div>' +
      '<p class="x-adm-note">שורה לכל יום בשבוע, עמודה לכל שעה (משמאל חצות, מימין סוף היום). כהה יותר = יותר זמן קריאה.</p>'
      : '<p class="x-adm-state">הנתון הזה נאסף מ-16.12.2026. הוא יופיע אחרי הקריאה הראשונה.</p>') +
    '<h2>מחשב מול טלפון</h2>' + (dvT ? '<div class="x-adm-split"><i style="width:' + Math.round(100 * dv.d / dvT) + '%"></i></div><p class="x-adm-note">מחשב ' + Math.round(100 * dv.d / dvT) + '% · טלפון ' + Math.round(100 * dv.m / dvT) + '% (לפי זמן קריאה)</p>'
      : '<p class="x-adm-state">הנתון הזה נאסף מ-16.12.2026. הוא יופיע אחרי הקריאה הראשונה.</p>');
}

/* ---------- משתמשים: מי משתמש ואיך ---------- */
function usersTab(el){
  const S = slice(PERIOD);
  el.innerHTML = '<div class="x-adm-tbl"></div><div class="x-adm-d" hidden></div><p class="x-adm-note">קבוע: 3 ימי קריאה ומעלה ב-14 הימים האחרונים. לא פעיל: לא נכנס יותר מ-14 יום. לחיצה על שורה פותחת פירוט.</p>';
  const det = el.querySelector('.x-adm-d');
  table(el.querySelector('.x-adm-tbl'), [
    ['שם', x => x.u.name || x.u.email || '', x => { const t = tagOf(x.u); return '<b>' + esc(x.u.name || 'ללא שם') + '</b> <span class="x-adm-tag ' + t[1] + '">' + t[0] + '</span><small>' + esc(x.u.email) + '</small>'; }],
    ['כניסה אחרונה', x => x.u.lastMs, x => when(x.u.last) + (x.u.dev ? '<small>' + esc(x.u.dev) + '</small>' : '')],
    ['ימי קריאה', x => x.days.length],
    ['זמן קריאה', x => x.secs, x => dur(x.secs)],
    ['סיכומים שנקראו', x => x.read.length],
    ['נושאים שנלמדו', x => sum(x.u.prog, p => p.n)]
  ], S.users, {by: 1, click: x => card(x.u)});
  function card(u){
    const strip = []; for(let i = 29; i >= 0; i--){ const d = new Date(Date.now() - i * DAY), day = u.days.find(x => x.d === dayKey(d)); strip.push([d.getDate() + '.' + (d.getMonth() + 1), day ? day.secs || 1 : 0]); }
    const maxD = Math.max(1, ...strip.map(s => s[1])), byC = {};
    u.prog.forEach(p => { const c = (DATA.sums[p.id] || {}).course || p.course || 'אחר'; byC[c] = (byC[c] || 0) + (p.secs || 0); });
    const list = u.prog.filter(p => p.opens);
    det.hidden = false;
    det.innerHTML = '<h3>' + esc(u.name || u.email) + ' <button type="button" class="x-btn ghost">סגירה</button></h3>' +
      '<p class="x-adm-note">כניסה ראשונה: ' + (when(u.first) || 'לא ידוע') + ' · ימי ביקור באתר: ' + (u.visits || 0) + '</p>' +
      '<h4>30 הימים האחרונים</h4><div class="x-adm-strip">' + strip.map(s => '<i title="' + s[0] + ': ' + (s[1] ? dur(s[1]) : 'לא קרא') + '" style="--v:' + (s[1] ? Math.max(20, Math.round(100 * s[1] / maxD)) : 0) + '"></i>').join('') + '</div>' +
      '<p class="x-adm-note">ריבוע לכל יום. משמאל לפני 30 יום, מימין היום. כהה יותר = יותר קריאה.</p>' +
      (list.length ? '<h4>זמן קריאה לפי קורס</h4>' + bars(Object.entries(byC).sort((a, b) => b[1] - a[1]), dur) + '<h4>הסיכומים שקרא</h4><div class="x-adm-tbl2"></div>' : '<p class="x-adm-state">המשתמש עוד לא פתח סיכום.</p>');
    if(list.length) table(det.querySelector('.x-adm-tbl2'), [
      ['סיכום', p => (DATA.sums[p.id] || {}).title || p.title || '', p => '<b>' + esc((DATA.sums[p.id] || {}).title || p.title || p.p) + '</b><small>' + esc((DATA.sums[p.id] || {}).course || p.course || '') + '</small>'],
      ['נפתח לאחרונה', p => (p.v && p.v.t) || 0, p => when(p.v && p.v.t)],
      ['פתיחות', p => p.opens || 0],
      ['זמן קריאה', p => p.secs || 0, p => dur(p.secs)],
      ['עומק קריאה', p => p.dp || 0, p => p.dp ? p.dp + '%' : '<small>אין נתון</small>'],
      ['נושאים שנלמדו', p => p.n || 0, p => (p.n || 0) + ((DATA.sums[p.id] || {}).total ? ' מתוך ' + DATA.sums[p.id].total : '')]
    ], list, {by: 1, limit: 8});
    det.querySelector('button').addEventListener('click', () => { det.hidden = true; });
    det.scrollIntoView({block: 'nearest', behavior: 'smooth'});
  }
}

/* ---------- תוכן: מה באמת משמש אנשים ---------- */
function content(el){
  const S = slice(PERIOD), all = vals(S.sums), read = all.filter(s => s.readers);
  if(!read.length){ state(el, '', 'עוד לא נפתח אף סיכום ' + pName() + '.'); return; }
  const group = key => { const g = {}; S.users.forEach(x => { const seen = {}; x.read.forEach(id => { const s = S.sums[id]; if(!s) return; const k = key(s); g[k] = g[k] || {secs: 0, users: 0}; if(!seen[k]){ seen[k] = 1; g[k].users++; } }); });
    read.forEach(s => { g[key(s)].secs += s.secs; }); return Object.entries(g).sort((a, b) => b[1].secs - a[1].secs).map(e => [e[0], e[1].secs, e[1].users + ' קוראים']); };
  const mini = (title, note, list, f) => '<div><h3>' + title + '</h3><p class="x-adm-note">' + note + '</p>' + (list.length ? '<ul>' + list.map(s => '<li><b>' + esc(s.title) + '</b><small>' + esc(s.course) + (f ? ' · ' + f(s) : '') + '</small></li>').join('') + '</ul>' : '<p class="x-adm-note">אין כרגע.</p>') + '</div>';
  const useful = read.filter(s => s.avg >= 180).sort((a, b) => b.readers - a.readers || b.avg - a.avg).slice(0, 5);
  const left = read.filter(s => s.opens >= 2 && s.secs / s.opens < 60).sort((a, b) => b.opens - a.opens).slice(0, 5);
  const never = all.filter(s => s.site && !DATA.users.some(u => u.prog.some(p => p.id === s.id && p.opens)));
  el.innerHTML = '<h2>לפי קורס</h2>' + bars(group(s => s.course || 'אחר'), dur) +
    '<h2>לפי סוג</h2>' + bars(group(s => KIND[s.kind] || 'אחר'), dur) +
    '<p class="x-adm-note">אורך העמודה: זמן קריאה ' + pName() + '.</p>' +
    '<h2>כל הסיכומים שנקראו</h2><div class="x-adm-tbl"></div>' +
    '<p class="x-adm-note">עומק קריאה: עד איזה אחוז מהעמוד הקוראים גללו, בממוצע (נאסף מ-16.12.2026). סימנו נלמד: אחוז הקוראים שסימנו לפחות נושא אחד. שני אלה מחושבים מאז ההתחלה, לא רק לתקופה.</p>' +
    '<h2>במה להשקיע</h2><div class="x-adm-3">' +
    mini('הכי שימושיים', 'הרבה קוראים, 3 דקות ומעלה לקורא.', useful, s => s.readers + ' קוראים, ' + dur(s.avg) + ' בממוצע') +
    mini('נפתחים ונעזבים', 'נפתחו פעמיים ומעלה, פחות מדקה לפתיחה.', left, s => s.opens + ' פתיחות, ' + dur(s.secs)) +
    mini('אף אחד לא פתח', never.length + ' סיכומים באתר שאין להם קורא, מאז ההתחלה.', never.slice(0, 8)) + '</div>' +
    (never.length > 8 ? '<p class="x-adm-note">ועוד ' + (never.length - 8) + ' סיכומים שלא נפתחו.</p>' : '');
  table(el.querySelector('.x-adm-tbl'), [
    ['סיכום', s => s.title, s => '<b>' + esc(s.title) + '</b><small>' + esc(s.course) + (KIND[s.kind] ? ' · ' + KIND[s.kind] : '') + '</small>'],
    ['קוראים', s => s.readers], ['פתיחות', s => s.opens],
    ['זמן קריאה', s => s.secs, s => dur(s.secs)], ['ממוצע לקורא', s => s.avg, s => dur(s.avg)],
    ['עומק קריאה', s => s.dp, s => s.dp ? s.dp + '%' : '<small>אין נתון</small>'],
    ['סימנו נלמד', s => s.mark, s => s.mark + '%']
  ], read, {by: 1, limit: 12});
}

/* ---------- שלד: לשוניות ובורר תקופה ---------- */
const USAGE = {overview, users: usersTab, content};
const TABS = [['overview', 'סקירה'], ['users', 'משתמשים'], ['content', 'תוכן'], ['agent', 'סוכן']];
function ext(name){ return async (el, ctx) => {
  try{ const m = await import(new URL(ROOT + 'admin-' + name + '.js', location.href).href); await m.default(el, ctx); }
  catch(e){ el.innerHTML = '<p class="x-adm-state">הלשונית הזו עוד לא חוברה.</p>'; }
}; }
(async function(){
  state(box, '', 'טוען…');
  const ctx = window.xAuth && await window.xAuth.ready;
  if(!ctx){ state(box, 'bad', 'הכניסה לא נטענה. בדוק את החיבור לרשת ורענן את העמוד.'); return; }
  try{ await ctx.F.getDoc(ctx.F.doc(ctx.db, 'admin', 'access')); }
  catch(e){ state(box, '', 'העמוד הזה זמין רק לבעל האתר.'); return; }
  box.innerHTML = '<div class="x-adm-top"><div class="x-adm-tabs" role="tablist">' + TABS.map(t => '<button type="button" role="tab" data-t="' + t[0] + '">' + t[1] + '</button>').join('') + '</div>' +
    '<div class="x-adm-per" role="group" aria-label="תקופה">' + [[7, '7 ימים'], [30, '30 ימים'], [0, 'הכול']].map(p => '<button type="button" data-p="' + p[0] + '">' + p[1] + '</button>').join('') + '</div></div>' +
    TABS.map(t => '<section class="x-adm-pane" data-pane="' + t[0] + '" hidden></section>').join('');
  let cur = '', extDone = {};
  async function show(id){
    cur = id; const usage = id in USAGE, el = box.querySelector('[data-pane="' + id + '"]');
    box.querySelectorAll('[data-t]').forEach(b => b.setAttribute('aria-selected', b.dataset.t === id));
    box.querySelectorAll('[data-pane]').forEach(p => { p.hidden = p.dataset.pane !== id; });
    box.querySelector('.x-adm-per').hidden = !usage;
    box.querySelectorAll('[data-p]').forEach(b => b.setAttribute('aria-pressed', +b.dataset.p === PERIOD));
    history.replaceState(null, '', '#' + id);
    if(!usage){ if(!extDone[id]){ extDone[id] = 1; state(el, '', 'טוען…'); ext(id)(el, ctx); } return; }
    if(!DATA){ state(el, '', 'טוען…');
      try{ await load(ctx); }
      catch(e){ el.innerHTML = '<p class="x-adm-state bad">טעינת הנתונים נכשלה. <button type="button" class="x-btn">לנסות שוב</button></p>'; el.querySelector('button').addEventListener('click', () => show(id)); return; }
    }
    if(cur !== id) return;
    if(!DATA.users.length){ state(el, '', 'עוד אין נתונים. הם יופיעו אחרי הכניסה הראשונה של משתמש לאתר.'); return; }
    USAGE[id](el);
  }
  box.querySelectorAll('[data-t]').forEach(b => b.addEventListener('click', () => show(b.dataset.t)));
  box.querySelectorAll('[data-p]').forEach(b => b.addEventListener('click', () => { PERIOD = +b.dataset.p; show(cur); }));
  const h = location.hash.slice(1);
  show(TABS.some(t => t[0] === h) ? h : 'overview');
})();
