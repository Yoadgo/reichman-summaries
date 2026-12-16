/* הדשבורד האחורי. הנתונים מוגנים בכללי Firestore: רק בעל האתר יכול לקרוא אותם,
   ולכן העמוד הזה ריק לכל מי שאינו בעל האתר, גם אם הגיע לכתובת.
   לשונית נוספת: קובץ admin-<שם>.js ליד הקובץ הזה, שמייצא default function(el, ctx). */
const me = document.querySelector('script[data-x-admin]'), ROOT = me.dataset.root || '';
const box = document.getElementById('x-admin');
const esc = s => String(s == null ? '' : s).replace(/[&<>"]/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));
const dur = s => { s = s || 0; if(s < 60) return s ? 'פחות מדקה' : '0'; const m = Math.round(s / 60); return m < 60 ? m + ' דק׳' : Math.floor(m / 60) + ':' + ('0' + m % 60).slice(-2) + ' שע׳'; };
const when = t => { if(!t) return ''; const d = t.toDate ? t.toDate() : new Date(t), n = Math.floor((Date.now() - d) / 864e5);
  const hm = ('0' + d.getHours()).slice(-2) + ':' + ('0' + d.getMinutes()).slice(-2);
  return (n <= 0 && d.getDate() === new Date().getDate() ? 'היום' : n <= 1 ? 'אתמול' : d.getDate() + '.' + (d.getMonth() + 1)) + ' ' + hm; };
const dayKey = d => d.getFullYear() + '-' + ('0' + (d.getMonth() + 1)).slice(-2) + '-' + ('0' + d.getDate()).slice(-2);
const state = (cls, text) => { box.innerHTML = '<p class="x-adm-state ' + cls + '">' + text + '</p>'; };

const TABS = [['usage', 'שימוש', usage], ['agent', 'סוכן', ext('agent')]];
function ext(name){ return async (el, ctx) => {
  try{ const m = await import(new URL(ROOT + 'admin-' + name + '.js', location.href).href); await m.default(el, ctx); }
  catch(e){ el.innerHTML = '<p class="x-adm-state">הלשונית הזו עוד לא חוברה.</p>'; }
}; }

(async function(){
  state('', 'טוען…');
  const ctx = window.xAuth && await window.xAuth.ready;
  if(!ctx){ state('bad', 'הכניסה לא נטענה. בדוק את החיבור לרשת ורענן את העמוד.'); return; }
  const {db, F} = ctx;
  try{ await F.getDoc(F.doc(db, 'admin', 'access')); }
  catch(e){ state('', 'העמוד הזה זמין רק לבעל האתר.'); return; }
  box.innerHTML = '<div class="x-adm-tabs" role="tablist">' + TABS.map((t, i) => '<button type="button" role="tab" data-t="' + t[0] + '" aria-selected="' + (i === 0) + '">' + t[1] + '</button>').join('') + '</div>' +
    TABS.map((t, i) => '<section class="x-adm-pane" data-pane="' + t[0] + '"' + (i ? ' hidden' : '') + '></section>').join('');
  const done = {};
  function show(id){
    box.querySelectorAll('[data-t]').forEach(b => b.setAttribute('aria-selected', b.dataset.t === id));
    box.querySelectorAll('[data-pane]').forEach(p => { p.hidden = p.dataset.pane !== id; });
    if(!done[id]){ done[id] = 1; const el = box.querySelector('[data-pane="' + id + '"]'); el.innerHTML = '<p class="x-adm-state">טוען…</p>'; TABS.find(t => t[0] === id)[2](el, ctx); }
    history.replaceState(null, '', '#' + id);
  }
  box.querySelectorAll('[data-t]').forEach(b => b.addEventListener('click', () => show(b.dataset.t)));
  show(TABS.some(t => t[0] === location.hash.slice(1)) ? location.hash.slice(1) : 'usage');
})();

async function usage(el, {db, F}){
  let users;
  try{
    const us = await F.getDocs(F.collection(db, 'users'));
    users = await Promise.all(us.docs.map(async d => {
      const [pr, dy] = await Promise.all([F.getDocs(F.collection(db, 'users', d.id, 'progress')),
        F.getDocs(F.query(F.collection(db, 'users', d.id, 'days'), F.orderBy('d', 'desc'), F.limit(30)))]);
      return Object.assign({id: d.id, prog: pr.docs.map(x => x.data()), days: dy.docs.map(x => x.data())}, d.data());
    }));
  }catch(e){ el.innerHTML = '<p class="x-adm-state bad">טעינת הנתונים נכשלה. <button type="button" class="x-btn">לנסות שוב</button></p>'; el.querySelector('button').addEventListener('click', () => usage(el, {db, F})); return; }
  if(!users.length){ el.innerHTML = '<p class="x-adm-state">עוד אין נתונים. הם יופיעו אחרי הכניסה הראשונה של משתמש לאתר.</p>'; return; }

  const week = Date.now() - 7 * 864e5, wk = dayKey(new Date(week));
  users.forEach(u => {
    u.secs = u.prog.reduce((a, p) => a + (p.secs || 0), 0);
    u.read = u.prog.filter(p => p.opens).length;
    u.learned = u.prog.reduce((a, p) => a + (p.n || 0), 0);
    u.lastMs = u.last && u.last.toMillis ? u.last.toMillis() : 0;
  });
  users.sort((a, b) => b.lastMs - a.lastMs);
  const active = users.filter(u => u.lastMs > week).length;
  const wsecs = users.reduce((a, u) => a + u.days.filter(d => d.d >= wk).reduce((x, d) => x + (d.secs || 0), 0), 0);
  const wopens = users.reduce((a, u) => a + u.days.filter(d => d.d >= wk).reduce((x, d) => x + (d.opens || 0), 0), 0);

  const sums = {};
  users.forEach(u => u.prog.forEach(p => { if(!p.opens) return; const s = sums[p.p] || (sums[p.p] = {title: p.title || p.p, course: p.course || '', readers: 0, secs: 0, opens: 0});
    s.readers++; s.secs += p.secs || 0; s.opens += p.opens || 0; }));
  const top = Object.values(sums).sort((a, b) => b.readers - a.readers || b.secs - a.secs).slice(0, 15);

  const days = []; for(let i = 13; i >= 0; i--){ const d = new Date(Date.now() - i * 864e5), k = dayKey(d);
    const us = users.filter(u => u.days.some(x => x.d === k));
    days.push({label: d.getDate() + '.' + (d.getMonth() + 1), n: us.length, secs: us.reduce((a, u) => a + (u.days.find(x => x.d === k).secs || 0), 0)}); }
  const maxS = Math.max(1, ...days.map(d => d.secs));

  el.innerHTML =
    '<div class="x-adm-k"><div><b>' + users.length + '</b><span>משתמשים</span></div><div><b>' + active + '</b><span>פעילים ב-7 ימים</span></div>' +
    '<div><b>' + dur(wsecs) + '</b><span>זמן קריאה ב-7 ימים</span></div><div><b>' + wopens + '</b><span>פתיחות סיכום ב-7 ימים</span></div></div>' +
    '<h2>משתמשים</h2><div class="x-adm-tw"><table class="x-adm-t"><thead><tr><th>שם</th><th>כניסה אחרונה</th><th>ימי ביקור</th><th>סיכומים שנקראו</th><th>זמן קריאה</th><th>נושאים שנלמדו</th></tr></thead><tbody>' +
    users.map((u, i) => '<tr data-i="' + i + '" tabindex="0" title="לחיצה מציגה פירוט"><td><b>' + esc(u.name || 'ללא שם') + '</b><small>' + esc(u.email) + '</small></td><td>' + when(u.last) + (u.dev ? '<small>' + esc(u.dev) + '</small>' : '') + '</td><td>' + (u.visits || 0) +
      '</td><td>' + u.read + '</td><td>' + dur(u.secs) + '</td><td>' + u.learned + '</td></tr>').join('') + '</tbody></table></div>' +
    '<div class="x-adm-d" hidden></div>' +
    '<h2>פעילות ב-14 הימים האחרונים</h2><div class="x-adm-bars">' + days.map(d => '<div title="' + d.n + ' משתמשים, ' + dur(d.secs) + '"><i style="height:' + Math.round(100 * d.secs / maxS) + '%"></i><b>' + (d.n || '') + '</b><span>' + d.label + '</span></div>').join('') + '</div>' +
    '<p class="x-adm-note">גובה העמודה: זמן קריאה. המספר מעליה: כמה משתמשים קראו באותו יום.</p>' +
    '<h2>הסיכומים הנקראים ביותר</h2>' + (top.length ? '<div class="x-adm-tw"><table class="x-adm-t"><thead><tr><th>סיכום</th><th>קוראים</th><th>פתיחות</th><th>זמן קריאה</th></tr></thead><tbody>' +
      top.map(s => '<tr><td><b>' + esc(s.title) + '</b><small>' + esc(s.course) + '</small></td><td>' + s.readers + '</td><td>' + s.opens + '</td><td>' + dur(s.secs) + '</td></tr>').join('') + '</tbody></table></div>'
      : '<p class="x-adm-state">עוד לא נפתח אף סיכום.</p>');

  const det = el.querySelector('.x-adm-d');
  function detail(u){
    const list = u.prog.filter(p => p.opens).sort((a, b) => ((b.v && b.v.t) || 0) - ((a.v && a.v.t) || 0));
    det.hidden = false;
    det.innerHTML = '<h3>' + esc(u.name || u.email) + ' <button type="button" class="x-btn ghost">סגירה</button></h3>' +
      '<p class="x-adm-note">כניסה ראשונה: ' + (when(u.first) || 'לא ידוע') + '</p>' +
      (list.length ? '<div class="x-adm-tw"><table class="x-adm-t"><thead><tr><th>סיכום</th><th>נפתח לאחרונה</th><th>פתיחות</th><th>זמן קריאה</th><th>נושאים שנלמדו</th></tr></thead><tbody>' +
        list.map(p => '<tr><td><b>' + esc(p.title || p.p) + '</b><small>' + esc(p.course || '') + '</small></td><td>' + when(p.v && p.v.t) + '</td><td>' + (p.opens || 0) + '</td><td>' + dur(p.secs) + '</td><td>' + (p.n || 0) + '</td></tr>').join('') + '</tbody></table></div>'
        : '<p class="x-adm-state">המשתמש עוד לא פתח סיכום.</p>');
    det.querySelector('button').addEventListener('click', () => { det.hidden = true; });
    det.scrollIntoView({block: 'nearest', behavior: 'smooth'});
  }
  el.querySelectorAll('tr[data-i]').forEach(tr => { const go = () => detail(users[+tr.dataset.i]); tr.addEventListener('click', go); tr.addEventListener('keydown', e => { if(e.key === 'Enter') go(); }); });
}
