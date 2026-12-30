/* "יישור קו", רק לבעל האתר, בשלושה מקומות: עמוד board/ (כרטיס לכל קורס, לוח סמסטר, הפקת PDF),
   התקציר בדף הבית, והכרטיס של הקורס בראש העץ שלו.
   הנתונים נמצאים ב-Firestore (admin/agent/state/align), והכללים שם מתירים קריאה רק לו.
   בקוד האתר (שהוא ציבורי) אין מועדים, שעות או חלופות. מי שלא מורשה רואה את האתר הרגיל. */
(async function () {
  const me = document.querySelector('script[data-align]'), box = document.getElementById('x-align');
  const home = !box && document.querySelector('.x-homepage .x-me-c.x-list');
  const COURSE = me ? me.dataset.course : '';
  if (!me || (!box && !home && !COURSE)) return;
  const say = t => { if (box) box.innerHTML = '<p class="al-msg">' + t + '</p>'; };
  for (let i = 0; i < 100 && !window.xAuth; i++) await new Promise(r => setTimeout(r, 100));   // auth.js הוא module ונטען אחרינו
  const ctx = window.xAuth && await window.xAuth.ready;
  if (!ctx || !ctx.isAdmin) return say('העמוד הזה אישי.');
  let D, said = {};
  try {
    const s = await ctx.F.getDoc(ctx.F.doc(ctx.db, 'admin', 'agent', 'state', 'align'));
    if (!s.exists()) return say('עדיין אין נתונים.');
    D = JSON.parse(s.data().json);
  } catch (e) { return say('הנתונים לא נטענו. כדאי לרענן את הדף.'); }

  const ROOT = me.dataset.root || '', URLS = JSON.parse(me.dataset.urls || '{}');
  const esc = s => String(s == null ? '' : s).replace(/[&<>"]/g, c => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;'}[c]));
  const path = p => ROOT + p.split('/').map(encodeURIComponent).join('/');
  const day = iso => { const p = iso.split('-'); return Date.UTC(+p[0], p[1] - 1, +p[2]); };   // UTC: שעון קיץ לא מזיז ימים
  const iso = t => new Date(t).toISOString().slice(0, 10), DAY = 864e5;
  const n = new Date(), NOW = Date.UTC(n.getFullYear(), n.getMonth(), n.getDate());
  const dm = s => { const p = s.split('-'); return +p[2] + '.' + +p[1]; }, dmy = s => dm(s) + '.' + s.slice(0, 4);
  /* סימונים שהסוכן משאיר בשורה: new = מתי נכנס או זז, o = המועד הקודם, done = הוגש, gone = נעלם מהמודל, hh = שעה */
  const age = r => r.new ? (NOW - day(r.new)) / DAY : 99;
  const mark = r => r.done ? '<mark class="al-ok">✓ הוגש</mark>' : r.gone ? '<mark class="al-gone">לא מופיע יותר במודל</mark>' :
    r.o && age(r) < 14 ? '<mark>' + (r.o < r.d ? 'נדחה' : 'הוקדם') + ' מ־' + dm(r.o) + '</mark>' : !r.o && age(r) < 7 ? '<mark>חדש</mark>' : '';
  const KIND = {s: 'שוטף', a: 'אמצע', m: 'מסכם'};
  const when = r => r.alt && day(r.d) < NOW ? r.alt : r.d;   // alt: מועד אפשרי שני, כשעוד לא ידוע איזה מהשניים
  const maybe = r => r.alt && when(r) === r.d ? 'או ' + dm(r.alt) : '';
  const open = r => r.d ? day(when(r)) >= NOW : !r.done;          // מטלה שהוגשה נשארת בכרטיס עם ✓ עד שהמועד עובר
  const todo = r => open(r) && !r.done;                          // ולא נספרת במועדים הקרובים
  const next = c => Math.min(...c.rows.filter(r => r.d && todo(r)).map(r => day(when(r))), Infinity);
  const courses = D.courses.slice().sort((a, b) => { const x = next(a), y = next(b); return x === y ? 0 : x - y; });

  /* ---- כרטיס קורס. אותו מבנה במסך וב-PDF */
  const row = (r, k, links, slim) => {
    // slim: הכרטיס שבעמוד. בלי מה שכבר כתוב בו: המשקל מופיע בהרכב הציון, וקו במקום תאריך אומר שאין מועד
    const t = r && (slim && r.b || r.t), w = r && !slim && r.w, f = r && (slim && !r.d && /^מועד/.test(r.f || '') ? '' : r.f || maybe(r));
    return '<div class="al-r' + (k ? ' al-f' : '') + (r ? (r.d ? '' : ' no') + (r.done ? ' al-done' : '') : ' al-nil') + '"><b class="al-k">' + (k || '') + '</b><b class="al-dt">' + (r && r.d ? dm(when(r)) : '—') + '</b><span>' +
    (r ? (links && r.u ? '<a href="' + path(r.u) + '">' + esc(t) + '</a>' : esc(t)) + (r.hh ? ' <small class="al-hh">' + esc(r.hh) + '</small>' : '') + (w ? ' <small>' + esc(w) + '</small>' : '') + (f ? ' <em>' + esc(f) + '</em>' : '') + (links && mark(r) ? ' ' + mark(r) : '') : '<i>אין פתוח</i>') + '</span></div>';
  };
  const card = (c, links, slim) => '<section class="al-c" style="--h:' + c.h + '" data-i="' + D.courses.indexOf(c) + '"><div class="al-b"><h3>' + (links && URLS[c.dir] ? '<a href="' + ROOT + URLS[c.dir] + '">' + esc(c.name) + '</a>' : esc(c.name)) + '</h3><p class="al-g">' + esc(c.grade) + '</p>' +
    Object.keys(KIND).map(k => { const rs = c.rows.filter(r => r.k === k && open(r)); return rs.length ? rs.map((r, i) => row(r, i ? '' : KIND[k], links, slim)).join('') : slim ? '' : row(null, KIND[k]); }).join('') +
    '</div><p class="al-m"><b>מילואים:</b> ' + esc(c.mil) + '</p></section>';

  if (COURSE) {
    const c = D.courses.find(x => x.dir === COURSE);
    if (!c) return;
    const css = document.createElement('link');
    css.rel = 'stylesheet'; css.href = ROOT + 'align.css';
    document.head.appendChild(css);
    const e = c.rows.filter(r => r.d && todo(r)).sort((a, b) => when(a) < when(b) ? -1 : 1)[0];
    const el = document.createElement('details');
    el.className = 'al al-tree';
    el.style.setProperty('--h', c.h);
    el.open = !!document.querySelector('script[data-page="course"]');   // בדף הקורס פתוח. בתוך שיעור שורה אחת, כדי לא לדחוק את העץ
    el.innerHTML = '<summary><b>יישור קו</b><span>' + (e ? 'הבא: ' + dm(when(e)) + ' · ' + esc(e.c || e.t) : 'אין מועד קרוב') + '</span></summary>' + card(c, true);
    const put = () => { const t = document.querySelector('.x2-tree'); if (t) { const h = t.querySelector('.x2-chead'); h ? h.after(el) : t.prepend(el); } };
    document.addEventListener('x2-tree', put);
    put();
    return;
  }

  /* כל המועדים ברשימה אחת: ממנה נבנים גם לוח הסמסטר וגם התקציר בדף הבית */
  const all = [];
  courses.forEach(c => {
    c.rows.forEach(r => [r.d, r.alt].forEach(d => { if (d) all.push({d, c, r, t: r.c || r.t, k: r.x ? 'exam' : 'task', q: r.f || r.alt}); }));
    (c.reg || []).forEach(r => all.push({d: r.d, c, r, t: r.t, k: 'reg'}));
  });
  all.sort((a, b) => a.d < b.d ? -1 : a.d > b.d ? 1 : 0);

  if (home) {
    const list = all.filter(e => day(e.d) >= NOW && e.k !== 'reg' && !e.r.done && (!e.r.alt || e.d === when(e.r))).slice(0, 6);
    const q = (D.ask || []).length;
    home.innerHTML = '<span class="x-kick"><span>מטלות ומבחנים</span><a href="board/index.html">' + (q ? q === 1 ? 'שאלה אחת מחכה לך · ' : q + ' שאלות מחכות לך · ' : '') + 'ליישור קו המלא ←</a></span><div class="x-rows x-dl">' +
      list.map(e => { const g = Math.round((day(e.d) - NOW) / DAY);
        return '<div class="x-row"><span class="x-days' + (g <= 7 ? ' soon' : '') + '"><b>' + (g || 'היום') + '</b><small>' + (!g ? '' : g === 1 ? 'יום' : 'ימים') + '</small></span>' +
          '<span class="x-head"><b>' + esc(e.r.t) + (e.r.hh ? ', ' + esc(e.r.hh) : '') + (e.r.f ? ' (לאימות)' : maybe(e.r) ? ' (' + maybe(e.r) + ')' : '') + '</b><small>' + dmy(e.d) + ' · ' + esc(e.c.name) + '</small></span></div>'; }).join('') + '</div>';
    return;
  }

  const cards = () => '<div class="al-cards">' + courses.map(c => card(c, false)).join('') + '</div>';
  const mil = '<section class="al-mil"><h2>' + esc(D.mil.title) + '</h2><ul>' + D.mil.points.map(p => '<li>' + esc(p) + '</li>').join('') + '</ul><p>' +
    D.mil.rules.map(r => '<b>' + esc(r[0]) + ':</b> ' + esc(r[1])).join(' ') + '</p></section><p class="al-foot">' + esc(D.foot) + '</p>';

  /* ---- לוח שנה: שבוע בשורה, יום הוא אריח בצבע הקורס. כמה אירועים ביום מתחלקים באריח.
     3 ימים פנויים ומעלה ברצף מתמזגים לאריח אחד, ושבוע פנוי שלם הופך לפס דק */
  const DAYS = ['א׳', 'ב׳', 'ג׳', 'ד׳', 'ה׳', 'ו׳', 'ש׳'];
  const MONTHS = ['ינואר', 'פברואר', 'מרץ', 'אפריל', 'מאי', 'יוני', 'יולי', 'אוגוסט', 'ספטמבר', 'אוקטובר', 'נובמבר', 'דצמבר'];
  const on = {}, dayNo = t => new Date(t).getUTCDate(), wd = t => new Date(t).getUTCDay();
  D.cal.events.forEach(e => { (on[e.d] = on[e.d] || []).push(e); });
  all.forEach(e => {
    const list = on[e.d] = on[e.d] || [], same = list.find(x => x.c === e.c && x.k === e.k);
    if (same) same.more.push(e); else list.push({...e, more: [e]});      // שתי הגשות באותו קורס באותו יום: תא אחד
  });
  const tip = e => e.c.name + ': ' + (e.k === 'reg' ? 'הרשמה לחלופת המילואים' : e.r.t + (e.r.hh ? ', ' + e.r.hh : '') + (e.r.done ? ' (הוגש)' : '')) + (e.r.f || e.r.alt ? ' (' + (e.r.f || dm(e.r.d) + ' או ' + dm(e.r.alt)) + ')' : '');
  const part = (e, num) => e.c
    ? '<button type="button" class="al-e al-' + e.k + '" style="--h:' + e.c.h + '" data-c="' + D.courses.indexOf(e.c) + '" title="' + esc(e.more.map(tip).join('\n')) + '"><span>' + num + '<b>' + esc(e.c.short) + '</b><i>' + e.more.map(x => esc(x.t) + (x.q ? '<sup>?</sup>' : '') + (x.r.done ? ' ✓' : '')).join(' + ') + '</i></span></button>'
    : '<span class="al-ac"><span>' + num + esc(e.t) + '</span></span>';
  function week(sun, m) {
    let out = '', busy = false;
    const lab = t => new Date(t).getUTCMonth() === m ? dayNo(t) : dm(iso(t));   // יום מחודש אחר בשורה: עם החודש, למשל 1.1
    for (let i = 0; i < 7;) {
      const t = sun + i * DAY, ev = on[iso(t)], past = t < NOW ? ' past' : '';
      if (!ev && t !== NOW) {
        let n = 1;
        while (i + n < 7 && !on[iso(t + n * DAY)] && t + n * DAY !== NOW && (t + n * DAY < NOW) === !!past) n++;
        const one = n < 3, end = t + (n - 1) * DAY;
        for (let k = 0; k < (one ? n : 1); k++) {
          const x = t + k * DAY;
          out += '<div class="al-d free' + past + '" style="grid-column:' + (i + k + 1) + '/span ' + (one ? 1 : n) + '"><time>' + (one ? lab(x) : (dayNo(end) < dayNo(t) ? lab(t) : dayNo(t)) + '–' + lab(end)) + '</time></div>';
        }
        i += n; continue;
      }
      busy = true;
      const num = '<time datetime="' + iso(t) + '">' + lab(t) + '</time>';
      out += '<div class="al-d' + (t === NOW ? ' today' : '') + past + '" style="grid-column:' + (i + 1) + '">' + (ev ? ev.map((e, k) => part(e, k ? '' : num)).join('') : num) + '</div>';
      i++;
    }
    return '<div class="al-w' + (busy ? '' : ' slim') + '">' + out + '</div>';
  }
  function months(from, to, cls) {
    let out = '', cur = -1;
    for (let t = from; t <= to; t += 7 * DAY) {
      const m = new Date(t).getUTCMonth();
      if (m !== cur) { out += (cur < 0 ? '' : '</div></section>') + '<section class="al-mo"><h3>' + MONTHS[m] + '</h3><div>'; cur = m; }
      out += week(t, m);
    }
    return out && '<div class="al-days ' + (cls || '') + '">' + out + '</div></section></div>';
  }
  const sunday = t => t - wd(t) * DAY, last = Object.keys(on).sort().pop();
  const was = months(sunday(day(D.cal.from)), sunday(NOW) - DAY, 'al-was'), axis = months(sunday(NOW), Math.max(day(last), NOW));
  const cal = '<section class="al-cal"><header><h2>לוח הסמסטר</h2><p class="al-key"><span class="al-e al-exam">מבחן</span><span class="al-e al-task">מטלה</span><span class="al-e al-reg">הרשמה</span><span class="al-uni">לוח אקדמי</span>' +
    '<span><sup>?</sup> לאימות</span></p>' + (was ? '<button type="button" class="al-btn" data-was>מה שהיה</button>' : '') + '</header><div class="al-wd">' + DAYS.map(d => '<span>' + d + '</span>').join('') + '</div><div class="al-ax">' + was + axis + '</div></section>';

  /* ---- שאלות: מקור שסותר מועד שיועד קבע, או מטלה שאולי כבר בעמוד. התשובה נכתבת למסמך של יועד עצמו
     (users/<uid>/board/answers), והסוכן מבצע אותה בריצה הבאה. עד אז אפשר ללחוץ על הכפתור השני */
  const ansRef = ctx.user && ctx.F.setDoc && ctx.F.doc(ctx.db, 'users', ctx.user.uid, 'board', 'answers');
  if (D.ask && D.ask.length && ansRef) try { const s = await ctx.F.getDoc(ansRef); if (s.exists()) said = s.data().a || {}; } catch (e) {}
  const BTN = {date: {yes: 'לעדכן', no: 'להשאיר'}, same: {yes: 'זו אותה מטלה', no: 'להוסיף בנפרד'}};
  const askEl = a => {
    const c = D.courses.find(x => x.short === a.course) || {h: 0}, v = said[a.id], b = BTN[a.kind];
    const have = a.have ? dm(a.have) + (a.alt ? ' או ' + dm(a.alt) : '') : 'בלי מועד';
    return '<li class="al-q" style="--h:' + c.h + '" data-q="' + esc(a.id) + '"><div><p><b>' + esc(a.course) + '</b> ' + esc(a.t) + '</p><p class="al-qd">' +
      (a.kind === 'date' ? 'אצלך: <b>' + have + '</b> · ' + esc(a.src) + ': <b>' + dm(a.want) + '</b>' : 'אצלך: ' + have + ' · ' + esc(a.src) + ': "' + esc(a.title) + '"' + (a.want ? ', <b>' + dm(a.want) + '</b>' : '')) + '</p>' +
      (a.quote ? '<details><summary>מה כתוב שם</summary><p>' + esc(a.quote) + '</p></details>' : '') + '</div><span class="al-qb">' +
      ['yes', 'no'].map(k => '<button type="button" class="al-btn" data-ans="' + k + '" aria-pressed="' + (v === k) + '">' + b[k] + '</button>').join('') +
      '<small role="status">' + (v ? 'נשמר. הסוכן יעדכן בריצה הבאה.' : '') + '</small></span></li>';
  };
  const asks = (D.ask || []).length && ansRef ? '<section class="al-ask"><h2>' + (D.ask.length === 1 ? 'שאלה אחת מחכה לך' : D.ask.length + ' שאלות מחכות לך') + '</h2><ul>' + D.ask.map(askEl).join('') + '</ul></section>' : '';
  const sub = D.sub + ' · נכון ל־' + dmy(D.updated);
  box.innerHTML = '<div class="al-top"><div><h1>' + esc(D.title) + '</h1><p>' + esc(sub) + '</p></div><span class="al-act"><button type="button" class="al-btn" data-mil>כללי מילואים</button><button type="button" class="al-btn al-pdf">הפקת PDF</button></span></div>' + asks +
    '<div class="al-tabs" role="group" aria-label="תצוגה"><button type="button" class="al-btn" data-v="cards" aria-pressed="true">לפי קורס</button><button type="button" class="al-btn" data-v="cal" aria-pressed="false">לוח הסמסטר</button></div>' +
    '<div class="al-main" data-v="cards"><div class="al-fit">' + '<div class="al-cards">' + courses.map(c => card(c, true, true)).join('') + '</div></div>' + cal + '</div>' +
    '<dialog class="al al-dlg"><button type="button" class="al-btn" data-x aria-label="סגירה">✕</button><div></div></dialog>';

  const main = box.querySelector('.al-main'), $$ = (s, r) => [...(r || box).querySelectorAll(s)];
  const show = v => { main.dataset.v = v; $$('.al-tabs [data-v]').forEach(b => b.setAttribute('aria-pressed', b.dataset.v === v)); };
  const dlg = box.querySelector('dialog');
  const pop = html => { dlg.lastChild.innerHTML = html; dlg.showModal(); };
  /* מסך רחב: כרטיסים מימין, לוח משמאל, בגובה החלון. מחפשים את הגופן הגדול ביותר ואת מספר הטורים שמתאים לו;
     כל כרטיס הולך לטור הנמוך ביותר, לפי סדר המועדים. אם גם בגופן קריא הכרטיסים לא נכנסים, הם נגללים והלוח נשאר במקומו */
  const WIDE = matchMedia('(min-width:860px)'), GAP = 12;
  const calBox = main.querySelector('.al-cal'), ax = main.querySelector('.al-ax');
  const list = main.querySelector('.al-cards'), items = $$('.al-c', list);
  function columns(n, font) {
    const cols = Array.from({length: n}, () => { const d = document.createElement('div'); d.className = 'al-col'; return d; }), h = cols.map(() => 0);
    list.replaceChildren(...cols);
    list.style.fontSize = font + 'px';
    cols[0].append(...items);
    const plan = items.map(c => { const i = h.indexOf(Math.min(...h)); h[i] += c.offsetHeight + GAP; return i; });
    return {max: Math.max(...h) - GAP, place: () => items.forEach((c, i) => cols[plan[i]].append(c))};
  }
  function fit() {
    list.style.fontSize = ax.style.fontSize = calBox.style.height = '';
    if (!WIDE.matches) { list.replaceChildren(...items); return; }
    const top = document.querySelector('.x2-mtop');                       // סרגל עליון, רק בחלון צר
    const bar = top && getComputedStyle(top).position !== 'static' && top.offsetWidth > innerWidth / 2 ? top.offsetHeight : 0;
    const room = innerHeight - list.getBoundingClientRect().top - scrollY - 14;
    // הלוח: בגובה החלון. בחלון נמוך הגובה 890, כדי שלא יהיה צפוף, והוא נגלל עם העמוד ונעצר כשתחתיתו נראית.
    // הגופן נקבע לפי רוחב האריח, ומה שנשאר בגובה הופך לרווח
    const tall = room >= 840 ? room : 890, full = main.classList.contains('al-full');
    calBox.style.height = tall + 'px';
    calBox.style.top = Math.min(bar + 12, innerHeight - tall - 12) + 'px';
    for (let f = Math.min(13.5, Math.max(11.75, ax.clientWidth / 7 / 6.3)); f >= 11; f -= .25) { ax.style.fontSize = f + 'px'; if (full || ax.scrollHeight <= ax.clientHeight) break; }
    const most = Math.max(1, Math.min(5, Math.floor((list.clientWidth + GAP) / 232)));
    for (let f = 16; f >= 13; f -= .25) for (let n = most; n && n >= most - 1; n--) { const p = columns(n, f); if (p.max <= room) return p.place(); }
    const n = Math.max(1, Math.floor((list.clientWidth + GAP) / 245));   // נגלל ממילא: טורים רחבים, כדי ששורה לא תישבר
    columns(n, list.clientWidth / n < 262 ? 13 : 13.5).place();
  }
  addEventListener('resize', fit);
  document.fonts.ready.then(fit);
  fit();
  async function answer(btn) {
    const li = btn.closest('[data-q]'), id = li.dataset.q, k = btn.dataset.ans, st = li.querySelector('small'), bs = $$('[data-ans]', li);
    bs.forEach(b => { b.disabled = true; });
    st.textContent = 'שומר…';
    try {
      await ctx.F.setDoc(ansRef, {a: {[id]: k}, at: new Date().toISOString()}, {merge: true});
      said[id] = k;
      bs.forEach(b => b.setAttribute('aria-pressed', b === btn));
      st.textContent = 'נשמר. הסוכן יעדכן בריצה הבאה.';
    } catch (e) { st.textContent = 'לא נשמר. כדאי לנסות שוב.'; }
    bs.forEach(b => { b.disabled = false; });
    fit();
  }
  box.addEventListener('toggle', e => { if (e.target.closest('.al-ask')) fit(); }, true);
  box.addEventListener('click', e => {
    if (e.target.closest('[data-ans]')) return answer(e.target.closest('[data-ans]'));
    const v = e.target.closest('.al-tabs [data-v]'), was = e.target.closest('[data-was]'), c = e.target.closest('[data-c]');
    if (e.target === dlg || e.target.closest('[data-x]')) dlg.close();
    else if (e.target.closest('[data-mil]')) pop(mil);
    else if (v) show(v.dataset.v);
    else if (was) { const f = main.classList.toggle('al-full'); was.textContent = f ? 'להסתיר את מה שהיה' : 'מה שהיה'; fit(); }
    else if (e.target.closest('.al-pdf')) print();
    else if (c) {
      show('cards');
      const k = $$('.al-c').find(x => x.dataset.i === c.dataset.c);
      k.scrollIntoView({block: 'nearest', behavior: matchMedia('(prefers-reduced-motion: reduce)').matches ? 'auto' : 'smooth'});
      k.classList.add('hit'); setTimeout(() => k.classList.remove('hit'), 2200);
    }
  });

  /* ---- PDF: עמוד A4 אחד בפורמט של מסמך היישור קו, דרך חלון ההדפסה ("שמירה כ-PDF") */
  async function print() {
    let p = document.getElementById('al-print');
    if (!p) { p = document.createElement('div'); p.id = 'al-print'; p.dir = 'rtl'; document.body.appendChild(p); }
    p.innerHTML = '<div class="al-page"><header><h1>' + esc(D.title) + '</h1><p>' + esc(sub) + '</p></header><p class="al-line"><b>לוח השנה:</b> ' + esc(D.line) + '</p>' + cards() + mil + '</div>';
    const page = p.firstChild;
    await Promise.all(['17pt "Al Suez"', '7pt "Al Rubik"', '700 7pt "Al Rubik"'].map(f => document.fonts.load(f, 'אa1'))).catch(() => {});
    page.style.zoom = Math.min(1, 1050 / page.offsetHeight);   // 1050px: גובה העמוד בלי השוליים. אם הטקסט ארוך, הוא מוקטן ולא גולש
    const old = document.title;
    document.title = D.file;                                    // שם הקובץ שהדפדפן מציע
    addEventListener('afterprint', () => { document.title = old; }, {once: true});
    window.print();
  }
})();
