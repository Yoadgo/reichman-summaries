/* "השיעורים הקרובים": ההכנה לשיעורים, רק לבעל האתר.
   הסוכן במק כותב את הנתונים ל-Firestore (admin/agent/state/prep), והכללים שם מתירים קריאה רק לו.
   בקוד האתר (שהוא ציבורי) אין שעות, נושאים או תוכן הכנה. מי שלא מורשה לא רואה כלום. */
(async function () {
  const me = document.querySelector('script[data-prep]'), box = document.getElementById('x-prep');
  if (!me || !box) return;
  for (let i = 0; i < 100 && !window.xAuth; i++) await new Promise(r => setTimeout(r, 100));   // auth.js הוא module ונטען אחרינו
  const ctx = window.xAuth && await window.xAuth.ready;
  if (!ctx || !ctx.isAdmin) return;
  let rows = [];
  try {
    const s = await ctx.F.getDoc(ctx.F.doc(ctx.db, 'admin', 'agent', 'state', 'prep'));
    if (!s.exists()) return;
    rows = JSON.parse(s.data().json || '[]');
  } catch (e) { return; }
  const ROOT = me.dataset.root || '', COURSE = me.dataset.course || '', HUES = JSON.parse(me.dataset.hues || '{}');
  const esc = s => String(s == null ? '' : s).replace(/[&<>"]/g, c => ({'&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;'}[c]));
  const path = p => ROOT + p.split('/').map(encodeURIComponent).join('/');
  const now = new Date(), day = d => new Date(d.getFullYear(), d.getMonth(), d.getDate());
  const gap = d => Math.round((day(d) - day(now)) / 864e5);
  const DAYS = ['ראשון', 'שני', 'שלישי', 'רביעי', 'חמישי', 'שישי', 'שבת'];
  const name = d => (gap(d) === 0 ? 'היום' : gap(d) === 1 ? 'מחר' : 'יום ' + DAYS[d.getDay()]) + ', ' + d.getDate() + '.' + (d.getMonth() + 1);
  rows = rows.filter(r => new Date(r.end) > now && (!COURSE || (r.course === COURSE && r.ai))).sort((a, b) => a.start < b.start ? -1 : 1);
  if (!rows.length) return;
  // דף הבית: יום הלימודים הקרוב (וגם מחר, אם היום עוד יש שיעור). דף הקורס: השיעור הבא בלבד
  const first = gap(new Date(rows[0].start));
  rows = COURSE ? rows.slice(0, 1) : rows.filter(r => { const g = gap(new Date(r.start)); return g === first || (first === 0 && g === 1); });
  const ul = (h, xs) => xs && xs.length ? '<h4>' + h + '</h4><ul>' + xs.map(x => '<li>' + esc(x) + '</li>').join('') + '</ul>' : '';
  const ST = {have: 'בתיקייה', downloaded: 'ירדה לתיקייה', link: 'קישור במודל', missing: 'לא נמצאה'};
  function card(r) {
    const a = r.ai, topic = r.topic || (a && a.topic) || '', guess = !r.topic && a && a.topic && !a.sure;
    const links = (r.own ? '<a class="x-btn" href="' + path(r.own) + '">הסיכום של השיעור כבר מוכן ←</a>' : '') +
      (r.prev ? '<a class="x-btn" href="' + path(r.prev.u) + '">לחזור על סיכום שיעור ' + esc(r.prev.n) + ' ←</a>' : '');
    const reads = (r.readings || []).map(x => '<li>' + (/^https:\/\//.test(x.url || '') ? '<a href="' + esc(x.url) + '" target="_blank" rel="noopener">' + esc(x.cite) + '</a>' : '<bdi>' + esc(x.cite) + '</bdi>') +
      (x.pages ? ' (עמ\' <bdi>' + esc(x.pages) + '</bdi>)' : '') + ' <small>' + (ST[x.state] || '') + '</small></li>').join('');
    const body = (a ? ul('מה לזכור מהשיעור הקודם', a.recap) + '<h4>מה צפוי</h4><p>' + esc(a.expect) + '</p>' + ul('שאלות להקשיב להן', a.questions)
      : '<p>ההכנה נכתבת יום לפני השיעור, אחרי 15:00.</p>') +
      (reads ? '<h4>קריאות חובה</h4><ul>' + reads + '</ul>' : '') + (links ? '<p class="x-pr-l">' + links + '</p>' : '');
    return '<details class="x-pr x-hue" style="--h:' + (HUES[r.course] || 235) + '"' + (COURSE ? ' open' : '') + '><summary><span class="x-pr-t">' + esc(r.start.slice(11, 16)) + '</span>' +
      '<span class="x-pr-h"><b>' + (COURSE ? 'שיעור ' + esc(r.num) : esc(r.course) + ' · שיעור ' + esc(r.num)) + '</b><small>' + (topic ? (guess ? 'כנראה: ' : '') + esc(topic) : 'הנושא עוד לא ידוע') + '</small></span>' +
      '<span class="x-pr-s">' + (a ? 'הכנה מוכנה' : '') + '</span></summary><div class="x-pr-b">' + body + '</div></details>';
  }
  const days = {};
  rows.forEach(r => { const k = r.start.slice(0, 10); (days[k] = days[k] || []).push(r); });
  box.innerHTML = Object.keys(days).map(k => '<h2 class="x-sec">' + (COURSE ? 'הכנה לשיעור הבא · ' : 'השיעורים של ') + name(new Date(days[k][0].start)) +
    '<small>רק אתה רואה</small></h2><div class="x-prs">' + days[k].map(card).join('') + '</div>').join('');
  box.hidden = false;
})();
