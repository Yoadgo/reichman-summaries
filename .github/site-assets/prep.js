/* "השיעורים הקרובים": ההכנה לשיעורים, רק לבעל האתר.
   הסוכן במק כותב את הנתונים ל-Firestore (admin/agent/state/prep), והכללים שם מתירים קריאה רק לו.
   בקוד האתר (שהוא ציבורי) אין שעות, נושאים או תוכן הכנה. מי שלא מורשה לא רואה כלום. */
(async function () {
  const me = document.querySelector('script[data-prep]'), box = document.getElementById('x-prep');
  if (!me || !box) return;
  for (let i = 0; i < 100 && !window.xAuth; i++) await new Promise(r => setTimeout(r, 100));   // auth.js הוא module ונטען אחרינו
  const ctx = window.xAuth && await window.xAuth.ready;
  if (!ctx || !ctx.isAdmin) return;
  let rows = [], week = null, chk = null;
  try {
    const s = await ctx.F.getDoc(ctx.F.doc(ctx.db, 'admin', 'agent', 'state', 'prep'));
    if (!s.exists()) return;
    rows = JSON.parse(s.data().json || '[]');
  } catch (e) { return; }
  if (!me.dataset.course) try {   // סקירת השבוע, רק בדף הבית. אם היא חסרה, שאר התיבה מוצגת כרגיל
    const w = await ctx.F.getDoc(ctx.F.doc(ctx.db, 'admin', 'agent', 'state', 'week'));
    if (w.exists()) week = JSON.parse(w.data().json || 'null');
  } catch (e) { week = null; }
  if (!me.dataset.course) try {   // בדיקת התוצאה: מה חסר, למה, ומה צריך לעשות
    const c = await ctx.F.getDoc(ctx.F.doc(ctx.db, 'admin', 'agent', 'state', 'check'));
    if (c.exists()) chk = JSON.parse(c.data().json || 'null');
  } catch (e) { chk = null; }
  const ROOT = me.dataset.root || '', COURSE = me.dataset.course || '', HUES = JSON.parse(me.dataset.hues || '{}');
  const esc = s => String(s == null ? '' : s).replace(/[&<>"]/g, c => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;'}[c]));
  const path = p => ROOT + p.split('/').map(encodeURIComponent).join('/');
  const now = new Date(), day = d => new Date(d.getFullYear(), d.getMonth(), d.getDate());
  const gap = d => Math.round((day(d) - day(now)) / 864e5);
  const DAYS = ['ראשון', 'שני', 'שלישי', 'רביעי', 'חמישי', 'שישי', 'שבת'];
  const name = d => (gap(d) === 0 ? 'היום' : gap(d) === 1 ? 'מחר' : 'יום ' + DAYS[d.getDay()]) + ', ' + d.getDate() + '.' + (d.getMonth() + 1);
  rows = rows.filter(r => new Date(r.end) > now).sort((a, b) => a.start < b.start ? -1 : 1);
  const ul = (h, xs) => xs && xs.length ? '<h4>' + h + '</h4><ul>' + xs.map(x => '<li>' + esc(x) + '</li>').join('') + '</ul>' : '';
  const ST = {have: 'בתיקייה', downloaded: 'ירדה לתיקייה', link: 'קישור', missing: 'לא נמצאה', listed: 'בסילבוס'};
  const hue = r => ' x-hue" style="--h:' + (HUES[r.course] || 235) + '"';
  const topic = r => r.extra ? 'מפגש נוסף באותו יום' : r.topic ? esc(r.topic) : r.ai && r.ai.topic ? (r.ai.sure ? '' : 'כנראה: ') + esc(r.ai.topic) : 'הנושא עוד לא ידוע';
  function content(r) {
    const a = r.ai;
    const links = (r.own ? '<a class="x-btn" href="' + path(r.own) + '">הסיכום של השיעור כבר מוכן ←</a>' : '') +
      (r.prev ? '<a class="x-btn" href="' + path(r.prev.u) + '">לחזור על סיכום שיעור ' + esc(r.prev.n) + ' ←</a>' : '');
    /* קריאה עם סיכום: הבריף שלו מוצג, "להרחיב" פותח את ההסברים, ומשם לסיכום המלא (אם הוא כבר באתר) */
    const cite = x => (/^https:\/\//.test(x.url || '') ? '<a href="' + esc(x.url) + '" target="_blank" rel="noopener">' + esc(x.cite) + '</a>' : '<bdi>' + esc(x.cite) + '</bdi>') +
      (x.pages ? ' (עמ\' <bdi>' + esc(x.pages) + '</bdi>)' : '') + ' <small>' + (x.brief ? '' : ST[x.state] || '') + '</small>';
    const read = x => {
      const b = x.brief;
      if (!b) return '<div class="x-rd"><b>' + cite(x) + '</b></div>';
      return '<div class="x-rd"><b>' + cite(x) + '</b><p dir="auto">' + esc(b.gist) + '</p>' +
        '<ul>' + b.ideas.filter(i => i[0]).map(i => '<li>' + esc(i[0]) + '</li>').join('') + '</ul>' +
        '<details><summary>להרחיב</summary>' + (b.claim ? '<p><b>הטענה המרכזית:</b> ' + esc(b.claim) + '</p>' : '') +
        '<ol>' + b.ideas.map(i => '<li>' + (i[0] ? '<b>' + esc(i[0]) + '</b> ' : '') + esc(i[1]) + '</li>').join('') + '</ol></details>' +
        (x.full ? '<a class="x-btn" href="' + path(x.full) + '">הסיכום המלא ←</a>' : '<small>הסיכום המלא עוד לא באתר</small>') + '</div>';
    };
    const all = r.readings || [], must = all.filter(x => !x.unmarked), other = all.filter(x => x.unmarked);
    const reads = (must.length ? '<h4>קריאות חובה</h4>' + must.map(read).join('') : '') +
      (other.length ? '<h4>קריאות מהסילבוס (לא מסומן אם חובה)</h4>' + other.map(read).join('') : '');
    return (a ? ul('מה לזכור מהשיעור הקודם', a.recap) + '<h4>מה צפוי</h4><p>' + esc(a.expect) + '</p>' + ul('שאלות להקשיב להן', a.questions)
      : '<p>ההכנה נכתבת יום לפני השיעור, אחרי 15:00.</p>') +
      reads + (links ? '<p class="x-lp-l">' + links + '</p>' : '');
  }
  /* דף הקורס: ההכנה לשיעור הבא, פתוחה */
  if (COURSE) {
    const r = rows.find(x => x.course === COURSE && !x.extra);
    if (!r || (!r.ai && !(r.readings || []).length)) return;
    box.innerHTML = '<div class="x-lp' + hue(r) + '><h2>הכנה לשיעור הבא · ' + name(new Date(r.start)) + ', <bdi>' + r.start.slice(11, 16) + '</bdi><small>רק אתה רואה</small></h2>' +
      '<p class="x-lp-t">' + topic(r) + '</p><div class="x-lp-b">' + content(r) + '</div></div>';
    box.hidden = false;
    return;
  }
  /* דף הבית: היום ומחר זה ליד זה. לחיצה על שיעור פותחת את ההכנה בחלון, כדי שהדף לא יתארך */
  const later = rows.find(r => gap(new Date(r.start)) > 1);
  const col = g => {
    const d = new Date(now.getFullYear(), now.getMonth(), now.getDate() + g), list = rows.filter(r => gap(new Date(r.start)) === g);
    return '<section class="x-day"><h2>' + name(d) + '</h2>' + (list.map(r => '<button type="button" class="x-ls' + hue(r) + ' data-i="' + rows.indexOf(r) + '"' + (r.extra ? ' disabled' : '') + '>' +
      '<time>' + esc(r.start.slice(11, 16)) + '</time><span><b>' + esc(r.course) + (r.num ? ' · <span class="x-ls-n">שיעור ' + esc(r.num) + '</span>' : '') + '</b><small dir="auto">' + topic(r) + '</small></span>' +
      (r.ai ? '<i title="ההכנה מוכנה">הכנה</i>' : '') + '</button>').join('') ||
      '<p class="x-day-0">' + (g ? 'אין שיעורים מחר.' : 'אין עוד שיעורים היום.') + (g && later ? ' הבא: ' + name(new Date(later.start)) + ', ' + esc(later.course) + '.' : '') + '</p>') + '</section>';
  };
  /* סקירת השבוע: שורה אחת מתחת להיום ומחר, ולחיצה פותחת את כל השיעורים והקריאות */
  const dm = d => d.getDate() + '.' + (d.getMonth() + 1), cnt = (n, one, many) => n === 1 ? one : n + ' ' + many;
  const wls = ((week && week.lessons) || []).filter(l => new Date(l.end) > now);
  const wrd = wls.flatMap(l => l.readings || []).filter(x => !x.unmarked), wno = wrd.filter(x => !x.ready).length;
  const w0 = week && new Date(week.from + 'T00:00'), w1 = w0 && new Date(w0.getFullYear(), w0.getMonth(), w0.getDate() + 6);
  const wname = w0 && (w0 > now ? 'השבוע הבא' : 'המשך השבוע') + ' · <bdi>' + dm(w0) + '–' + dm(w1) + '</bdi>';
  const wbtn = wls.length ? '<button type="button" class="x-wk"><b>' + wname + '</b><span>' + cnt(wls.length, 'שיעור אחד', 'שיעורים') + ' · ' +
    (wrd.length ? cnt(wrd.length, 'קריאת חובה אחת', 'קריאות חובה') + (wno ? ', <em>' + wno + ' בלי סיכום</em>' : ', הכול מסוכם') : 'אין קריאות חובה רשומות') + '</span><i>לסקירה</i></button>' : '';
  const wread = x => '<li>' + (x.full ? '<a href="' + path(x.full) + '">' + esc(x.cite) + '</a>' : /^https:\/\//.test(x.url || '') ? '<a href="' + esc(x.url) + '" target="_blank" rel="noopener">' + esc(x.cite) + '</a>' : '<bdi>' + esc(x.cite) + '</bdi>') +
    (x.pages ? ' (עמ\' <bdi>' + esc(x.pages) + '</bdi>)' : '') + ' <small>' + (x.unmarked ? 'לא מסומן אם חובה' : x.ready ? 'יש סיכום' : 'אין סיכום · ' + (ST[x.state] || '')) + '</small></li>';
  const whtml = () => {
    let last = '', h = '';
    wls.forEach(l => {
      const d = new Date(l.start), k = 'יום ' + DAYS[d.getDay()] + ', ' + dm(d);
      if (k !== last) { h += '<h4>' + k + '</h4>'; last = k; }
      h += '<div class="x-rd"><b><bdi>' + esc(l.start.slice(11, 16)) + '</bdi> · ' + esc(l.course) + (l.num ? ' · שיעור ' + esc(l.num) : '') + '</b>' +
        (l.topic ? '<p dir="auto">' + esc(l.topic) + '</p>' : '') + ((l.readings || []).length ? '<ul>' + l.readings.map(wread).join('') + '</ul>' : '') + '</div>';
    });
    return h;
  };
  /* בדיקת התוצאה. הסוכן רץ ב-09, 15, 18, 21: אם עברו 16 שעות, המק כנראה היה סגור, וזה עצמו דבר שצריך לדעת */
  if (chk && now - new Date(chk.at) > 16 * 36e5) chk.need.unshift({t: 'הסוכן לא רץ מאז ' + dm(new Date(chk.at)) + ' ' + chk.at.slice(11, 16), why: 'המק כנראה היה סגור', do: 'לפתוח את המק ולחבר אותו לחשמל. הסוכן ישלים לבד'});
  const cn = chk ? chk.need.length : 0, cq = chk ? [chk.miss.length && chk.miss.length + ' בלי חומר', chk.wait.length && chk.wait.length + ' בטיפול הסוכן'].filter(Boolean).join(' · ') : '';
  const cbtn = chk ? '<button type="button" class="x-wk x-ck"><b' + (cn ? ' class="x-need"' : '') + '>' + (cn ? 'צריך אותך · ' + cnt(cn, 'דבר אחד', 'דברים') : 'אין מה לעשות עכשיו') + '</b><span>' + (cq || 'כל הסיכומים והקריאות מוכנים') + '</span><i>לפירוט</i></button>' : '';
  const citem = x => '<div class="x-rd"><b>' + x.t.split(' · ').map(s => '<bdi>' + esc(s) + '</bdi>').join(' · ') + '</b><p>' + esc(x.why) + '</p>' + (x.do ? '<p><b>מה לעשות:</b> ' + esc(x.do) + '</p>' : '') +
    (/^https:\/\//.test(x.url || '') ? '<a class="x-btn" href="' + esc(x.url) + '" target="_blank" rel="noopener">לקריאה ←</a>' : '') + '</div>';
  const chtml = () => [['צריך אותך', chk.need], ['אין חומר לסכם ממנו', chk.miss], ['בטיפול הסוכן', chk.wait]].filter(g => g[1].length).map(g => '<h4>' + g[0] + '</h4>' + g[1].map(citem).join('')).join('') +
    '<p><small>נבדק ' + dm(new Date(chk.at)) + ' ' + esc(chk.at.slice(11, 16)) + '</small></p>';
  box.innerHTML = col(0) + col(1) + cbtn + wbtn;
  box.hidden = false;
  const dlg = document.createElement('dialog');
  dlg.className = 'x-lpd';
  document.body.appendChild(dlg);
  dlg.addEventListener('click', e => { if (e.target === dlg || e.target.closest('[data-x]')) dlg.close(); });
  box.addEventListener('click', e => {
    const wk = e.target.closest('.x-wk');
    if (wk) {
      const ck = wk.classList.contains('x-ck');
      dlg.innerHTML = '<div class="x-lp"><button type="button" class="x-lp-x" data-x aria-label="סגירה">✕</button><h2>' + (ck ? 'מה חסר עכשיו' : wname) + '</h2><div class="x-lp-b">' + (ck ? chtml() : whtml()) + '</div></div>';
      dlg.showModal();
      dlg.scrollTop = 0;
      return;
    }
    const b = e.target.closest('.x-ls'); if (!b) return;
    const r = rows[+b.dataset.i];
    dlg.innerHTML = '<div class="x-lp' + hue(r) + '><button type="button" class="x-lp-x" data-x aria-label="סגירה">✕</button><h2>' + esc(r.course) + ' · שיעור ' + esc(r.num) + '</h2><p class="x-lp-t">' +
      name(new Date(r.start)) + ', <bdi>' + esc(r.start.slice(11, 16)) + '</bdi> · ' + topic(r) + '</p><div class="x-lp-b">' + content(r) + '</div></div>';
    dlg.showModal();
    dlg.scrollTop = 0;
  });
})();
