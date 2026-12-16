// לשונית "סוכן" בדשבורד האחורי. נטענת ע"י admin.js רק אחרי כניסה עם Google.
// הלוח עצמו לא יושב באתר: הסוכן במק כותב אותו ל-Firestore (admin/agent/state/dashboard),
// והכלל שם מתיר קריאה רק למייל של יועד. כאן רק מושכים ומציגים, באותו עיצוב כמו הלוח במק.
export default async function (el, ctx) {
  const { F, db } = ctx;
  el.innerHTML = '<p class="x-adm-note">טוען את לוח הסוכן…</p>';
  const load = async () => {
    let snap;
    try {
      snap = await F.getDoc(F.doc(db, 'admin', 'agent', 'state', 'dashboard'));
    } catch (err) {
      el.innerHTML = '<p class="x-adm-note">לא הצלחתי לקרוא את לוח הסוכן. ' +
        (String(err && err.code).includes('permission') ? 'החשבון הזה לא מורשה.' : 'לבדוק חיבור לאינטרנט ולנסות שוב.') + '</p>';
      return;
    }
    if (!snap.exists()) {
      el.innerHTML = '<p class="x-adm-note">הסוכן עוד לא שלח לוח. הוא יופיע כאן אחרי הריצה הבאה שלו במק.</p>';
      return;
    }
    const d = snap.data();
    el.innerHTML = '';
    const bar = document.createElement('div');
    bar.className = 'x-adm-note';
    bar.style.cssText = 'display:flex;gap:12px;align-items:center;margin:0 0 8px';
    const when = document.createElement('span');
    when.textContent = 'הלוח נשלח מהמק ב-' + (d.at || '?');
    const btn = document.createElement('button');
    btn.type = 'button';
    btn.textContent = 'רענון';
    btn.style.cssText = 'font:inherit;border:0;background:none;color:inherit;text-decoration:underline;cursor:pointer;padding:0';
    btn.onclick = load;
    bar.append(when, btn);
    const frame = document.createElement('iframe');
    frame.title = 'לוח הסוכן';
    frame.setAttribute('sandbox', 'allow-scripts allow-popups allow-top-navigation-by-user-activation');   // בלי same-origin: ה-HTML מהכספת לא נוגע בטוקן הכניסה
    frame.style.cssText = 'display:block;width:100%;border:0;border-radius:18px;height:calc(100dvh - ' +
      Math.round(el.getBoundingClientRect().top + 60) + 'px);min-height:560px';
    frame.srcdoc = d.html || '';
    el.append(bar, frame);
  };
  await load();
}
