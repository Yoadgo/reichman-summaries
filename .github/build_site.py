#!/usr/bin/env python3
"""Build the summaries site from the summaries themselves.

Every summary made by the study-summaries skill carries <meta name="summary:*">
tags (course, course type, lesson, lecturer, sources...). This script reads
those tags and builds:
  * index.html            home page: bento tiles (active course, continue reading,
                          what's new, deadlines, other courses, recently added)
  * <semester>/<course>/index.html   one page per course (summaries, material,
                          examples, concept glossary with flashcards)
  * a copy of every summary, with site navigation added to its existing top bar
  * site.js / site.css / x.css, search.json, manifest, service worker

The look comes from the newest summary's own stylesheet, so the site always
matches the summary format. Reading progress, "continue where I stopped" and
"what's new" are read in the browser from what the summaries already save
(localStorage keys sum:<path> and sum-pos:<path>).

Optional, in a course's _פרופיל-קורס.md:
  ## מועדים
  - 15.1.2027: הגשת עבודת גמר

Only summaries in the new format (with summary:* tags) are published.
Your own files are never changed; only the output folder is written.

Usage: python3 .github/build_site.py [source_dir] [output_dir]
"""
import datetime
import unicodedata
import base64
import hashlib
import html
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path
from urllib.parse import quote

SRC = Path(sys.argv[1] if len(sys.argv) > 1 else ".").resolve()
OUT = Path(sys.argv[2] if len(sys.argv) > 2 else "_site").resolve()
ASSETS = Path(__file__).resolve().parent / "site-assets"
PROFILE = "_פרופיל-קורס.md"
esc = lambda s: html.escape(str(s), quote=True)
HUES = [290, 235, 190, 150, 65, 28, 345, 260]   # one colour per course, from the summary's family
SITE_URL = "https://yoadgo.github.io/reichman-summaries/"
# an icon per course: "**אייקון:** ⚛️" in the course profile wins; otherwise by a word in the course name
# כניסה עם Google ומעקב שימוש (Firebase). ריק = האתר נבנה בלי כניסה, כמו קודם.
# הערכים האלה אינם סוד: הם מזהים את הפרויקט בלבד, וההגנה כולה בכללים שב-.github/site-assets/firestore.rules.
FIREBASE_CONFIG = {
    "apiKey": "AIzaSyDLXImR71JE7QASM_KJQort1LawshZZtCY",
    "authDomain": "reichman-summaries.firebaseapp.com",
    "projectId": "reichman-summaries",
    "appId": "1:993281695303:web:bbeb73a518928a1da01b62",
    # מזהה הלקוח (Web client ID) של Google, לכפתור הכניסה הרשמי. ריק = חלון הקופץ של Firebase (נשבר באייפון).
    "gis": "993281695303-uod4el8cngbbm97vjunh3bmppq04dcsq.apps.googleusercontent.com",
}
if os.environ.get("FIREBASE_CONFIG"):
    FIREBASE_CONFIG = json.loads(os.environ["FIREBASE_CONFIG"])
FIREBASE_SDK = "https://www.gstatic.com/firebasejs/13.5.1/"
# לפני שהעמוד מצויר: מי שלא נכנס אף פעם בדפדפן הזה לא רואה תוכן עד שמסך הכניסה עולה.
AUTH_LOCK = "<script>try{if(!localStorage.getItem('x-uid'))document.documentElement.classList.add('x-lock');}catch(e){}</script>"


def auth_head(open_page=False):
    return AUTH_LOCK if FIREBASE_CONFIG and not open_page else ""


def auth_script(root, open_page=False):
    if not FIREBASE_CONFIG:
        return ""
    flag = ' data-open="1"' if open_page else ""
    return (f'<script type="module" src="{root}auth.js" data-x-auth data-root="{root}" data-sdk="{FIREBASE_SDK}" '
            f'data-cfg="{html.escape(json.dumps(FIREBASE_CONFIG), quote=True)}"{flag}></script>'
            + ("" if open_page else f'<script src="{root}slides.js" defer data-root="{root}"></script>'))


ICONS = [("גרעינ", "⚛️"), ("סין", "🐉"), ("משחקים", "♟️"), ("נתונים", "📊"), ("SQL", "📊"), ("בינה מלאכותית", "🤖"),
         ("כלכל", "💹"), ("משפט", "⚖️"), ("היסטורי", "📜"), ("ביטחון", "🛡️"), ("אסטרטגי", "🧭")]


# ---------------------------------------------------------------- helpers
def url(*parts):
    return "/".join(quote(p) for p in parts)


def natural_key(text):
    return [int(t) if t.isdigit() else t for t in re.split(r"(\d+)", str(text))]


def lesson_range(value):
    nums = [int(n) for n in re.findall(r"\d+", value or "")]
    return (nums[0], nums[-1]) if nums else None


def semester_key(label):
    year = 0 if "ראשונה" in label or "א׳ ·" in label else 1 if re.search(r"שני[יה]|ב׳ ·", label) else 2 if "שלישית" in label else 9
    sem = 1 if re.search(r"סמסטר ב|סימסטר ב", label) else 0
    return (year, sem, label)


def strip_tags(s):
    return " ".join(html.unescape(re.sub(r"<[^>]+>", " ", s)).split())


def git_changes(rel):
    """(date, message) of the newest commit that touched a summary, only if it changed after it first went up."""
    try:
        out = subprocess.run(["git", "log", "--format=%cs%x09%s", "--", str(rel)], cwd=SRC,
                             capture_output=True, text=True, timeout=20).stdout.strip().splitlines()
    except Exception:
        return None
    if len(out) < 2:
        return None
    d, msg = out[0].split("\t", 1)
    return d, re.sub(r"^[^:]{2,40}:\s*", "", msg).strip()


def course_icon(c):
    if c.get("icon"):
        return c["icon"]
    return next((i for k, i in ICONS if k in c["name"]), "📘")


def og_tags(title, desc=""):
    return (f'<meta property="og:title" content="{esc(title)}">'
            f'<meta property="og:description" content="{esc(desc or "סיכומי לימודים · אוניברסיטת רייכמן")}">'
            f'<meta property="og:image" content="{SITE_URL}icon-512.png"><meta property="og:type" content="article">'
            f'<meta name="twitter:card" content="summary">')


def section_texts(text):
    """Plain text of every topic in a summary, for the full-text search: [(id, title, text)]."""
    body = re.sub(r"<(script|style|svg)\b.*?</\1>", " ", text, flags=re.S)
    body = re.sub(r'<span class="ref\b[^"]*">.*?</span>', " ", body, flags=re.S)
    starts = [(m.start(), m.group(1)) for m in re.finditer(r'<details class="topic" id="([^"]+)"', body)]
    out = []
    for i, (pos, tid) in enumerate(starts):
        end = starts[i + 1][0] if i + 1 < len(starts) else len(body)
        chunk = body[pos:end]
        cut = chunk.find("</section>")
        if cut > 0:
            chunk = chunk[:cut]
        h = re.search(r"<h3[^>]*>(.*?)</h3>", chunk, re.S)
        out.append((tid, strip_tags(h.group(1)) if h else "", strip_tags(chunk)))
    # what is outside the topics (overview, glossary intro): one entry for the whole summary
    m = re.search(r"<main\b.*?</main>", body, re.S)
    if m and not starts:
        out.append(("", "", strip_tags(m.group(0))))
    elif m:
        first = re.search(r'<details class="topic"', m.group(0))
        head = m.group(0)[:first.start()] if first else ""
        if head.strip():
            out.append(("", "", strip_tags(head)))
    return out


FIG_RE = re.compile(r"<figure\b([^>]*)>(.*?)</figure>", re.S)


def fig_id(i, attrs):
    m = re.search(r'\bid="([^"]+)"', attrs)
    return m.group(1) if m else f"fig-{i + 1}"


def add_fig_ids(text):
    """Give every <figure> an id (fig-N, by page order) so search results can link straight to it."""
    n = [0]
    def one(m):
        i = n[0]
        n[0] += 1
        return m.group(0) if 'id="' in m.group(1) else f'<figure id="{fig_id(i, "")}"{m.group(1)}>'
    return re.sub(r"<figure\b([^>]*)>", one, text)


ATTR_START_RE = re.compile(r'\s(?:aria-label|title|alt|data-tr)="')
ATTR_END_RE = re.compile(r'"(?=\s+[a-zA-Z_:][\w:.-]*=|\s*/?>)')


def repair_attrs(text, rel):
    """A plain " inside a double-quoted label (e.g. סבא"א, קוט"ש, "אם...") cuts the label short
    and leaves junk attributes. Re-escape it as &quot; and report where it happened."""
    out, pos = [], 0
    for m in ATTR_START_RE.finditer(text):
        if m.start() < pos:
            continue
        first = text.find('"', m.end())
        if first < 0 or ATTR_END_RE.match(text, first):
            continue                      # the label ends cleanly
        end = ATTR_END_RE.search(text, first + 1)
        if not end or "<" in text[m.end():end.start()]:
            continue                      # no safe end inside this tag: leave it
        label = text[m.end():end.start()]
        out.append(text[pos:m.end()] + label.replace('"', "&quot;"))
        pos = end.start()
        print(f"::warning file={rel}::fixed a stray quote inside a label attribute: {label[:60]}…")
    return "".join(out) + text[pos:] if out else text


def svg_file(svg):
    """Make an inline SVG valid as a stand-alone file; None if it still is not valid XML."""
    from xml.parsers import expat
    if "xmlns=" not in svg[:300]:
        svg = svg.replace("<svg", '<svg xmlns="http://www.w3.org/2000/svg"', 1)
    # a stray " inside a label attribute (e.g. סבא"א) ends the attribute early in XML
    svg = re.sub(r'(\s(?:aria-label|title|alt)=")(.*?)("(?=\s+[\w:-]+=|\s*/?>))',
                 lambda m: m.group(1) + m.group(2).replace('"', "&quot;") + m.group(3), svg, flags=re.S)
    svg = re.sub(r"&(?!(?:amp|lt|gt|quot|apos|#\d+|#x[0-9a-fA-F]+);)(\w+);",
                 lambda m: html.unescape("&" + m.group(1) + ";"), svg)
    try:
        expat.ParserCreate().Parse(svg, True)
    except Exception:
        return None
    return svg.encode("utf-8")


def figures(text):
    """[{id, cap, note, kind, img|svg|table, topic}] for every graphic in a summary."""
    topics = [(m.start(), m.group(1)) for m in re.finditer(r'<details class="topic" id="([^"]+)"', text)]
    out = []
    for i, m in enumerate(FIG_RE.finditer(text)):
        attrs, body = m.group(1), m.group(2)
        main = re.sub(r'<div class="panel orig">.*?</div>', " ", body, flags=re.S)
        cap = re.search(r"<figcaption[^>]*>(.*?)</figcaption>", main, re.S)
        cap = re.sub(r'<span class="(redrawn|ref)\b[^"]*">.*?</span>', "", cap.group(1), flags=re.S) if cap else ""
        notes = " ".join(re.sub(r'<span class="(redrawn|ref)\b[^"]*">.*?</span>', "", n, flags=re.S)
                         for n in re.findall(r'<p class="note">(.*?)</p>', main, re.S))
        img = re.search(r'<div class="panel"[^>]*>\s*<img[^>]*src="data:image/([a-z+]+);base64,([^"]+)"', body)
        svg = re.search(r'<div class="panel"[^>]*>\s*(<svg\b.*?</svg>)', body, re.S)
        table = re.search(r"<table\b.*?</table>", main, re.S)
        kind = "chart" if svg else "image" if img else "table" if table else "diagram"
        topic = ""
        for pos, tid in topics:
            if pos < m.start():
                topic = tid
        f = {"id": fig_id(i, attrs), "cap": strip_tags(cap), "note": strip_tags(notes), "kind": kind, "topic": topic}
        if img:
            f["img"] = (img.group(1), img.group(2))
        elif svg:
            f["svg"] = svg.group(1)
        elif table:
            f["table"] = re.sub(r'\s(style|class|data-[\w-]+)="[^"]*"', "", table.group(0))[:6000]
        if f["cap"] or f["note"]:
            out.append(f)
    return out


def git_date(rel):
    try:
        out = subprocess.run(["git", "log", "-1", "--format=%cs", "--", str(rel)], cwd=SRC,
                             capture_output=True, text=True, timeout=20).stdout.strip()
        if out:
            return out
    except Exception:
        pass
    return datetime.date.fromtimestamp((SRC / rel).stat().st_mtime).isoformat()


def short_date(iso):
    try:
        d = datetime.date.fromisoformat(iso)
        return f"{d.day}.{d.month}"
    except Exception:
        return ""


# ---------------------------------------------------------------- reading a summary
def parse_summary(rel, text):
    metas = {m.group(1): html.unescape(m.group(2))
             for m in re.finditer(r'<meta name="summary:([\w-]+)" content="([^"]*)"', text)}
    if "type" not in metas:
        return None
    panes = [(m.start(), m.group(1)) for m in re.finditer(r'<section class="pane" id="([^"]+)"', text)]
    def pane_at(pos):
        cur = None
        for start, pid in panes:
            if start < pos:
                cur = pid
        return cur
    tabs = [(m.group(1), strip_tags(m.group(2)))
            for m in re.finditer(r'role="tab"[^>]*data-pane="([^"]+)"[^>]*>(.*?)</', text)]
    topics = []
    for m in re.finditer(r'<details class="topic" id="([^"]+)"[^>]*>\s*<summary>(.*?)</summary>', text, re.S):
        h = re.search(r"<h3[^>]*>(.*?)</h3>", m.group(2), re.S)
        g = re.search(r'class="tgist">(.*?)</span>', m.group(2), re.S)
        n = re.search(r'<span class="n[^"]*">(.*?)</span>', m.group(2), re.S)
        topics.append({"id": m.group(1), "title": strip_tags(h.group(1)) if h else strip_tags(m.group(2)),
                       "gist": strip_tags(g.group(1)) if g else "", "n": strip_tags(n.group(1)) if n else "",
                       "pane": pane_at(m.start())})
    concepts = []
    for m in re.finditer(r'<div class="flash" id="([^"]+)"([^>]*)>(.*?)<span class="hint"', text, re.S):
        body = m.group(3)
        t = re.search(r'<p class="t">(.*?)</p>', body, re.S)
        en = re.search(r'<div class="en">(.*?)</div>', body, re.S)
        d = re.search(r'<p class="def">(.*?)</p>', body, re.S)
        src = re.search(r'data-src="([^"]*)"', m.group(2))
        dtext = re.sub(r'<span class="ref\b[^"]*">.*?</span>', "", d.group(1), flags=re.S) if d else ""
        concepts.append({"id": m.group(1), "term": strip_tags(t.group(1)) if t else m.group(1),
                         "en": strip_tags(en.group(1)) if en else "", "def": strip_tags(dtext),
                         "src": html.unescape(src.group(1)) if src else ""})
    tools = [{"id": m.group(1), "title": strip_tags(m.group(2))}
             for m in re.finditer(r'<div class="lessonhead" id="([^"]+)">(.*?)</div>', text, re.S)]
    hero = re.search(r'<ul class="chips"[^>]*>(.*?)</ul>', text, re.S)
    parts = [(m.group(1), strip_tags(m.group(2)), strip_tags(m.group(3)))
             for m in re.finditer(r'<a href="#([^"]+)"[^>]*><span class="n">(.*?)</span>(.*?)</a>', hero.group(1) if hero else "", re.S)]
    gist = re.search(r'<(?:p|div) class="gist">(.*?)</(?:p|div)>', text, re.S)
    gist = re.sub(r'<span class="(lbl|ref|rs|rf)\b[^"]*">.*?</span>', "", gist.group(1), flags=re.S) if gist else ""
    title = metas.get("lesson-title") or metas.get("title") or rel.stem
    combined = "סיכום-כולל" in rel.name or title.startswith("סיכום כולל")
    page = len(rel.parts) >= 4 and rel.parts[-3] == "סיכומים" and rel.parts[-2] in ("קורס", "_קורס")   # עמוד קורס: ציר זמן, מילון מושגים
    practice = rel.parts[-2] == "תרגולים" or metas.get("kind") == "practice"   # תרגול: שורה מוזחת מתחת לשיעור שלו
    kind = "page" if page else "reading" if metas["type"] == "reading" else "practice" if practice else "combined" if combined else "lesson"
    return {"rel": rel, "meta": metas, "kind": kind, "title": title, "tabs": tabs, "topics": topics,
            "concepts": concepts, "tools": tools, "parts": parts, "gist": strip_tags(gist), "range": lesson_range(metas.get("lesson")),
            "learned": len(re.findall(r'class="learned"', text)),
            "updated": metas.get("updated") or git_date(rel)}


def parse_profile(path):
    info = {"lessons": [], "dates": []}
    if not path.exists():
        return info
    text = path.read_text(encoding="utf-8")
    for key, label in (("lecturer", "מרצה"), ("type", "סוג הקורס"), ("semester", "סמסטר"), ("assessment", "הערכה"), ("icon", "אייקון"),
                       ("short", "קיצור"), ("glyph", "סמליל")):
        m = re.search(rf"\*\*{label}:\*\*\s*(.+)", text)
        if m:
            info[key] = re.sub(r"\s*\(.*?\)", "", m.group(1)).strip().rstrip(".")
    # standard list:  "## שיעורים לפי הסילבוס" then "- 3: הדרך לסין המודרנית"
    sec = re.search(r"^##\s*שיעורים לפי הסילבוס\s*$(.*?)(?=^##|\Z)", text, re.S | re.M)
    if sec:
        for m in re.finditer(r"^-\s*([\d–\-]+)\s*[:.]\s*(.+)$", sec.group(1), re.M):
            info["lessons"].append((lesson_range(m.group(1)), m.group(1).replace("-", "–"), m.group(2).strip()))
    else:  # older mapping style: "- **שיעור 3, הדרך לסין המודרנית:**"
        for m in re.finditer(r"^-\s*\*\*שיעור(?:ים)?\s+([\d–\-]+),\s*([^:*]+?):\*\*", text, re.M):
            info["lessons"].append((lesson_range(m.group(1)), m.group(1), m.group(2).strip()))
    # optional deadlines:  "## מועדים" then "- 15.1.2027: הגשת עבודת גמר"
    sec = re.search(r"^##\s*(?:מועדים|מטלות ומבחנים)\s*$(.*?)(?=^##|\Z)", text, re.S | re.M)
    if sec:
        for m in re.finditer(r"^-\s*\**(\d{1,2})\.(\d{1,2})\.(\d{2,4})\**\s*[:\-–]\s*(.+)$", sec.group(1), re.M):
            d, mo, y = int(m.group(1)), int(m.group(2)), int(m.group(3))
            y += 2000 if y < 100 else 0
            try:
                info["dates"].append((datetime.date(y, mo, d).isoformat(), m.group(4).strip()))
            except ValueError:
                pass
    return info


# ---------------------------------------------------------------- shared look
def design_css(sample_text):
    """The whole stylesheet of the newest summary. Site pages are built from the
    summary's own parts (top bar, hero, tabs, cards, chips), so they always match it."""
    return re.search(r"<style>(.*?)</style>", sample_text, re.S).group(1)


# Parts used on the site pages AND inside the summary copies (search overlay, rows, pills).
SHARED_CSS = r"""
/* ---------- site parts shared with the summary copies ---------- */
@view-transition{navigation:auto}
.x-hue{--accent:oklch(47% .15 var(--h));--accent-soft:oklch(95.5% .028 var(--h));--rule:oklch(90% .03 var(--h))}
[data-theme="dark"] .x-hue{--accent:oklch(80% .1 var(--h));--accent-soft:oklch(29% .05 var(--h));--rule:oklch(35% .04 var(--h))}
@media (prefers-color-scheme:dark){:root:not([data-theme="light"]) .x-hue{--accent:oklch(80% .1 var(--h));--accent-soft:oklch(29% .05 var(--h));--rule:oklch(35% .04 var(--h))}}
.x-pill{flex:0 0 auto;display:inline-flex;align-items:center;justify-content:center;min-width:58px;border-radius:999px;padding:2px 10px;font-size:11.5px;font-weight:600;background:var(--accent-soft);color:var(--accent);white-space:nowrap}
.x-pill.r{background:color-mix(in srgb,var(--ok) 14%,var(--surface));color:var(--ok)}
.x-pill.rd{background:color-mix(in srgb,var(--ext) 14%,var(--surface));color:var(--ext)}
.x-pill.pr{background:color-mix(in srgb,var(--warn) 15%,var(--surface));color:color-mix(in srgb,var(--warn) 80%,var(--ink))}
.x-pill.k{background:color-mix(in srgb,var(--marker-solid) 24%,var(--surface));color:var(--ink)}
.x-rows{background:var(--surface);border:1px solid var(--rule);border-radius:var(--r-lg);box-shadow:var(--shadow);overflow:hidden}
.x-row{display:flex;align-items:center;gap:14px;padding:13px 18px;border-top:1px solid var(--rule);color:var(--ink);text-decoration:none;transition:background .15s}
.x-row:first-child{border-top:0}
a.x-row:hover,.x-row.sel{background:var(--accent-soft)}
.x-row[hidden]{display:none}
.x-head{flex:1;min-width:0}
.x-head b{display:block;font-size:15px;font-weight:500;line-height:1.45}
.x-head small{display:block;font-size:12.5px;color:var(--muted);line-height:1.5;overflow:hidden;text-overflow:ellipsis;display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical}
.x-row .x-end{font-size:12px;color:var(--muted);white-space:nowrap;font-variant-numeric:tabular-nums}
.x-search{display:flex;align-items:center;gap:10px;width:100%;background:var(--surface);border:1px solid var(--rule);border-radius:14px;padding:3px 14px;box-shadow:var(--shadow);color:var(--muted);font:inherit;text-align:start;cursor:text}
.x-search:focus-within,.x-search:hover{border-color:var(--accent)}
.x-search svg{width:18px;height:18px;color:var(--muted);flex:0 0 auto}
.x-search input,.x-search .x-ph{border:0;outline:0;background:transparent;color:var(--ink);font:inherit;font-size:16px;flex:1;min-width:0;padding:9px 0}
.x-search .x-ph{color:var(--muted)}
.x-search kbd{font:500 11.5px var(--body);color:var(--muted);border:1px solid var(--rule);border-radius:6px;padding:1px 7px;white-space:nowrap}
/* search overlay */
.x-ov{position:fixed;inset:0;z-index:90;display:none;align-items:flex-start;justify-content:center;padding:10vh 16px 16px;background:color-mix(in srgb,var(--page) 55%,transparent);-webkit-backdrop-filter:blur(10px) saturate(1.2);backdrop-filter:blur(10px) saturate(1.2)}
.x-ov.on{display:flex;animation:x-fade .16s ease}
.x-ov-box{width:min(720px,100%);max-height:78vh;display:flex;flex-direction:column;background:var(--surface);border:1px solid var(--rule);border-radius:20px;box-shadow:0 24px 70px rgba(20,16,40,.28);overflow:hidden;animation:x-pop .2s cubic-bezier(.2,.9,.3,1.2)}
.x-ov-box .x-search{border:0;border-bottom:1px solid var(--rule);border-radius:0;box-shadow:none;padding:6px 18px}
.x-ov-res{overflow:auto;flex:1}
.x-ov-res .x-row{border-radius:0}
.x-ov-sec{font-size:11.5px;font-weight:600;color:var(--muted);padding:12px 18px 4px;letter-spacing:.02em}
.x-ov-tip{display:flex;gap:16px;justify-content:center;flex-wrap:wrap;font-size:11.5px;color:var(--muted);padding:9px 14px;border-top:1px solid var(--rule)}
.x-ov-tip kbd{font:500 11px var(--body);border:1px solid var(--rule);border-radius:5px;padding:0 5px}
.x-skel{height:14px;border-radius:7px;background:linear-gradient(90deg,var(--accent-soft) 25%,color-mix(in srgb,var(--accent-soft) 40%,var(--surface)) 50%,var(--accent-soft) 75%);background-size:200% 100%;animation:x-shimmer 1.1s linear infinite}
.x-skel.s{width:40%;height:10px;margin-top:8px}
.x-empty{padding:26px 18px;text-align:center;color:var(--muted);font-size:14px}
html.x-noscroll{overflow:hidden}
mark.x-hl{background:var(--marker);color:inherit;border-radius:3px;padding:0 1px}
.x-scope{flex:0 0 auto;display:flex;gap:6px;overflow-x:auto;padding:8px 14px;border-bottom:1px solid var(--rule);scrollbar-width:none}
.x-scope button{flex:0 0 auto;font:500 12.5px var(--body);color:var(--muted);background:var(--surface);border:1px solid var(--rule);border-radius:999px;padding:4px 12px;cursor:pointer;white-space:nowrap}
.x-scope button[aria-pressed="true"]{background:var(--accent);border-color:var(--accent);color:var(--surface)}
.x-scope:empty{display:none}
.x-ov-x{display:none;font:500 14px var(--body);color:var(--accent);background:none;border:0;padding:6px 0 6px 2px;cursor:pointer}
.x-ov-sec span{font-weight:400;opacity:.8}
.x-snip{display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical;overflow:hidden;font-size:13px;line-height:1.6;color:var(--ink);opacity:.82;margin-top:2px}
.x-ov-res .x-row{align-items:flex-start}.x-ov-res .x-pill{margin-top:2px}
mark.x-flash{animation:x-flash 2.4s ease}
@keyframes x-flash{0%,30%{box-shadow:0 0 0 4px var(--marker)}100%{box-shadow:0 0 0 0 transparent}}
#srchBtn,#srch{display:none!important}
.x-top{position:fixed;z-index:70;inset:auto auto 22px 22px;width:44px;height:44px;border-radius:50%;border:1px solid var(--rule);background:var(--surface);color:var(--accent);box-shadow:var(--shadow);display:grid;place-items:center;cursor:pointer;opacity:0;transform:translateY(10px);pointer-events:none;transition:opacity .2s,transform .2s}
.x-top.on{opacity:1;transform:none;pointer-events:auto}
.x-top svg{width:20px;height:20px}
.x-changed{display:flex;gap:8px;align-items:baseline;flex-wrap:wrap;margin:0 0 12px;padding:8px 14px;border-radius:12px;background:var(--accent-soft);color:var(--ink);font-size:14px}
.x-changed b{color:var(--accent);font-weight:600;white-space:nowrap}
.x-changed[hidden]{display:none}
.x-ico{font-style:normal;margin-inline-end:6px}
@media print{.x-top,.x-changed{display:none!important}}
@keyframes x-fade{from{opacity:0}}
@keyframes x-pop{from{opacity:0;transform:translateY(-8px) scale(.98)}}
@keyframes x-shimmer{to{background-position:-200% 0}}
@media (prefers-reduced-motion:reduce){.x-ov.on,.x-ov-box,.x-skel{animation:none}}
@media (max-width:640px){.x-top{bottom:calc(92px + env(safe-area-inset-bottom));left:14px}.x-ov{padding:0;align-items:stretch}.x-ov-box{max-height:none;border-radius:0;width:100%}.x-search kbd,.x-ov-tip{display:none}.x-ov-x{display:block}}
/* ---------- modern look (Apple-like): neutral greys, hairlines, glass, soft depth ---------- */
:root{
  --page:#F5F5F7;--surface:#FFFFFF;--ink:#1D1D1F;--muted:#6E6E73;
  --accent:#0071E3;--accent-soft:#E8F1FC;--rule:rgba(0,0,0,.09);
  --shadow:0 1px 1px rgba(0,0,0,.03),0 4px 14px rgba(0,0,0,.05);
  --shadow-lift:0 2px 4px rgba(0,0,0,.04),0 18px 40px rgba(0,0,0,.10);
  --glass:rgba(251,251,253,.72);
  --body:-apple-system,BlinkMacSystemFont,"SF Pro Text","Rubik",system-ui,sans-serif;
  --display:-apple-system,BlinkMacSystemFont,"SF Pro Display","Rubik",system-ui,sans-serif;
  --r-lg:20px;--r:14px;
}
:root[data-theme="dark"]{
  --page:#000000;--surface:#1C1C1E;--ink:#F5F5F7;--muted:#98989D;
  --accent:#2997FF;--accent-soft:#0B2540;--rule:rgba(255,255,255,.11);
  --shadow:none;--shadow-lift:0 18px 40px rgba(0,0,0,.6);--glass:rgba(22,22,23,.72);
}
@media (prefers-color-scheme:dark){:root:not([data-theme="light"]){
  --page:#000000;--surface:#1C1C1E;--ink:#F5F5F7;--muted:#98989D;
  --accent:#2997FF;--accent-soft:#0B2540;--rule:rgba(255,255,255,.11);
  --shadow:none;--shadow-lift:0 18px 40px rgba(0,0,0,.6);--glass:rgba(22,22,23,.72);}}
/* course colour: only the accent, lines stay neutral */
.x-hue{--accent:oklch(55% .17 var(--h));--accent-soft:oklch(95.5% .03 var(--h));--rule:rgba(0,0,0,.09)}
[data-theme="dark"] .x-hue{--accent:oklch(74% .13 var(--h));--accent-soft:oklch(26% .05 var(--h));--rule:rgba(255,255,255,.11)}
@media (prefers-color-scheme:dark){:root:not([data-theme="light"]) .x-hue{--accent:oklch(74% .13 var(--h));--accent-soft:oklch(26% .05 var(--h));--rule:rgba(255,255,255,.11)}}
body{-webkit-font-smoothing:antialiased;text-rendering:optimizeLegibility}
/* a faint wash of colour behind the top of the page */
body.x-site{background:radial-gradient(1100px 520px at 85% -120px,color-mix(in srgb,var(--accent) 9%,transparent),transparent 70%),radial-gradient(900px 480px at 5% -160px,color-mix(in srgb,#AF52DE 7%,transparent),transparent 70%),var(--page);background-attachment:fixed}
/* glass top bar */
.topbar{background:var(--glass)!important;-webkit-backdrop-filter:saturate(180%) blur(20px);backdrop-filter:saturate(180%) blur(20px);border-bottom:.5px solid var(--rule)!important;box-shadow:none!important}
.topbar .tool,a.tool{border-radius:50%!important;border:0!important;background:transparent!important;transition:background .2s}
.topbar .tool:hover,a.tool:hover{background:color-mix(in srgb,var(--ink) 7%,transparent)!important}
/* type */
.title,.x-name,.x-sec,h1,h2,h3{font-family:var(--display);letter-spacing:-.015em}
.hero .title{font-weight:700;letter-spacing:-.025em}
body.x-site .hero .title{background:linear-gradient(100deg,var(--ink) 30%,color-mix(in srgb,var(--accent) 80%,var(--ink)));-webkit-background-clip:text;background-clip:text;color:transparent}
.x-name{font-weight:650}
.x-sec{font-weight:700;font-size:21px;border-bottom:0!important;padding-bottom:0!important}
.x-sec .x-c{background:color-mix(in srgb,var(--ink) 7%,transparent)}
/* cards: hairline, big radius, soft depth, a light that follows the pointer */
.x-tile,.x-rows,.x-me,.sitenav a,.x-term{border:.5px solid var(--rule)!important;box-shadow:var(--shadow)}
.x-tile{border-radius:22px;overflow:hidden;isolation:isolate}
.x-tile::before{inset:0!important;height:auto!important;border-radius:inherit!important;opacity:0!important;background:radial-gradient(420px circle at var(--mx,50%) var(--my,0%),color-mix(in srgb,var(--accent) 13%,transparent),transparent 60%)!important;transition:opacity .3s;z-index:-1}
.x-tile:hover::before{opacity:1!important}
a.x-tile:hover,.x-tile.lift:hover,.sitenav a:hover,.x-term:hover{transform:translateY(-3px) scale(1.008)!important;box-shadow:var(--shadow-lift)!important;border-color:var(--rule)!important}
.x-tile,.sitenav a,.x-term{transition:transform .45s cubic-bezier(.2,.9,.25,1.15),box-shadow .35s,border-color .2s}
.x-me{background:color-mix(in srgb,var(--surface) 60%,transparent)!important;-webkit-backdrop-filter:blur(14px);backdrop-filter:blur(14px);border-style:solid!important}
.x-me-c + .x-me-c{border-inline-start:.5px solid var(--rule)!important}
.x-me .x-rows,.x-tile .x-rows{border:0!important;box-shadow:none!important;background:transparent!important}
.x-me .x-rows:empty{display:none}
@media (max-width:1100px){.x-me-c + .x-me-c{border-inline-start:0!important;border-top:.5px solid var(--rule)!important}}
.x-row{border-top:.5px solid var(--rule)!important}
.x-row:first-child{border-top:0!important}
.x-recent .x-row + .x-row{border-inline-start:.5px solid var(--rule)!important;border-top:0!important}
/* course icon as a small rounded square */
.x-ico{display:inline-grid;place-items:center;width:1.55em;height:1.55em;border-radius:.45em;background:var(--accent-soft);font-size:.8em;vertical-align:.12em;margin-inline-end:8px}
.x-dot{box-shadow:0 0 0 3px color-mix(in srgb,var(--accent) 22%,transparent)}
/* controls: pills, thin bars */
.x-btn{border-radius:999px!important;padding:8px 18px!important;font-weight:500;transition:transform .2s,filter .2s}
.x-btn:active{transform:scale(.97)}
.x-pill{border-radius:999px;font-weight:600}
.x-bar{height:5px!important;background:color-mix(in srgb,var(--ink) 7%,transparent)!important}
.x-bar::after{background:linear-gradient(90deg,var(--accent),color-mix(in srgb,var(--accent) 60%,#fff))!important}
.x-search{border-radius:14px;border:.5px solid var(--rule)!important;background:color-mix(in srgb,var(--surface) 80%,transparent)!important;-webkit-backdrop-filter:blur(12px);backdrop-filter:blur(12px)}
.chips a,.tabs a,.tabs nav{border-radius:999px}
/* search window like Spotlight: glass, centred */
.x-ov{background:rgba(0,0,0,.18)!important;-webkit-backdrop-filter:blur(6px)!important;backdrop-filter:blur(6px)!important}
.x-ov-box{background:var(--glass)!important;-webkit-backdrop-filter:saturate(180%) blur(30px);backdrop-filter:saturate(180%) blur(30px);border:.5px solid var(--rule)!important;border-radius:22px!important;box-shadow:0 30px 80px rgba(0,0,0,.28)!important}
.x-ov-box .x-search{background:transparent!important;-webkit-backdrop-filter:none;backdrop-filter:none;border:0!important;border-bottom:.5px solid var(--rule)!important}
.x-ov-box .x-search input{font-size:21px!important}
a.x-row:hover,.x-row.sel{background:color-mix(in srgb,var(--accent) 12%,transparent)!important}
.x-ov-res .x-row.sel{background:var(--accent)!important;color:#fff}
.x-ov-res .x-row.sel small,.x-ov-res .x-row.sel .x-snip{color:rgba(255,255,255,.85)!important;opacity:1}
.x-ov-res .x-row.sel .x-pill{background:rgba(255,255,255,.22);color:#fff}
.x-ov-res .x-row{border-top:0!important;margin:0 8px;border-radius:12px!important}
/* gentle entrance while scrolling */
@media (prefers-reduced-motion:no-preference){@supports (animation-timeline:view()){
  .x-tile,.x-me,.x-rows,.sitenav a{animation:x-rise both linear;animation-timeline:view();animation-range:entry 0% entry 40%}}}
@keyframes x-rise{from{opacity:0;transform:translateY(18px) scale(.985)}}
/* search v2: every kind of result has its own shape and weight */
.x-ov input::-webkit-search-cancel-button{-webkit-appearance:none;display:none}
.x-ov-res{padding:2px 0 10px}
.s-grp{padding-bottom:2px}
.s-sec{display:flex;align-items:baseline;gap:7px;padding:12px 20px 3px;font-size:12px;font-weight:600;color:var(--muted)}
.s-sec em{font-style:normal;font-weight:400;opacity:.7}
.s-more{margin-inline-start:auto;font:500 12px var(--body);color:var(--accent);background:none;border:0;cursor:pointer;padding:0 2px}
.s-it{display:flex;align-items:center;gap:10px;margin:0 8px;padding:7px 12px;border-radius:10px;color:var(--ink);text-decoration:none;min-width:0;transition:background .12s}
.s-it.s-hide{display:none}
a.s-it:hover{background:color-mix(in srgb,var(--ink) 5%,transparent)}
a.s-it.sel{background:color-mix(in srgb,var(--accent) 13%,transparent);box-shadow:inset -3px 0 0 var(--accent)}
.s-line b{font-weight:500;font-size:14.5px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;flex:0 1 auto;min-width:0;max-width:70%}
.s-line small,.s-def{color:var(--muted);font-size:12.5px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;flex:1 1 0;min-width:0}
.s-tag{flex:0 0 auto;font-size:11px;font-weight:600;color:var(--muted);border:.5px solid var(--rule);border-radius:6px;padding:0 6px;line-height:19px}
.s-hash{flex:0 0 auto;width:16px;text-align:center;color:var(--muted);font-weight:600;opacity:.7}
.s-con b{font-weight:600}
.s-en{direction:ltr;unicode-bidi:isolate;flex:0 0 auto;color:var(--muted);font-size:12px;font-weight:400}
.s-txt{display:block;padding:8px 12px}
.s-txt small{display:block;font-size:12px;color:var(--muted);white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.s-txt .s-snip{display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical;overflow:hidden;font-size:13.5px;line-height:1.65}
.s-chips{display:flex;flex-wrap:wrap;gap:6px;padding:4px 20px 6px}
.s-chips .s-it{margin:0;padding:5px 13px;border:.5px solid var(--rule);border-radius:999px;font-size:13.5px;font-weight:500;background:color-mix(in srgb,var(--surface) 70%,transparent)}
.s-chips a.s-it.sel{box-shadow:0 0 0 1.5px var(--accent)}
.s-best{margin:8px 8px 4px;padding:12px 14px;gap:14px;align-items:flex-start;border-radius:14px}
.s-ic{flex:0 0 auto;width:42px;height:42px;border-radius:11px;display:grid;place-items:center;background:color-mix(in srgb,var(--accent) 14%,transparent);color:var(--accent);font-size:21px}
.s-ic svg{width:21px;height:21px}
.s-body{flex:1;min-width:0}
.s-kind{display:block;font-size:12px;color:var(--muted);white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.s-best b{display:block;font-size:18px;font-weight:600;line-height:1.4}
.s-best .s-snip{display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical;overflow:hidden;font-size:13.5px;line-height:1.6;color:var(--muted);margin-top:3px}
.s-go{align-self:center;flex:0 0 auto;color:var(--muted);font-size:11px;border:.5px solid var(--rule);border-radius:6px;padding:0 6px;opacity:0}
.s-best.sel .s-go{opacity:1}
.s-note{padding:12px 20px 0;font-size:12.5px;color:var(--muted)}
.s-dym{font:inherit;font-weight:600;color:var(--accent);background:none;border:0;cursor:pointer;padding:0 3px}
.s-wide{display:block;margin:12px auto 2px;font:500 13px var(--body);color:var(--accent);background:none;border:0;cursor:pointer}
@media (hover:none){a.s-it:hover{background:none}a.s-it.sel{background:none;box-shadow:none}a.s-best.sel{background:color-mix(in srgb,var(--accent) 9%,transparent)}.s-go{display:none}.s-chips a.s-it.sel{box-shadow:none}}
@media (max-width:640px){.s-line{flex-wrap:wrap;row-gap:0}.s-line b{max-width:none;flex:1 1 auto}.s-line small,.s-con .s-def{flex:1 0 100%;padding-inline-start:26px}.s-con .s-def{padding-inline-start:0}.s-sec{padding:12px 16px 3px}.s-chips{padding:4px 16px 6px}}
/* search v3: type filter, preview pane, recent searches */
.x-ov-main{display:flex;flex:1;min-height:0}
/* the window is 20% larger than the first version (720px -> 864px, and with the preview pane 1040 -> 1250) */
@media (min-width:641px){.x-ov-box{width:min(864px,100%)!important;max-height:88vh!important}.x-ov{padding-top:6vh!important}}
.x-ov-main .x-ov-res{flex:1 1 auto;min-width:0}
.x-ov-pv{display:none}
.s-pvt,.s-tipv{display:none!important}
@media (min-width:900px){
  .s-pvt{display:inline-flex!important;align-items:center;gap:5px;flex:0 0 auto;font:500 12.5px var(--body);color:var(--muted);background:none;border:.5px solid var(--rule);border-radius:999px;padding:3px 11px;cursor:pointer}.s-pvt:hover{color:var(--ink)}.s-pvt[aria-pressed="true"]{background:color-mix(in srgb,var(--accent) 14%,transparent);color:var(--accent);border-color:transparent}
  .s-tipv{display:inline!important}
  .s-pvt svg{width:14px;height:14px}
  .x-ov-box.pvon{width:min(1250px,96vw)!important;height:min(790px,88vh)}
  .x-ov-box.pvon .x-ov-main .x-ov-res{flex:0 0 56%}
  .x-ov-box.pvon .x-ov-pv{display:block;flex:1 1 auto;min-width:0;overflow:auto;border-inline-start:.5px solid var(--rule);padding:18px 22px 22px;background:color-mix(in srgb,var(--ink) 2.5%,transparent)}}
.x-ov-pv h4{margin:4px 0 2px;font-size:21px;font-weight:600;line-height:1.35;color:var(--ink)}
.x-ov-pv p{margin:8px 0;font-size:14px;line-height:1.7;color:var(--ink)}
.x-ov-pv .s-pm{margin:0 0 10px;font-size:12.5px;color:var(--muted)}
.x-ov-pv .s-pen{margin:0;direction:ltr;text-align:end;font-size:13px;color:var(--muted)}
.x-ov-pv .s-px{color:var(--muted);font-size:13.5px}
.s-pk{font-size:11.5px;font-weight:600;color:var(--accent);letter-spacing:.02em;margin-top:6px}
.s-pl{display:flex;flex-direction:column;gap:2px;margin:6px -8px}
.s-pvl{display:block;padding:7px 8px;border-radius:9px;color:var(--ink);text-decoration:none}
.s-pvl:hover{background:color-mix(in srgb,var(--accent) 10%,transparent)}
.s-pvl b{display:block;font-size:13.5px;font-weight:500}
.s-pvl span{display:block;font-size:12.5px;color:var(--muted);line-height:1.6}
.s-open{display:inline-block!important;margin-top:10px;font-size:13px!important;font-weight:600;color:var(--accent)!important}
.s-pe{height:100%;display:flex;flex-direction:column;align-items:center;justify-content:center;gap:10px;color:var(--muted);font-size:13px;text-align:center;opacity:.8}
.s-pe svg{width:30px;height:30px;opacity:.5}
.x-scope .s-k em{font-style:normal;opacity:.65;font-weight:400}
.x-scope .s-div{flex:0 0 1px;align-self:stretch;margin:3px 4px;background:var(--rule)}
.s-q{font:500 13px var(--body);color:var(--ink);background:color-mix(in srgb,var(--surface) 70%,transparent);border:.5px solid var(--rule);border-radius:999px;padding:4px 12px;cursor:pointer}
.s-q:hover{border-color:var(--accent)}
.s-txt small b{font-weight:600;color:var(--ink)}
/* phone: the search field sits at the bottom, near the thumb (results read top-down above it) */
@media (max-width:640px){
  .x-ov-box{height:100%}
  .x-ov-main{order:1}
  .x-ov-box .x-scope{order:2;border-bottom:0!important;border-top:.5px solid var(--rule)}
  .x-ov-box .x-search{order:3;border-bottom:0!important;border-top:.5px solid var(--rule)!important;padding-bottom:calc(6px + env(safe-area-inset-bottom))!important}
  .x-ov-res{display:flex;flex-direction:column}
  .x-ov-res>.x-empty:only-child{margin-top:auto}}
/* graphics in search */
.s-fi{flex:0 0 auto;width:22px;height:22px;display:grid;place-items:center;border-radius:6px;color:var(--accent);background:color-mix(in srgb,var(--accent) 12%,transparent)}
.s-fi svg{width:14px;height:14px}
.s-pfig{margin:10px 0;border:.5px solid var(--rule);border-radius:12px;overflow:hidden;background:#fff}
.s-pfig img{display:block;width:100%;height:auto;max-height:340px;object-fit:contain}
.s-ptb{overflow:auto;max-height:340px;background:var(--surface);color:var(--ink);font-size:12.5px}
.s-ptb table{border-collapse:collapse;width:100%}.s-ptb td,.s-ptb th{border-bottom:.5px solid var(--rule);padding:5px 8px;text-align:start;vertical-align:top}
figure.x-figflash{outline:3px solid var(--accent);outline-offset:6px;border-radius:12px;transition:outline-color 1.5s ease}

/* v4: graphics always show a small picture on the left */
.s-th{flex:0 0 auto;width:66px;height:40px;margin-inline-start:auto;border-radius:8px;border:.5px solid var(--rule);background:#fff;overflow:hidden;display:grid;place-items:center;pointer-events:none}
.s-th img{display:block;width:100%;height:100%;object-fit:contain}
.s-tht{place-items:start;background:var(--surface)}
.s-thtb{display:block;width:300%;transform:scale(.3333);transform-origin:top right;font-size:12px;color:var(--ink)}
.s-thtb table{border-collapse:collapse;width:100%}.s-thtb td,.s-thtb th{border-bottom:.5px solid var(--rule);padding:4px 6px;text-align:start;vertical-align:top}
.s-best .s-thb{width:33%;height:auto;min-height:96px;max-height:150px;align-self:stretch}
.s-best:has(.s-thb) .s-go{display:none}

@media (max-width:640px){.s-th{width:64px;height:42px}.s-best .s-thb{width:33%;min-height:80px;max-height:110px;align-self:center;height:90px}
.s-fig:has(.s-th){display:grid;grid-template-columns:auto minmax(0,1fr) auto;column-gap:10px;align-items:center}
.s-fig:has(.s-th) .s-fi{grid-row:1/3}.s-fig:has(.s-th) b{grid-column:2;max-width:none}.s-fig:has(.s-th) small{grid-column:2;padding:0}
.s-fig:has(.s-th) .s-th{grid-column:3;grid-row:1/3}}

/* v5: context (course · summary › topic) is always present and always quieter than the title */
.s-line small.s-ctx{font-size:12px;opacity:.85}
.s-con .s-def{flex:1 1 0}
.s-con small.s-ctx{flex:0 1 auto;max-width:30%;opacity:.7;font-size:11.5px}
.s-txt small b{color:var(--ink);opacity:.8}
@media (max-width:640px){.s-con small.s-ctx{flex:1 0 100%;max-width:none;padding:0}}

/* v6: context sits at the far left of the row (topics, summaries, concepts); in graphics it goes under the title */
.s-line small.s-ctx{flex:0 1 auto;margin-inline-start:auto;text-align:end;max-width:45%;padding-inline-start:12px}
.s-con small.s-ctx{max-width:30%}
.s-fig .s-ft{display:flex;flex-direction:column;gap:2px;flex:1 1 auto;min-width:0}
.s-fig .s-ft b{max-width:none}
.s-fig .s-ft small.s-ctx{margin:0;text-align:start;max-width:none;padding:0;flex:none}
.s-fig{padding-top:9px;padding-bottom:9px}
.s-fig .s-th{width:104px;height:64px}
@media (max-width:640px){.s-line small.s-ctx{margin-inline-start:0;text-align:start;max-width:none;padding-inline-start:26px}
.s-con small.s-ctx{padding:0}
.s-fig{flex-wrap:nowrap}.s-fig .s-ft small.s-ctx{padding:0;flex:none}.s-fig .s-th{width:84px;height:54px}}
"""

SITE_CSS = SHARED_CSS + r"""
/* ---------- site pages only ---------- */
body.x-site{--pw:1600px}
body.x-site .wrap{padding-inline:clamp(16px,3.2vw,44px)}
@media (prefers-reduced-motion:no-preference){body.x-site main.wrap{animation:x-in .38s cubic-bezier(.2,.8,.2,1) both}}
@keyframes x-in{from{opacity:0;transform:translateY(8px)}}
.topbar .where a{color:var(--muted);text-decoration:none}.topbar .where a:hover{color:var(--accent)}
a.tool{color:var(--ink);text-decoration:none}
body.x-site .hero{max-width:none}
.x-h2{display:flex;align-items:baseline;gap:10px;font:600 13px/1.3 var(--body);letter-spacing:.04em;color:var(--muted);margin:38px 0 12px}
.x-h2 .x-c{font-weight:400}
.pane > .x-h2:first-child,.x-main > .x-h2:first-child{margin-top:6px}
.x-n,.x-end,.x-pct,.count,.meta{font-variant-numeric:tabular-nums}
.x-n{flex:0 0 auto;min-width:34px;height:34px;padding:0 7px;border-radius:11px;background:var(--accent-soft);color:var(--accent);font-weight:600;font-size:13px;display:grid;place-items:center}
.x-n.off{background:transparent;border:1.5px dashed var(--rule);color:var(--muted)}
.x-row.off{color:var(--muted)}
.x-sub{padding-inline-start:66px;background:color-mix(in srgb,var(--ext) 4%,var(--surface))}
.x-sub.x-pr{background:color-mix(in srgb,var(--warn) 5%,var(--surface))}
.x-st{display:inline-flex;gap:6px;align-items:center;flex:0 0 auto}
.x-st:empty{display:none}
.x-prog{font-size:11.5px;font-weight:600;color:var(--ok);border-radius:999px;padding:2px 9px;background:linear-gradient(to left,color-mix(in srgb,var(--ok) 22%,var(--surface)) calc(var(--p)*1%),color-mix(in srgb,var(--ok) 7%,var(--surface)) 0);font-variant-numeric:tabular-nums}
.x-new{font-size:11px;font-weight:600;color:var(--surface);background:var(--accent);border-radius:999px;padding:2px 9px}
.x-bar{display:block;height:7px;border-radius:99px;background:var(--accent-soft);overflow:hidden}
.x-bar::after{content:"";display:block;height:100%;width:calc(var(--p,0)*1%);background:var(--accent);border-radius:99px;transition:width .6s cubic-bezier(.2,.8,.2,1)}
.x-bar-t{font-size:12px;color:var(--muted);font-variant-numeric:tabular-nums;min-height:1em}
.x-btn{display:inline-flex;align-items:center;gap:6px;background:var(--accent);color:var(--surface);border:0;border-radius:11px;padding:8px 16px;font:500 13.5px var(--body);text-decoration:none;cursor:pointer}
.x-btn:hover{filter:brightness(1.08)}
.x-btn.ghost{background:var(--accent-soft);color:var(--accent)}
.gist .x-open{display:flex;flex-wrap:wrap;align-items:center;justify-content:space-between;gap:12px;margin-top:12px;font-size:12.5px;font-weight:400;color:var(--muted)}
/* tiles */
.x-tile{position:relative;display:flex;flex-direction:column;gap:10px;background:var(--surface);border:1px solid var(--rule);border-radius:22px;box-shadow:var(--shadow);padding:20px 22px;color:var(--ink);text-decoration:none;min-width:0;transition:transform .2s cubic-bezier(.2,.8,.2,1),border-color .2s,box-shadow .2s}
a.x-tile:hover,.x-tile.lift:hover{transform:translateY(-3px);border-color:color-mix(in srgb,var(--accent) 45%,var(--rule));box-shadow:0 2px 4px rgba(38,35,56,.05),0 14px 34px rgba(38,35,56,.10)}
.x-tile::before{content:"";position:absolute;inset:0 0 auto 0;height:4px;border-radius:22px 22px 0 0;background:var(--accent);opacity:.85}
.x-tile.plain::before{display:none}
.x-kick{font-size:12px;font-weight:600;letter-spacing:.03em;color:var(--muted);display:flex;justify-content:space-between;align-items:center;gap:10px}
.x-kick .x-dot{width:8px;height:8px;border-radius:50%;background:var(--accent);display:inline-block;margin-inline-end:6px}
.x-name{font:400 24px/1.2 var(--display);margin:0}
.x-tile .tgist{margin:0;color:var(--muted);font-size:14px}
.x-foot{display:flex;justify-content:space-between;align-items:center;gap:10px;font-size:13px;color:var(--muted);margin-top:auto}
.x-foot b{color:var(--accent);font-weight:500}
.x-bento{display:grid;gap:18px;grid-template-columns:repeat(4,minmax(0,1fr));grid-auto-flow:dense}
.x-big{grid-column:span 2;grid-row:span 2;padding:28px 30px;background:radial-gradient(120% 90% at 100% 0%,var(--accent-soft) 0%,var(--surface) 62%)}
.x-big .x-name{font-size:clamp(30px,3vw,42px)}
.x-big .chips{margin:4px 0 0}
.x-wide{grid-column:span 2}
.x-full{grid-column:1/-1}
.x-tile .x-rows{box-shadow:none;border-radius:14px;margin:0 -8px}
.x-tile.x-list{padding:18px 14px 10px}
.x-tile.x-list > .x-kick{padding:0 8px}
.x-tile.x-list .x-rows{border:0;margin:0}
.x-tile.x-list .x-row{padding:10px 8px;border-radius:12px;border-top:0}
.x-cont b{font-size:17px;font-weight:500;line-height:1.4}
.x-cont .x-where{font-size:13px;color:var(--muted)}
.x-big-n{font:400 44px/1 var(--display);color:var(--accent)}
.x-dl{display:flex;flex-direction:column;gap:2px}
.x-dl .x-row{align-items:flex-start}
.x-days{flex:0 0 auto;min-width:46px;text-align:center;border-radius:12px;background:var(--accent-soft);color:var(--accent);padding:5px 6px;font-size:11px;line-height:1.2}
.x-days b{display:block;font-size:18px;font-weight:600;font-variant-numeric:tabular-nums}
.x-days.soon{background:color-mix(in srgb,var(--warn) 16%,var(--surface));color:var(--warn)}
/* home sections */
.x-sec{display:flex;align-items:baseline;flex-wrap:wrap;gap:10px;font:400 20px/1.25 var(--display);color:var(--ink);margin:18px 0 10px;padding-bottom:6px;border-bottom:1px solid var(--rule)}
.x-sec .x-c{font:600 12px var(--body);color:var(--muted);background:var(--rule);border-radius:99px;padding:2px 9px}
.x-sec small{font:400 12.5px var(--body);color:var(--muted);margin-inline-start:auto}
.x-agent{display:inline-flex;align-items:center;gap:6px;font:500 12px var(--body);color:var(--muted);border:1px solid var(--rule);border-radius:99px;padding:2px 10px;align-self:center}
.x-agent i{width:7px;height:7px;border-radius:50%;background:#34c759;flex:none}.x-agent.y i{background:#ff9f0a}.x-agent.r i{background:#ff3b30}
.x-me{display:grid;grid-template-columns:repeat(var(--n,3),minmax(0,1fr));background:color-mix(in srgb,var(--ink) 3%,var(--surface));border:1px dashed var(--rule);border-radius:20px}
.x-me.n2{--n:2}.x-me.n1{--n:1}
.x-me-c{display:flex;flex-direction:column;gap:5px;padding:12px 18px;min-width:0;color:var(--ink);text-decoration:none}
.x-me-c + .x-me-c{border-inline-start:1px dashed var(--rule)}
.x-me-c.x-list{padding:14px 12px 8px}
.x-me-c.x-list > .x-kick{padding:0 8px}
.x-me-c .x-rows{border:0;box-shadow:none;background:transparent;margin:0}
.x-me-c .x-row{padding:6px 8px;border-radius:12px;border-top:0}
.x-me-c .x-big-n{font-size:28px}
.x-cont .x-btn{align-self:flex-start}
a.x-cont:hover .x-btn{filter:brightness(1.08)}
.x-courses{display:grid;gap:18px;grid-template-columns:repeat(auto-fill,minmax(300px,1fr))}
.x-courses .x-kick .x-pill{font-size:11px}
.x-recent{display:grid;grid-template-columns:repeat(auto-fit,minmax(300px,1fr))}
.x-recent .x-row{border-top:0;padding:10px 16px}
.x-recent .x-row + .x-row{border-inline-start:1px solid var(--rule)}
.x-courses .x-tile{padding:14px 18px;gap:6px}
.x-courses .x-name{font-size:19px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
body.x-homepage .hero{padding:6px 0 0;align-items:center}
body.x-homepage .hero .course{margin-bottom:2px}
body.x-homepage .hero .title{font-size:clamp(28px,2.8vw,36px)}
body.x-homepage .x-foot-site{padding:20px 0 8px}
/* home hero */
.x-home-hero{display:grid;grid-template-columns:minmax(0,1fr) minmax(300px,520px);gap:24px;align-items:end;padding-bottom:8px}
.x-home-hero .title{margin-bottom:6px}
/* course page */
.x-cols{display:grid;grid-template-columns:minmax(0,1fr) 340px;gap:24px;align-items:start}
.x-side{display:flex;flex-direction:column;gap:16px;position:sticky;top:68px}
.x-side .x-tile{padding:18px 20px}
.x-side .chips{margin:0}
.x-filter{display:flex;flex-wrap:wrap;gap:8px;align-items:center;margin:0 0 12px}
.x-filter button{font:500 13px var(--body);color:var(--muted);background:var(--surface);border:1px solid var(--rule);border-radius:999px;padding:5px 13px;cursor:pointer}
.x-filter button[aria-pressed="true"]{background:var(--accent);border-color:var(--accent);color:var(--surface)}
.x-filter .x-search{width:auto;flex:1;min-width:180px;box-shadow:none;padding:0 12px;border-radius:999px}
.x-filter .x-search input{padding:6px 0;font-size:14px}
/* glossary */
.x-gloss{display:grid;grid-template-columns:repeat(auto-fill,minmax(260px,1fr));gap:12px}
.x-term{display:flex;flex-direction:column;gap:4px;background:var(--surface);border:1px solid var(--rule);border-radius:16px;padding:14px 16px;color:var(--ink);text-decoration:none;transition:border-color .15s,transform .15s}
.x-term:hover{border-color:var(--accent);transform:translateY(-2px)}
.x-term[hidden]{display:none}
.x-term b{font-weight:600;font-size:15.5px}
.x-term i{font-style:normal;font-size:12px;color:var(--muted);direction:ltr;text-align:end}
.x-term span{font-size:13.5px;line-height:1.6;color:var(--ink);opacity:.86}
.x-term small{font-size:11.5px;color:var(--accent);margin-top:auto;padding-top:4px}
/* flashcards */
.x-deck .x-ov-box{width:min(560px,100%);padding:20px;gap:14px;align-items:stretch;overflow:visible}
.x-fc{perspective:1200px;cursor:pointer;min-height:260px;outline:0}
.x-fc-in{position:relative;min-height:260px;transition:transform .5s cubic-bezier(.2,.8,.2,1);transform-style:preserve-3d}
.x-fc.flip .x-fc-in{transform:rotateY(180deg)}
.x-fc-f,.x-fc-b{position:absolute;inset:0;display:flex;flex-direction:column;align-items:center;justify-content:center;gap:10px;text-align:center;padding:26px;border-radius:18px;border:1px solid var(--rule);background:radial-gradient(110% 90% at 50% 0%,var(--accent-soft),var(--surface) 70%);-webkit-backface-visibility:hidden;backface-visibility:hidden}
.x-fc-b{transform:rotateY(180deg);background:var(--surface)}
.x-fc-f b{font:400 30px/1.25 var(--display);color:var(--ink)}
.x-fc-f i{font-style:normal;color:var(--muted);font-size:14px}
.x-fc-b p{font-size:16.5px;line-height:1.7;margin:0}
.x-fc small{color:var(--muted);font-size:12px}
.x-fc-bar{display:flex;align-items:center;justify-content:space-between;gap:10px}
.x-fc-bar .x-btn{min-width:120px;justify-content:center}
.x-fc-n{font-size:13px;color:var(--muted);font-variant-numeric:tabular-nums}
.x-fc-x{position:absolute;top:10px;inset-inline-end:10px;background:var(--surface);border:1px solid var(--rule);border-radius:50%;width:34px;height:34px;cursor:pointer;color:var(--ink);z-index:2}
.x-fc-done{text-align:center;padding:30px 10px}
.x-fc-done b{display:block;font:400 28px var(--display);margin-bottom:8px}
/* bottom bar on phones */
.x-dock{display:none}
.x-foot-site{color:var(--muted);font-size:11.5px;text-align:center;padding:44px 0 12px}
@media (max-width:1100px){.x-me{grid-template-columns:1fr}.x-me-c + .x-me-c{border-inline-start:0;border-top:1px dashed var(--rule)}.x-bento{grid-template-columns:repeat(2,minmax(0,1fr))}.x-cols{grid-template-columns:1fr}.x-side{position:static}.x-home-hero{grid-template-columns:1fr}}
@media (max-width:640px){
 .x-recent{grid-template-columns:1fr}.x-recent .x-row + .x-row{border-inline-start:0;border-top:1px solid var(--rule)}.x-sec{font-size:19px;margin-top:30px}
 .x-bento{grid-template-columns:1fr;gap:14px}.x-big,.x-wide{grid-column:auto;grid-row:auto}.x-big{padding:22px}
 .x-sub{padding-inline-start:18px}.x-row .x-end{display:none}.x-name{font-size:21px}
 body.x-site{padding-bottom:calc(74px + env(safe-area-inset-bottom))}
 .x-dock{display:grid;grid-template-columns:repeat(4,1fr);position:fixed;z-index:80;inset:auto 10px calc(10px + env(safe-area-inset-bottom)) 10px;background:color-mix(in srgb,var(--surface) 82%,transparent);-webkit-backdrop-filter:blur(16px) saturate(1.4);backdrop-filter:blur(16px) saturate(1.4);border:1px solid var(--rule);border-radius:20px;box-shadow:0 10px 30px rgba(20,16,40,.16);padding:6px}
 .x-dock a{display:flex;flex-direction:column;align-items:center;gap:2px;padding:6px 0;border-radius:14px;color:var(--muted);text-decoration:none;font-size:11px;font-weight:500}
 .x-dock a.on{color:var(--accent);background:var(--accent-soft)}
 .x-dock svg{width:22px;height:22px}
}
@media print{.x-dock,.x-filter,.x-side{display:none!important}}
"""

ICON_SEARCH = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true"><circle cx="11" cy="11" r="7"/><path d="M20 20l-4-4"/></svg>'
ICON_MOON = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M21 12.8A9 9 0 1 1 11.2 3a7 7 0 0 0 9.8 9.8z"/></svg>'
ICON_PREV = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M9 6l6 6-6 6"/></svg>'
ICON_NEXT = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M15 6l-6 6 6 6"/></svg>'
ICON_HOME = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M3 11l9-7 9 7"/><path d="M5 10v10h14V10"/></svg>'
ICON_BOOK = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M4 5a2 2 0 0 1 2-2h13v16H6a2 2 0 0 0-2 2z"/><path d="M4 21V5"/><path d="M9 8h6"/></svg>'
ICON_CARDS = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><rect x="3" y="6" width="14" height="14" rx="2"/><path d="M7 3h12a2 2 0 0 1 2 2v12"/></svg>'
ICON_LIB = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M4 4h4v16H4zM10 4h4v16h-4z"/><path d="M16.5 4.5l3.8 1-3.9 14.5-3.8-1"/></svg>'

HEAD_EXTRA = """<meta name="robots" content="noindex, nofollow">
<meta name="theme-color" content="#5A3EA6">
<link rel="manifest" href="{root}manifest.webmanifest">
<link rel="apple-touch-icon" href="{root}apple-touch-icon.png">
<meta name="apple-mobile-web-app-capable" content="yes">
<meta name="apple-mobile-web-app-title" content="סיכומים">"""

SW_REGISTER = """<script>if('serviceWorker' in navigator){addEventListener('load',function(){navigator.serviceWorker.register('{root}sw.js').catch(function(){});});}</script>"""

AUTO_THEME_JS = """<script>
(function(){var r=document.documentElement;try{var t=localStorage.getItem('sum-theme'),at=+localStorage.getItem('sum-theme-at')||0;
if(t&&Date.now()-at>432e5){localStorage.removeItem('sum-theme');r.removeAttribute('data-theme');t=null;}
if(!t){var h=new Date().getHours();if(h>=20||h<7)r.dataset.theme='dark';}}catch(e){}})();
</script>"""

THEME_JS = """<script>
document.documentElement.classList.add('js');
try{var t=localStorage.getItem('sum-theme');if(t)document.documentElement.dataset.theme=t;}catch(e){}
function toggleTheme(){var r=document.documentElement;var d=r.dataset.theme?r.dataset.theme==='dark':matchMedia('(prefers-color-scheme: dark)').matches;r.dataset.theme=d?'light':'dark';try{localStorage.setItem('sum-theme',r.dataset.theme);}catch(e){}}
</script>"""

# All site behaviour in one file, loaded by the site pages and by the summary copies.
SITE_JS = r"""/* site behaviour: search overlay, progress, continue reading, what's new, filters, flashcards, dock */
(function(){'use strict';
var me=document.currentScript,ROOT=me.dataset.root||'',PAGE=me.dataset.page||'site';
var BASE=new URL(ROOT||'./',location.href).pathname;
function $(s,r){return (r||document).querySelector(s);}
function $$(s,r){return [].slice.call((r||document).querySelectorAll(s));}
function dec(p){try{return decodeURIComponent(p);}catch(e){return p;}}
function get(k){try{return JSON.parse(localStorage.getItem(k)||'null');}catch(e){return null;}}
function put(k,v){try{localStorage.setItem(k,JSON.stringify(v));}catch(e){}}
function esc(s){return String(s==null?'':s).replace(/[&<>"]/g,function(c){return {'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c];});}
function norm(s){return (s||'').toLowerCase().replace(/[֑-ׇ]/g,'').replace(/[׳״'"`]/g,'').replace(/\s+/g,' ').trim();}
function today(){var d=new Date();return d.getFullYear()+'-'+('0'+(d.getMonth()+1)).slice(-2)+'-'+('0'+d.getDate()).slice(-2);}
function rel(pathname){var p=dec(pathname),b=dec(BASE);return p.indexOf(b)===0?p.slice(b.length):p.replace(/^\//,'');}
function href(u){return ROOT+dec(u.split('#')[0]).split('/').map(encodeURIComponent).join('/')+(u.indexOf('#')>=0?'#'+u.split('#')[1]:'');}

/* ---- what the summaries saved in this browser */
var learned={},pos={};
try{for(var i=0;i<localStorage.length;i++){var k=localStorage.key(i);
  if(k.indexOf('sum:')===0){var v=get(k)||{};learned[rel(k.slice(4))]=v.learned||{};}
  else if(k.indexOf('sum-pos:')===0){pos[rel(k.slice(8))]=get(k);}}}catch(e){}
var visits=get('x-visits')||{},first=get('x-first');
if(!first){first=today();put('x-first',first);}
if(PAGE==='summary'){var here=dec(me.dataset.u);
  visits[here]={d:today(),t:Date.now(),title:me.dataset.title,course:me.dataset.course,cu:me.dataset.cu};put('x-visits',visits);}
function nLearned(u){var m=learned[dec(u)]||{},n=0;for(var k in m)if(m[k])n++;return n;}
function isNew(u,upd){var v=visits[dec(u)];if(!upd)return '';if(v)return upd>v.d?'עודכן':'';return upd>first?'חדש':'';}
var last=null;for(var u in visits){if(!last||visits[u].t>visits[last].t)last=u;}

/* ---- one search for everything (Spotlight): / or Ctrl/⌘K from any page.
   Matching is by words: a word may carry Hebrew prefixes (ה ו ב ל מ ש כ), hyphens count as spaces,
   and when nothing is found it tries spelling without י/ו, then suggests the nearest known word. */
var ov=null,data=null,ftxt=null,FT={},vocab=null,sel=0,scope='all',kind='all',tok=0,IT=[],CURIT=[],WIDE=matchMedia('(min-width:900px)');
var CUR=PAGE==='summary'?dec(me.dataset.u):'',CURC=me.dataset.course||'';
var HY=/[\-־‑–]/g,PRE='[והבלמשכ]';
var IC={practice:'<path d="m8 8-4 4 4 4M16 8l4 4-4 4M13.5 5l-3 14"/>',sum:'<path d="M14 3H7a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2V8z"/><path d="M14 3v5h5M9 13h6M9 17h6"/>',
  concept:'<path d="M4 4h8l8 8-8 8-8-8z"/><circle cx="8.5" cy="8.5" r="1.4"/>',topic:'<path d="M5 9h14M5 15h14M10 3 8 21M16 3l-2 18"/>',
  text:'<path d="M4 6h16M4 12h16M4 18h10"/>',fig:'<rect x="3" y="4" width="18" height="16" rx="2"/><circle cx="9" cy="10" r="1.8"/><path d="m21 16-5-5-9 9"/>',
  'f-image':'<rect x="3" y="4" width="18" height="16" rx="2"/><circle cx="9" cy="10" r="1.8"/><path d="m21 16-5-5-9 9"/>',
  'f-diagram':'<rect x="3" y="3" width="7" height="6" rx="1.5"/><rect x="14" y="15" width="7" height="6" rx="1.5"/><path d="M6.5 9v3.5h11V15"/>','f-chart':'<path d="M4 20V4M4 20h16"/><path d="M8 16v-4M12 16V8M16 16v-6"/>','f-table':'<rect x="3" y="4" width="18" height="16" rx="2"/><path d="M3 10h18M3 15h18M10 4v16"/>'};
function svg(k){return '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">'+(IC[k]||IC.topic)+'</svg>';}
function nm(s){var n='',m=[];for(var i=0;i<s.length;i++){var ch=s[i].toLowerCase();ch=FIN[ch]||ch;if(/[֑-ׇ׳״'"`]/.test(ch))continue;if(!/[0-9a-zא-ת\u00c0-\u024f]/.test(ch)){if(!n||n.slice(-1)===' ')continue;ch=' ';}n+=ch;m.push(i);}return {n:n,m:m};}
var FIN={'ך':'כ','ם':'מ','ן':'נ','ף':'פ','ץ':'צ'};
function fin(s){return s.replace(/[ךםןףץ]/g,function(c){return FIN[c];});}
function sn(s){return fin(norm(String(s||''))).replace(/[^0-9a-zא-ת\u00c0-\u024f]+/g,' ').trim();}
function ix(s){var j=(String(s||'').match(/\S+[\-־‑]\S+/g)||[]).map(function(x){return sn(x.replace(HY,''));}).join(' ');return ' '+sn(s)+(j?' '+j:'')+' ';}
function loose(s){return s.replace(/[יו]/g,'');}
function load(){if(data)return Promise.resolve(data);return fetch(ROOT+'search.json').then(function(r){return r.json();}).then(function(d){data=d;
  d.forEach(function(e){e.T=ix(e.t);e.B=ix((e.x||'')+' '+(e.e||'')+(e.g==='fig'?' '+e.l+' גרפיקה':''));e.tn=sn(e.t);});return d;});}
function loadText(){if(ftxt)return Promise.resolve(ftxt);return fetch(ROOT+'search-text.json').then(function(r){return r.json();}).then(function(d){
  d.forEach(function(e){e.T=ix(e[1]);e.B=ix(e[4]);FT[e[0]]=e;});ftxt=d;return d;});}
function base(u){return dec(u).split('#')[0];}
function inScope(u,c){return scope==='all'||(scope==='here'?base(u)===CUR:c===scope);}
function reEsc(s){return s.replace(/[.*+?^${}()|[\]\\]/g,'\\$&');}
/* one query word -> the stems to look for (the word, and the word without its prefixes) */
function stems(w){var out=[w],h=/[א-ת]/.test(w)&&w.length>=5;for(var i=0;h&&i<3&&PRE.indexOf(w[i])>=0&&w.length-i-1>=4;i++)out.push(w.slice(i+1));return out;}
function parse(q,lz,pre){var Q=sn(q).split(' ').filter(Boolean).map(function(w){if(lz)w=loose(w)||w;var st=stems(w),a='(?:'+st.map(reEsc).join('|')+')',p=' '+PRE+(w.length<=3?'?':'{0,3}');
  return {w:w,st:st[st.length-1],whole:new RegExp(p+a+'(?= )'),start:new RegExp(p+a),short:w.length<=3&&!pre};});
  /* several words: the exact phrase, so a text that has it word for word comes first */
  if(Q.length>1)Q.ph=new RegExp('(^| )'+PRE+'{0,3}'+reEsc(Q.map(function(x){return x.w;}).join(' ')));return Q;}
function L(e,k,lz){if(!lz)return e[k];var kk=k+'l';return e[kk]||(e[kk]=loose(e[k]));}
function scoreT(e,Q,qn,lz){var s=0,T=L(e,'T',lz),B=L(e,'B',lz);
  for(var i=0;i<Q.length;i++){var q=Q[i];if(q.whole.test(T))s+=30;else if(!q.short&&q.start.test(T))s+=16;else if(q.whole.test(B)||(!q.short&&q.start.test(B)))s+=3;else return -1;}
  if(e.tn===qn)s+=80;else if(e.tn.indexOf(qn)===0)s+=25;
  if(s>=16)s+=({course:8,sum:6,concept:5,fig:3,topic:2}[e.g]||0);if(CUR&&base(e.u)===CUR)s+=3;return s;}
function scoreX(e,Q,lz){var s=0,T=L(e,'T',lz),B=L(e,'B',lz);
  for(var i=0;i<Q.length;i++){var q=Q[i];if(q.whole.test(T))s+=6;else if(q.whole.test(B))s+=3;else if(!q.short&&(q.start.test(T)||q.start.test(B)))s+=1;else return -1;}
  if(Q.ph&&(Q.ph.test(T)||Q.ph.test(B)))s+=20;
  if(CUR&&base(e[0])===CUR)s+=2;return s;}
/* marks every query word in a text (first place each appears) */
function marks(text,Q,max){var o=nm(text),rs=[],ph=Q&&Q.ph&&Q.ph.exec(o.n);(ph?[0]:Q||[]).forEach(function(q){var r=ph||new RegExp('(^| )'+PRE+'{0,3}'+reEsc(q.st)).exec(o.n);
  if(r){var i=r.index+r[1].length,n=r[0].length-r[1].length;rs.push([o.m[i],o.m[i+n-1]+1]);}});
  rs.sort(function(a,b){return a[0]-b[0];});var st=0,en=text.length;
  if(max&&text.length>max){st=rs.length?Math.max(0,rs[0][0]-60):0;en=Math.min(text.length,st+max);}
  var out='',at=st;rs.forEach(function(r){if(r[0]<at||r[1]>en)return;out+=esc(text.slice(at,r[0]))+'<mark class="x-hl">'+esc(text.slice(r[0],r[1]))+'</mark>';at=r[1];});
  return (st?'…':'')+out+esc(text.slice(at,en))+(en<text.length?'…':'');}
function thumb(e,big){var c='s-th'+(big?' s-thb':'');
  if(e.m)return '<span class="'+c+'"><img src="'+ROOT+e.m+'" loading="lazy" alt="" onerror="this.parentNode.remove()"></span>';
  if(e.h)return '<span class="'+c+' s-tht"><span class="s-thtb">'+e.h.replace(/<\/?a\b[^>]*>/g,'').replace(/\sid="[^"]*"/g,'')+'</span></span>';
  return '';}
function shortC(c){var w=(c||'').split(/[,:]/)[0].trim().split(/\s+/);return (w.length>3?w.slice(0,2):w).join(' ');}
function ctx(e,where){var p=[shortC(e.c)];if(where&&where!==e.t)p.push(where);return '<small class="s-ctx">'+esc(p.join(' · '))+'</small>';}
function A(u,cls,q,inner,it){var i=it?IT.push(it)-1:-1;return '<a class="s-it '+cls+'" href="'+href(u)+'"'+(q?' data-q="'+esc(q)+'"':'')+(i>=0?' data-i="'+i+'"':'')+'>'+inner+'</a>';}
function tagOf(e){return e.k==='combined'&&e.t.indexOf(e.l)===0?'':e.l;}
var ROW={
  course:function(e,Q){return A(e.u,'s-chip','',(e.i?e.i+' ':'')+marks(e.t,Q),{e:e,Q:Q});},
  sum:function(e,Q,q){var tg=tagOf(e);return A(e.u,'s-line',q,(tg?'<span class="s-tag">'+esc(tg)+'</span>':'')+'<b>'+marks(e.t,Q)+'</b>'+ctx(e),{e:e,Q:Q});},
  topic:function(e,Q,q){return A(e.u,'s-line',q,'<span class="s-hash">#</span><b>'+marks(e.t,Q)+'</b>'+ctx(e,e.s),{e:e,Q:Q});},
  fig:function(e,Q,q){return A(e.u,'s-line s-fig',q,'<span class="s-fi">'+svg('f-'+e.f)+'</span><span class="s-ft"><b>'+marks(e.t,Q)+'</b>'+ctx(e,e.s)+'</span>'+thumb(e),{e:e,Q:Q});},
  concept:function(e,Q,q){return A(e.u,'s-line s-con',q,'<b>'+marks(e.t,Q)+'</b>'+(e.e?'<span class="s-en">'+esc(e.e)+'</span>':'')+'<span class="s-def">'+esc(e.x||'')+'</span>'+ctx(e,e.s),{e:e,Q:Q});},
  text:function(g,Q,q){var e=g.hits[0].e,n=g.hits.length;return A(e[0],'s-txt',q,'<small><b>'+esc(e[2])+'</b> · '+esc(shortC(e[3]))+(n>1?' · '+n+' מופעים':e[1]&&e[1]!==e[2]?' › '+esc(e[1]):'')+'</small><span class="s-snip">'+marks(e[4],Q,200)+'</span>',{tg:g,Q:Q});}};
function best(e,Q,q){var k=e.g==='course'?'':e.g,ctx=[e.s,e.c].filter(Boolean).join(' · '),sub=e.g==='course'?(e.x?'מרצה: '+e.x:''):(e.x||'');
  return A(e.u,'s-best',q,'<span class="s-ic">'+(e.g==='course'?(e.i||svg('sum')):svg(k))+'</span><span class="s-body"><span class="s-kind">'+esc(e.l)+(ctx&&e.g!=='course'?' · '+esc(ctx):'')+'</span><b>'+marks(e.t,Q)+(e.e?' <span class="s-en">'+esc(e.e)+'</span>':'')+'</b>'+(sub?'<span class="s-snip">'+esc(sub)+'</span>':'')+'</span><span class="s-go">Enter</span>'+(e.g==='fig'?thumb(e,1):''),{e:e,Q:Q});}
function group(id,title,rows,max){if(!rows.length)return '';var more=rows.length>max;
  return '<div class="s-grp" data-grp="'+id+'"><div class="s-sec"><span>'+title+'</span><em>'+rows.length+'</em>'+(more?'<button type="button" class="s-more">הצגת כל '+rows.length+'</button>':'')+'</div>'+
    (id==='course'?'<div class="s-chips">'+rows.join('')+'</div>':rows.map(function(r,i){return i<max?r:r.replace('class="s-it ','class="s-it s-hide ');}).join(''))+'</div>';}
function chips(cnt){var box=$('.x-scope',ov);if(!data)return;var cs=[];data.forEach(function(e){if(e.k==='course'&&cs.indexOf(e.c)<0)cs.push(e.c);});
  var opts=[['all','הכול']];if(CUR)opts.push(['here','בסיכום הזה']);cs.forEach(function(c){opts.push([c,c]);});
  var K=[['all','הכול'],['concept','מושגים'],['topic','נושאים'],['fig','גרפיקות'],['sum','סיכומים'],['text','בטקסט']],tot=0;if(cnt)for(var c in cnt)tot+=cnt[c];
  var types=cnt&&tot?K.filter(function(k){return k[0]==='all'||cnt[k[0]]||kind===k[0];}).map(function(k){return '<button type="button" class="s-k" data-k="'+k[0]+'" aria-pressed="'+(k[0]===kind)+'">'+k[1]+(k[0]!=='all'?' <em>'+(cnt[k[0]]||0)+'</em>':'')+'</button>';}).join('')+'<span class="s-div" aria-hidden="true"></span>':'';
  box.innerHTML=types+opts.map(function(o){return '<button type="button" data-s="'+esc(o[0])+'" aria-pressed="'+(o[0]===scope)+'">'+(o[0]==='all'&&types?'כל האתר':esc(o[1]))+'</button>';}).join('');}
/* nearest known word, for "did you mean" (and Hebrew typed with an English keyboard) */
var KB={q:'/',w:"'",e:'ק',r:'ר',t:'א',y:'ט',u:'ו',i:'ן',o:'ם',p:'פ',a:'ש',s:'ד',d:'ג',f:'כ',g:'ע',h:'י',j:'ח',k:'ל',l:'ך',';':'ף',z:'ז',x:'ס',c:'ב',v:'ה',b:'נ',n:'מ',m:'צ',',':'ת','.':'ץ'};
function lev(a,b,cap){if(Math.abs(a.length-b.length)>cap)return cap+1;var p=[],i,j;for(j=0;j<=b.length;j++)p[j]=j;
  for(i=1;i<=a.length;i++){var c=[i],lo=i;for(j=1;j<=b.length;j++){c[j]=Math.min(p[j]+1,c[j-1]+1,p[j-1]+(a[i-1]===b[j-1]?0:1));if(c[j]<lo)lo=c[j];}if(lo>cap)return cap+1;p=c;}return p[b.length];}
function guess(q){if(!vocab){vocab={};data.forEach(function(e){(e.T+e.B).split(' ').forEach(function(w){if(w.length>2)vocab[w]=(vocab[w]||0)+1;});});}
  var ws=sn(q).split(' ').filter(Boolean),changed=false;
  if(/^[a-z ,.;']+$/.test(q.toLowerCase())){var h=q.toLowerCase().split('').map(function(c){return KB[c]||c;}).join('');if(scan(h))return h;}
  var keys=Object.keys(vocab);
  var fixed=ws.map(function(w){var pq=parse(w)[0];if(vocab[w]||w.length<3||keys.some(function(k){return pq.whole.test(' '+k+' ');}))return w;var cap=w.length>=6?2:1,bw=null,bd=cap+1,bn=0;
    for(var v in vocab){var d=lev(w,v,cap);if(d>cap)continue;if(d<bd||(d===bd&&vocab[v]>bn)){bd=d;bw=v;bn=vocab[v];}}if(bw){changed=true;return bw;}return w;});
  return changed?fixed.join(' '):'';}
function scan(q){var Q=parse(q),qn=sn(q);return data.some(function(e){return scoreT(e,Q,qn)>=16;});}
function search(q,lz,pre){var Q=parse(q,lz,pre),qn=sn(q),all=[];
  data.forEach(function(e){var s=scoreT(e,Q,qn,lz);if(s>=0)all.push({e:e,s:s});});
  if(!all.length&&!pre&&Q.some(function(x){return x.short;}))return search(q,lz,true);
  all.sort(function(a,b){return b.s-a.s;});return {Q:Q,all:all};}
function setRes(o){var res=$('.x-ov-res',ov);res.innerHTML=o.h;CURIT=o.it||[];res.scrollTop=0;chips(o.cnt);paint();}
function emptyState(d){IT=[];var rq=(get('x-rq')||[]).slice(0,6),rec=Object.keys(visits).sort(function(a,b){return visits[b].t-visits[a].t;}).filter(function(u){return inScope(u,visits[u].course);}).slice(0,5);
  var h=(rq.length?'<div class="s-sec"><span>חיפושים אחרונים</span></div><div class="s-chips">'+rq.map(function(x){return '<button type="button" class="s-q" data-fix="'+esc(x)+'">'+esc(x)+'</button>';}).join('')+'</div>':'')+
    group('rec','להמשיך מאיפה שעצרת',rec.map(function(u){var v=visits[u];return A(u+(pos[u]&&pos[u].id?'#'+pos[u].id:''),'s-line','','<span class="s-hash">↩</span><b>'+esc(v.title||u)+'</b><small>'+esc(v.course||'')+'</small>',{rec:u});}),5)+
    '<div class="x-empty">אפשר לחפש מושג, נושא, שם מחבר או כל מילה מתוך הטקסט.<br>אפשר לצמצם לקורס'+(CUR?' או לסיכום הזה':'')+' בכפתורי הסינון.</div>';
  return {h:h,it:IT};}
function draw(r,q,ft,lz){IT=[];var Q=r.Q,hits=r.all.filter(function(h){return inScope(h.e.u,h.e.c);}),others=r.all.length-hits.length,top=null,seen={};
  if(kind==='all'&&hits.length&&hits[0].s>=40&&(!hits[1]||hits[0].s>hits[1].s||hits[0].e.tn===sn(q)))top=hits.shift();
  if(top)seen[top.e.u]=1;
  var by={course:[],sum:[],concept:[],topic:[],fig:[]},mx={};hits.forEach(function(h){var g=by[h.e.g]?h.e.g:'topic';seen[h.e.u]=1;by[g].push(h);mx[g]=Math.max(mx[g]||0,h.s);});
  var tg=[],tOthers=0;
  if(ft){var m={};ft.forEach(function(e){var s=scoreX(e,Q,lz);if(s<0)return;if(!inScope(e[0],e[3])){tOthers++;return;}if(seen[e[0]])return;
      var b=base(e[0]);if(!m[b]){m[b]={hits:[],s:0};tg.push(m[b]);}m[b].hits.push({e:e,s:s});m[b].s=Math.max(m[b].s,s);});
    tg.forEach(function(g){g.hits.sort(function(a,b){return b.s-a.s;});});tg.sort(function(a,b){return b.s-a.s||b.hits.length-a.hits.length;});}
  var cnt={concept:by.concept.length,topic:by.topic.length,fig:by.fig.length,sum:by.sum.length,text:tg.reduce(function(n,g){return n+g.hits.length;},0)};
  if(top){var tk=by[top.e.g]?top.e.g:'topic';if(cnt[tk]!=null)cnt[tk]++;}
  var T={course:'קורסים',sum:'סיכומים',concept:'מושגים',topic:'נושאים',fig:'גרפיקות'},M={course:9,sum:4,concept:5,topic:5,fig:4};
  var order=Object.keys(by).filter(function(g){return by[g].length&&(kind==='all'||g===kind);}).sort(function(a,b){return (a==='course'?-1:b==='course'?1:0)||mx[b]-mx[a];});
  var h=(lz?'<div class="s-note">לא נמצא בדיוק "'+esc(q)+'", אלה תוצאות בכתיב דומה</div>':'')+(top?best(top.e,Q,q):'')+
    order.map(function(g){return group(g,T[g],by[g].map(function(x){return ROW[g](x.e,Q,q);}),kind==='all'?M[g]:80);}).join('');
  if(kind==='all'||kind==='text'){
    if(ft)h+=group('text','בתוך הטקסט',tg.map(function(g){return ROW.text(g,Q,q);}),kind==='all'?5:60).replace('<em>'+tg.length+'</em>','<em>'+cnt.text+' ב־'+tg.length+' סיכומים</em>');
    else if(sn(q).length>1)h+='<div class="s-sec"><span>בתוך הטקסט</span><em>…</em></div>';}
  var more=others+tOthers;if(scope!=='all'&&more&&h)h+='<button type="button" class="s-wide" data-s="all">עוד '+more+' תוצאות בשאר האתר ←</button>';
  return {h:h,it:IT,cnt:cnt,n:r.all.length+tg.length};}
function run(){var inp=$('input',ov),res=$('.x-ov-res',ov),q=inp.value.trim(),my=++tok;sel=0;
  if(!data){res.innerHTML=new Array(5).join('<div class="s-it"><span class="s-body"><div class="x-skel"></div><div class="x-skel s"></div></span></div>');}
  load().then(function(d){if(my!==tok)return;
    if(!sn(q)){kind='all';setRes(emptyState(d));return;}
    var r=search(q,false);
    var o=draw(r,q,null,false);if(!o.h)o.h='<div class="x-empty">מחפש…</div>';setRes(o);
    if(sn(q).length<2){if(!r.all.length)setRes({h:'<div class="x-empty">עוד אות או שתיים…</div>'});return;}
    loadText().then(function(ft){if(my!==tok)return;var o=draw(r,q,ft,false);
      if(!r.all.length&&o.n&&!o.h){kind='all';o=draw(r,q,ft,false);}
      if(!r.all.length&&!o.n){var r2=search(q,true);if(r2.all.length){var o2=draw(r2,q,ft,true);if(/s-best|s-line/.test(o2.h))o=o2;}}
      if(!o.n){var g=guess(q),o3=null;
        if(g){o3=draw(search(g),g,ft,false);if(o3.n)o3.h='<div class="s-note">לא נמצא "'+esc(q)+'", מוצגות תוצאות עבור <b>'+esc(g)+'</b></div>'+o3.h;else o3=null;}
        o=o3||{h:'<div class="x-empty">לא נמצא "'+esc(q)+'"'+(scope!=='all'?' כאן':'')+'.'+(g?' האם התכוונת ל־<button type="button" class="s-dym" data-fix="'+esc(g)+'">'+esc(g)+'</button>?':'')+
          (scope!=='all'?' <button type="button" class="s-dym" data-s="all">לחפש בכל האתר</button>':' אפשר לנסות מילה אחרת.')+'</div>'};}
      setRes(o);
    }).catch(function(){});
  }).catch(function(){res.innerHTML='<div class="x-empty">החיפוש זמין כשיש חיבור לרשת</div>';});}
/* the preview pane (wide screens): what the selected result says, without opening it */
function L2(u,q,inner){return '<a class="s-pvl" href="'+href(u)+'"'+(q?' data-q="'+esc(q)+'"':'')+'>'+inner+'</a>';}
function pvOn(){return WIDE.matches&&!!get('x-pv');}
function togglePv(on){put('x-pv',on?1:0);$('.x-ov-box',ov).classList.toggle('pvon',pvOn());$('.s-pvt',ov).setAttribute('aria-pressed',String(pvOn()));var b=$('.s-pvt',ov);if(b)b.setAttribute('aria-pressed',String(pvOn()));paint();}
function preview(it){var pv=$('.x-ov-pv',ov);if(!pv||!pvOn())return;if(!it){pv.innerHTML='<div class="s-pe">'+svg('text')+'<span>בחרו תוצאה כדי לראות כאן מה כתוב בה</span></div>';return;}
  var q=$('input',ov).value.trim(),Q=it.Q,h='';
  if(it.rec){var v=visits[it.rec]||{};h='<div class="s-pk">להמשיך לקרוא</div><h4>'+esc(v.title||it.rec)+'</h4><p class="s-pm">'+esc(v.course||'')+'</p>';}
  else if(it.tg){var e0=it.tg.hits[0].e;h='<div class="s-pk">בתוך הטקסט · '+it.tg.hits.length+' מופעים</div><h4>'+esc(e0[2])+'</h4><p class="s-pm">'+esc(e0[3])+'</p><div class="s-pl">'+
    it.tg.hits.slice(0,6).map(function(x){var e=x.e;return L2(e[0],q,'<b>'+esc(e[1]||e[2])+'</b><span>'+marks(e[4],Q,240)+'</span>');}).join('')+'</div>';}
  else{var e=it.e,g=e.g;
    h='<div class="s-pk">'+esc(e.l)+'</div><h4>'+(g==='course'&&e.i?e.i+' ':'')+marks(e.t,Q)+'</h4>'+(e.e?'<p class="s-pen">'+esc(e.e)+'</p>':'');
    if(g==='course'){var ss=data.filter(function(x){return x.g==='sum'&&x.c===e.c;});h+=(e.x?'<p class="s-pm">מרצה: '+esc(e.x)+'</p>':'')+'<div class="s-pl">'+ss.map(function(x){return L2(x.u,'','<b>'+esc(x.t)+'</b><span>'+esc(x.l)+'</span>');}).join('')+'</div>';}
    else if(g==='sum'){var tp=data.filter(function(x){return x.g==='topic'&&base(x.u)===base(e.u);}).slice(0,10);
      h+='<p class="s-pm">'+esc(e.c)+'</p>'+(e.x?'<p>'+marks(e.x,Q)+'</p>':'')+(tp.length?'<div class="s-pk">נושאים</div><div class="s-pl">'+tp.map(function(x){return L2(x.u,q,'<b># '+esc(x.t)+'</b>');}).join('')+'</div>':'');}
    else if(g==='fig'){h+='<p class="s-pm">'+esc([e.s,e.c].filter(Boolean).join(' · '))+'</p>'+
      (e.m?'<div class="s-pfig"><img src="'+ROOT+e.m+'" alt="'+esc(e.t)+'" loading="lazy"></div>':e.h?'<div class="s-pfig s-ptb">'+e.h+'</div>':'')+(e.x?'<p>'+marks(e.x,Q)+'</p>':'');}
    else{var f=FT[e.u];h+='<p class="s-pm">'+esc([e.s,e.c].filter(Boolean).join(' · '))+'</p>'+(e.x?'<p>'+marks(e.x,Q)+'</p>':'')+
      (g!=='concept'&&f?'<p class="s-px">'+marks(f[4].replace(f[1],'').trim(),Q,520)+'</p>':'');}
    h+=L2(e.u,q,'<span class="s-open">פתיחה ←</span>');}
  pv.innerHTML=h;pv.scrollTop=0;}
function vis(){return $$('.x-ov-res a.s-it',ov).filter(function(a){return !a.classList.contains('s-hide');});}
function paint(){var rows=vis();$$('.x-ov-res a.sel',ov).forEach(function(r){r.classList.remove('sel');});
  if(rows[sel]){rows[sel].classList.add('sel');if(sel)rows[sel].scrollIntoView({block:'nearest'});}
  preview(rows[sel]?CURIT[+rows[sel].dataset.i]:null);}
function go(a){try{if(a.dataset.q){var Q=parse(a.dataset.q);Q.sort(function(x,y){return y.st.length-x.st.length;});sessionStorage.setItem('x-q',Q[0]?Q[0].st:a.dataset.q);
    var rq=(get('x-rq')||[]).filter(function(x){return x!==a.dataset.q;});rq.unshift(a.dataset.q);put('x-rq',rq.slice(0,8));}}catch(e){}
  var same=a.pathname===location.pathname;location.href=a.href;if(same){closeSearch();setTimeout(markq,300);}}
function fitOv(){if(!ov||!window.visualViewport)return;var vv=visualViewport;
  if(ov.classList.contains('on')&&matchMedia('(max-width:640px)').matches){ov.style.top=vv.offsetTop+'px';ov.style.height=vv.height+'px';ov.style.bottom='auto';}
  else{ov.style.top=ov.style.height=ov.style.bottom='';}}
if(window.visualViewport){visualViewport.addEventListener('resize',fitOv);visualViewport.addEventListener('scroll',fitOv);}
function openSearch(text,sc){
  if(!ov){ov=document.createElement('div');ov.className='x-ov';ov.setAttribute('role','dialog');ov.setAttribute('aria-modal','true');ov.setAttribute('aria-label','חיפוש');
    var small=matchMedia('(max-width:640px)').matches;
    ov.innerHTML='<div class="x-ov-box"><label class="x-search">'+me.dataset.icon+'<input type="search" enterkeyhint="go" placeholder="'+(small?'חיפוש באתר':'חיפוש: קורס, נושא, מושג, מחבר, טקסט')+'" autocomplete="off" autocorrect="off" spellcheck="false" aria-label="חיפוש"><button type="button" class="s-pvt" aria-pressed="false" title="תצוגה מקדימה (←)">'+svg('text')+'<span>תצוגה מקדימה</span></button><kbd>Esc</kbd><button type="button" class="x-ov-x">סגירה</button></label><div class="x-scope" role="toolbar" aria-label="היכן לחפש"></div><div class="x-ov-main"><div class="x-ov-res"></div><div class="x-ov-pv" aria-live="polite"></div></div><div class="x-ov-tip"><span><kbd>↑</kbd><kbd>↓</kbd> בחירה</span><span><kbd>Enter</kbd> פתיחה</span><span><kbd>Tab</kbd> היכן לחפש</span><span class="s-tipv"><kbd>←</kbd> תצוגה מקדימה</span><span><kbd>/</kbd> או <kbd dir="ltr">⌘K</kbd> מכל עמוד</span></div></div>';
    document.body.appendChild(ov);var inp=$('input',ov);
    ov.addEventListener('click',function(e){if(e.target===ov||e.target.closest('.x-ov-x'))return closeSearch();
      var m=e.target.closest('.s-more');if(m){var g=m.closest('.s-grp');$$('.s-hide',g).forEach(function(x){x.classList.remove('s-hide');});m.remove();inp.focus();return;}
      if(e.target.closest('.s-pvt')){togglePv(!pvOn());inp.focus();return;}
      var k=e.target.closest('[data-k]');if(k){kind=k.dataset.k;run();inp.focus();return;}
      var pl=e.target.closest('a.s-pvl');if(pl){e.preventDefault();go(pl);return;}
      var f=e.target.closest('[data-fix]');if(f){inp.value=f.dataset.fix;run();inp.focus();return;}
      var b=e.target.closest('[data-s]');if(b){scope=b.dataset.s;run();inp.focus();return;}
      var a=e.target.closest('a.s-it');if(a){e.preventDefault();go(a);}});
    ov.addEventListener('mousemove',function(e){var a=e.target.closest&&e.target.closest('.x-ov-res a.s-it');if(!a||a.classList.contains('sel'))return;var i=vis().indexOf(a);if(i>=0){sel=i;paint();}});
    inp.addEventListener('input',run);
    inp.addEventListener('keydown',function(e){var rows=vis();
      if(e.key==='ArrowDown'||e.key==='ArrowUp'){e.preventDefault();sel=(sel+(e.key==='ArrowDown'?1:-1)+rows.length)%Math.max(rows.length,1);paint();}
      else if((e.key==='ArrowLeft'||e.key==='ArrowRight')&&WIDE.matches&&inp.selectionStart===inp.value.length&&inp.selectionEnd===inp.value.length&&(e.key==='ArrowLeft')!==pvOn()){e.preventDefault();togglePv(e.key==='ArrowLeft');}
      else if(e.key==='Tab'){var bs=$$('.x-scope button',ov);if(bs.length){e.preventDefault();var i=bs.findIndex(function(b){return b.dataset.s===scope;});scope=bs[(i+(e.shiftKey?-1:1)+bs.length)%bs.length].dataset.s;run();}}
      else if(e.key==='Enter'&&rows[sel]){e.preventDefault();go(rows[sel]);}});}
  scope=sc||'all';kind='all';ov.classList.add('on');fitOv();$('.x-ov-box',ov).classList.toggle('pvon',pvOn());document.documentElement.classList.add('x-noscroll');
  var inp=$('input',ov);if(text!=null)inp.value=text;setTimeout(function(){inp.focus();inp.select();},10);run();}
function closeSearch(){if(ov){ov.classList.remove('on');document.documentElement.classList.remove('x-noscroll');}}
function typingNow(){var a=document.activeElement||{};return /input|textarea|select/i.test(a.tagName||'')||a.isContentEditable;}
function overlayOpen(){return !!document.querySelector('.x-ov.on,.figov.on');}
addEventListener('keydown',function(e){
  if((e.metaKey||e.ctrlKey)&&(e.key||'').toLowerCase()==='k'){e.preventDefault();e.stopImmediatePropagation();openSearch(null,'all');return;}
  if(e.key==='Escape'){if(deck&&deck.classList.contains('on'))closeDeck();else closeSearch();return;}
  if(typingNow()||e.metaKey||e.ctrlKey||e.altKey||overlayOpen())return;
  if(e.key==='/'){e.preventDefault();e.stopImmediatePropagation();openSearch(null,PAGE==='summary'?'here':PAGE==='course'?CURC:'all');return;}
  if(e.key==='g'){location.href=ROOT+'index.html';return;}
  if(PAGE==='summary'&&(e.key==='ArrowLeft'||e.key==='ArrowRight')){var a=document.querySelector('.topbar a.tool[data-x-'+(e.key==='ArrowLeft'?'next':'prev')+']');if(a){e.preventDefault();location.href=a.href;}}},true);
document.addEventListener('click',function(e){var t=e.target.closest&&e.target.closest('[data-x-search]');if(t){e.preventDefault();openSearch(null,t.dataset.scope||(PAGE==='summary'?'here':'all'));}});
if(location.hash==='#search')openSearch();

/* ---- after arriving from a text result: mark the word and scroll to it */
function markq(){var q=null;try{q=sessionStorage.getItem('x-q');sessionStorage.removeItem('x-q');}catch(e){}if(!q)return;
  var w=norm(q).split(' ').filter(function(x){return x.length>1;}).sort(function(a,b){return b.length-a.length;})[0];if(!w)return;
  var id=dec(location.hash.slice(1)),mainEl=$('main')||document.body,roots=[id&&document.getElementById(id),mainEl].filter(Boolean),hit=null;
  roots.some(function(r){var tw=document.createTreeWalker(r,NodeFilter.SHOW_TEXT,{acceptNode:function(n){return n.parentElement.closest('script,style,noscript,template,svg,.ref,.x-ov,.chips,nav,.tabs,header,.x-changed,[hidden]')?2:1;}}),n;
    while((n=tw.nextNode())){var o=nm(n.nodeValue),i=o.n.indexOf(w);if(i>=0){hit=[n,o.m[i],o.m[i+w.length-1]+1];return true;}}return false;});
  if(!hit)return;var r=document.createRange();r.setStart(hit[0],hit[1]);r.setEnd(hit[0],hit[2]);var mk=document.createElement('mark');mk.className='x-hl x-flash';r.surroundContents(mk);
  var pane=mk.closest('.pane');if(pane){var tab=document.querySelector('[data-pane="'+pane.id+'"]');if(tab&&tab.getAttribute('aria-selected')!=='true')tab.click();}
  var d=mk.parentElement;while(d){if(d.tagName==='DETAILS')d.open=true;d=d.parentElement;}
  setTimeout(function(){mk.scrollIntoView({block:'center'});},80);}
if(PAGE==='summary')addEventListener('load',function(){setTimeout(markq,250);});

/* ---- a soft light that follows the pointer on cards */
document.addEventListener('pointermove',function(e){var t=e.target.closest&&e.target.closest('.x-tile');if(!t)return;var r=t.getBoundingClientRect();t.style.setProperty('--mx',(e.clientX-r.left)+'px');t.style.setProperty('--my',(e.clientY-r.top)+'px');},{passive:true});

/* ---- back to top */
if(!document.getElementById('totop')){var topBtn=document.createElement('button');topBtn.type='button';topBtn.className='x-top';topBtn.setAttribute('aria-label','חזרה למעלה');topBtn.innerHTML='<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M12 19V5M5 12l7-7 7 7"/></svg>';
document.body.appendChild(topBtn);topBtn.addEventListener('click',function(){scrollTo({top:0,behavior:'smooth'});});
addEventListener('scroll',function(){topBtn.classList.toggle('on',scrollY>1100);},{passive:true});}

/* ---- night mode: a manual choice lasts 12 hours, then it follows the clock and the computer again */
$$('#themeBtn,[onclick="toggleTheme()"]').forEach(function(b){b.addEventListener('click',function(){try{localStorage.setItem('sum-theme-at',Date.now());}catch(e){}});});

/* ---- "what changed" line on an updated summary: shown for 3 weeks */
$$('.x-changed').forEach(function(el){if((Date.now()-new Date(el.dataset.d).getTime())/864e5>21)el.hidden=true;});
if(PAGE==='summary')return;

/* ---- tabs on site pages */
var tabs=$$('.tabs [role=tab]');
function show(id){var ok=false;tabs.forEach(function(t){var on=t.dataset.pane===id;ok=ok||on;t.setAttribute('aria-selected',on);var p=document.getElementById(t.dataset.pane);if(p)p.classList.toggle('on',on);});return ok;}
tabs.forEach(function(t){t.addEventListener('click',function(e){e.preventDefault();show(t.dataset.pane);history.replaceState(null,'','#'+t.dataset.pane);});});
if(tabs.length&&!show(location.hash.slice(1)))show(tabs[0].dataset.pane);
addEventListener('hashchange',function(){if(show(location.hash.slice(1)||(tabs[0]&&tabs[0].dataset.pane)))scrollTo({top:0,behavior:'smooth'});});

/* ---- progress + what's new on every row and course */
$$('[data-x-u]').forEach(function(el){var u=el.dataset.xU,tot=+el.dataset.xTotal||0,slot=$('.x-st',el),h='';if(!slot)return;
  var n=Math.min(nLearned(u),tot),p=tot?Math.round(100*n/tot):0;
  if(n)h+='<span class="x-prog" style="--p:'+p+'" title="'+n+' מתוך '+tot+' נושאים סומנו כנלמדו">'+(p===100?'✓ נלמד':p+'%')+'</span>';
  if(!n&&visits[dec(u)])h+='<span class="x-read">נקרא</span>';
  var nw=isNew(u,el.dataset.xUpd);if(nw)h+='<span class="x-new">'+nw+'</span>';slot.innerHTML=h;
  if(tot&&p<100)el.classList.add('x-todo');});
$$('[data-x-items]').forEach(function(el){var items=JSON.parse(el.dataset.xItems),n=0,t=0,news=0;
  items.forEach(function(it){t+=it[1];n+=Math.min(nLearned(it[0]),it[1]);if(isNew(it[0],it[2]))news++;});
  var p=t?Math.round(100*n/t):0,bar=$('.x-bar',el),tx=$('.x-bar-t',el),nb=$('.x-news',el);
  if(bar)requestAnimationFrame(function(){bar.style.setProperty('--p',p);});
  if(tx)tx.textContent=t&&n?p+'% נלמד · '+n+' מתוך '+t+' נושאים':'';
  if(nb&&news){nb.textContent=news===1?'עדכון אחד':news+' עדכונים';nb.hidden=false;}});

/* ---- number of new summaries in the browser tab */
(function(){var n=0,seen={};$$('[data-x-items]').forEach(function(el){JSON.parse(el.dataset.xItems).forEach(function(it){if(!seen[it[0]]&&isNew(it[0],it[2])){seen[it[0]]=1;n++;}});});
  if(n)document.title='('+n+') '+document.title;})();

/* ---- continue where I stopped */
$$('[data-x-continue]').forEach(function(a){if(!last)return;var p=pos[last];a.href=href(last)+(p&&p.id?'#'+p.id:'');});
var cont=$('#x-cont');
if(cont&&last){var v=visits[last],p=pos[last];
  cont.href=href(last)+(p&&p.id?'#'+p.id:'');
  $('.x-kick span',cont).textContent='להמשיך מאיפה שעצרתי';
  $('b',cont).textContent=v.title||'';$('.x-where',cont).textContent=(v.course||'')+' · נקרא '+(v.d===today()?'היום':v.d.split('-').reverse().slice(0,2).map(Number).join('.'));
  if(p&&p.id)load().then(function(d){var key=last+'#'+p.id,e=d.filter(function(x){return dec(x.u)===key;})[0];if(e)$('.x-cont-at',cont).textContent='בנושא: '+e.t;}).catch(function(){});
  var tot=+cont.dataset.total||0;}

/* ---- what's new tile */
var nb=$('#x-newsbox');
if(nb){var all=JSON.parse(nb.dataset.all),list=all.filter(function(s){return isNew(s[0],s[2]);});
  var tn=0,tl=0;all.forEach(function(s){tl+=s[1];tn+=Math.min(nLearned(s[0]),s[1]);});
  $('.x-big-n',nb).textContent=list.length||'✓';
  $('.x-nb-t',nb).textContent=list.length?(list.length===1?'סיכום חדש או מעודכן מאז הביקור':'סיכומים חדשים או מעודכנים מאז הביקור'):'אין עדכונים מאז הביקור האחרון';
  $('.x-nb-l',nb).innerHTML=list.slice(0,3).map(function(s){return '<a class="x-row" href="'+href(s[0])+'"><span class="x-head"><b>'+esc(s[3])+'</b><small>'+esc(s[4])+'</small></span><span class="x-new">'+isNew(s[0],s[2])+'</span></a>';}).join('');
  var pr=$('.x-bar',nb);if(pr){var pp=tl?Math.round(100*tn/tl):0;requestAnimationFrame(function(){pr.style.setProperty('--p',pp);});$('.x-bar-t',nb).textContent=tn?pp+'% מכל הנושאים סומנו כנלמדו':'';}}

/* ---- deadlines countdown */
$$('[data-x-date]').forEach(function(el){var d=new Date(el.dataset.xDate+'T12:00:00'),n0=new Date(),days=Math.round((d-new Date(n0.getFullYear(),n0.getMonth(),n0.getDate(),12))/864e5),b=$('b',el),s=$('small',el);
  if(days<0){el.closest('.x-row').hidden=true;return;}b.textContent=days||'היום';s.textContent=!days?'':days===1?'יום':'ימים';if(days<=7)el.classList.add('soon');});

/* ---- filters (course page) */
$$('.x-filter').forEach(function(f){var box=document.getElementById(f.dataset.for),btns=$$('button[data-f]',f),inp=$('input',f);
  function apply(){var b=$('button[data-f][aria-pressed="true"]',f),k=b?b.dataset.f:'all',q=norm(inp?inp.value:''),shown=0;
    $$('[data-k]',box).forEach(function(r){var ok=(k==='all'||r.dataset.k===k||(k==='todo'&&r.classList.contains('x-todo'))||(k==='new'&&$('.x-new',r)))&&(!q||norm(r.textContent).indexOf(q)>=0);r.hidden=!ok;if(ok)shown++;});
    var em=$('.x-empty',box);if(em)em.hidden=!!shown;}
  btns.forEach(function(b){b.addEventListener('click',function(){btns.forEach(function(x){x.setAttribute('aria-pressed',x===b);});apply();});});
  if(inp)inp.addEventListener('input',apply);});

/* ---- flashcards from the glossary */
var deck=null,queue=[],total=0,known=0;
function card(){var c=queue[0],box=$('.x-deck-body',deck);
  if(!c){box.innerHTML='<div class="x-fc-done"><b>סיימת את כל '+total+' המושגים ✓</b><p>'+known+' ידעת מהפעם הראשונה.</p><button class="x-btn" type="button" data-a="again">עוד סבב</button></div>';return;}
  box.innerHTML='<div class="x-fc" tabindex="0" role="button" aria-label="הפיכת הכרטיס"><div class="x-fc-in"><div class="x-fc-f"><b>'+esc(c.t)+'</b>'+(c.en?'<i dir="ltr">'+esc(c.en)+'</i>':'')+'<small>לחיצה או רווח להגדרה</small></div><div class="x-fc-b"><p>'+esc(c.d)+'</p><small>'+esc(c.s)+'</small></div></div></div>'+
    '<div class="x-fc-bar"><button class="x-btn ghost" type="button" data-a="no">עוד לא</button><span class="x-fc-n">'+(total-queue.length+1)+' / '+total+'</span><button class="x-btn" type="button" data-a="yes">ידעתי ✓</button></div>';
  $('.x-fc',box).focus();}
function openDeck(){var terms=$$('.x-term:not([hidden])').map(function(a){return {t:a.dataset.t,en:a.dataset.en,d:a.dataset.d,s:a.dataset.s,first:true};});
  if(!terms.length)return;for(var i=terms.length-1;i>0;i--){var j=Math.floor(Math.random()*(i+1)),x=terms[i];terms[i]=terms[j];terms[j]=x;}
  queue=terms;total=terms.length;known=0;
  if(!deck){deck=document.createElement('div');deck.className='x-ov x-deck';deck.setAttribute('role','dialog');deck.setAttribute('aria-modal','true');deck.setAttribute('aria-label','חזרה על מושגים');
    deck.innerHTML='<div class="x-ov-box" style="position:relative"><button class="x-fc-x" type="button" aria-label="סגירה">✕</button><div class="x-deck-body"></div></div>';document.body.appendChild(deck);
    deck.addEventListener('click',function(e){if(e.target===deck||e.target.closest('.x-fc-x'))return closeDeck();var fc=e.target.closest('.x-fc');if(fc)return fc.classList.toggle('flip');
      var b=e.target.closest('[data-a]');if(!b)return;var a=b.dataset.a;if(a==='again')return openDeck();var c=queue.shift();if(a==='yes'){if(c.first)known++;}else{c.first=false;queue.push(c);}card();});
    deck.addEventListener('keydown',function(e){if(e.key===' '&&e.target.closest('.x-fc')){e.preventDefault();e.target.closest('.x-fc').classList.toggle('flip');}});}
  deck.classList.add('on');document.documentElement.classList.add('x-noscroll');card();}
function closeDeck(){deck.classList.remove('on');document.documentElement.classList.remove('x-noscroll');}
$$('[data-x-cards]').forEach(function(b){b.addEventListener('click',openDeck);});

/* ---- bottom dock: mark where we are */
$$('.x-dock a').forEach(function(a){if(a.dataset.on===PAGE)a.classList.add('on');});
})();
"""


def page(title, root, body, where, kind="site", hue=None, concepts_href="", og_desc="", course="", open_page=False, tail=""):
    """A site page in the summary's own shell: same top bar, fonts and components, full width."""
    cls = "x-site" + (" x-hue" if hue is not None else "") + (" x-homepage" if kind == "home" else "")
    style = f' style="--h:{hue}"' if hue is not None else ""
    dock = (f'<nav class="x-dock" aria-label="ניווט מהיר">'
            f'<a href="{root}index.html" data-on="home">{ICON_HOME}<span>בית</span></a>'
            f'<a href="{root}index.html#search" data-x-search>{ICON_SEARCH}<span>חיפוש</span></a>'
            f'<a href="{root}index.html" data-x-continue>{ICON_BOOK}<span>להמשיך</span></a>'
            f'<a href="{concepts_href}" data-on="concepts">{ICON_CARDS}<span>מושגים</span></a></nav>')
    return f"""<!DOCTYPE html>
<html lang="he" dir="rtl">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
<title>{esc(title)}</title>
{HEAD_EXTRA.replace("{root}", root)}
<link rel="stylesheet" href="{root}site.css">
{THEME_JS}
{AUTO_THEME_JS}
{og_tags(title, og_desc or "סיכומי לימודים · אוניברסיטת רייכמן")}
{auth_head(open_page)}
</head>
<body class="{cls}"{style}>
<header class="topbar">
  <div class="wrap">
    <nav class="where" aria-label="מיקום">{where}</nav>
    <a class="tool" href="{root}index.html#search" data-x-search aria-label="חיפוש (/)" title="חיפוש (/)">{ICON_SEARCH}</a>
    <button class="tool" type="button" onclick="toggleTheme()" aria-label="מצב לילה">{ICON_MOON}</button>
  </div>
</header>
<main class="wrap">
{body}
<p class="x-foot-site">סיכומי לימודים · האתר נבנה אוטומטית מתוך הסיכומים</p>
</main>
{dock}
<script src="{root}site.js" data-root="{root}" data-page="{kind}" data-course="{esc(course)}" data-icon="{esc(ICON_SEARCH)}"></script>
{auth_script(root, open_page)}{tail}
{SW_REGISTER.replace("{root}", root)}
</body>
</html>
"""


def crumbs(root, *items):
    """Breadcrumbs as in a summary: muted, separated by a middle dot, the current page bold."""
    out = [f'<a href="{root}index.html">סיכומים</a>']
    for i, (label, href) in enumerate(items):
        text = f"<b>{esc(label)}</b>" if i == len(items) - 1 else esc(label)
        out.append(f'<a href="{href}">{text}</a>' if href else text)
    return " · ".join(out)


def kind_label(s):
    if s["kind"] == "reading":
        return "קריאה"
    if s["kind"] == "combined":
        return "סיכום כולל"
    if s["kind"] == "page":
        return "עמוד קורס"
    if s["kind"] == "practice":
        m = re.match(r"תרגול[-\s]*0*(\d+)", s["rel"].stem) or re.match(r"תרגול\s*(\d+)", s["title"])
        return f"תרגול {m.group(1)}" if m else "תרגול"
    lo, hi = s["range"] or (0, 0)
    return f"שיעור {lo}" if lo == hi else f"שיעורים ⁦{lo}–{hi}⁩"


def lesson_label(s):
    if s["kind"] == "reading":
        # "Author-Author-2013_where_title.html": the file name says it best ("שיחור (2013) · כרך ב פרק 4")
        parts = s["rel"].stem.split("_")
        m = re.match(r"(.+?)-(\d{4})$", parts[0])
        if m:
            names = " & ".join(m.group(1).split("-"))
            where = f" · {parts[1].replace('-', ' ')}" if len(parts) > 2 else ""
            return f"{names} ({m.group(2)}){where}"
        a = re.sub(r"\s*\(.*?\)", "", s["meta"].get("authors", "")).split(";")
        names = " & ".join(x.strip().split()[-1] for x in a if x.strip())
        return f"{names} ({s['meta'].get('year', '')})" if names else s["title"]
    return s["title"]


def short_title(s):
    if s["kind"] == "practice":
        return re.sub(r"^תרגול\s*\d+\s*[:·]\s*", "", s["title"])
    return lesson_label(s) if s["kind"] == "reading" else s["title"]


def full_title(s):
    """'שיעור 3 · title', without repeating the label when the title already starts with it."""
    t, k = short_title(s), kind_label(s)
    return t if t.startswith(k) else f"{k} · {t}"


def su(s):
    """Root-relative address of a summary (what site.js keys progress and visits by)."""
    return url(*s["rel"].parts)


def track(s):
    """data-* attributes that let site.js show progress and 'new' on an element."""
    return f'data-x-u="{su(s)}" data-x-total="{s["learned"]}" data-x-upd="{esc(s["updated"])}"'


def course_items(c):
    return esc(json.dumps([[su(x), x["learned"], x["updated"]] for x in c["items"]], ensure_ascii=False))


# ---------------------------------------------------------------- build
def sibling_semester(courses, key):
    """The semester label of the other courses in the same folder, for a course with no summaries and no profile."""
    labels = [x["meta"]["semester"] for k, c in courses.items() if k[0] == key[0] for x in c["items"] if x["meta"].get("semester")]
    return max(sorted(set(labels)), key=labels.count) if labels else ""


def build():
    if OUT.exists():
        shutil.rmtree(OUT)
    OUT.mkdir(parents=True)

    summaries = []
    for root_dir, dirs, files in os.walk(SRC):
        dirs[:] = [d for d in dirs if not d.startswith((".", "_site", "_תוכן"))]
        for name in files:
            if not name.endswith(".html"):
                continue
            rel = (Path(root_dir) / name).relative_to(SRC)
            text = (SRC / rel).read_text(encoding="utf-8", errors="replace")
            text = repair_attrs(text, rel)
            s = parse_summary(rel, text)
            if s and len(rel.parts) >= 3:
                s["text"] = text
                summaries.append(s)
    if not summaries:
        sys.exit("No summaries with summary:* tags were found")

    # ---- courses
    courses = {}
    for s in summaries:
        key = (s["rel"].parts[0], s["rel"].parts[1])
        c = courses.setdefault(key, {"dir": key, "items": []})
        c["items"].append(s)
    # a course with assignments only (סיכומים/מטלות/*.md, no summaries yet) is a course too (יועד 21.12)
    for d in sorted(SRC.glob("*/*/סיכומים/מטלות")):
        key = d.relative_to(SRC).parts[:2]
        if key not in courses and not key[0].startswith((".", "_")) and parse_tasks(key):
            courses[key] = {"dir": key, "items": []}
    # courses without summaries take their colour last, so the other courses keep theirs
    for i, (key, c) in enumerate(sorted(courses.items(), key=lambda kv: (not kv[1]["items"], semester_key(kv[0][0]), kv[0][1]))):
        c["hue"] = HUES[i % len(HUES)]
    for key, c in courses.items():
        prof = parse_profile(SRC / key[0] / key[1] / PROFILE)
        first = max(c["items"], key=lambda x: x["updated"]) if c["items"] else {"meta": {}}
        c["name"] = first["meta"].get("course") or key[1].strip()
        c["type"] = first["meta"].get("course-type") or prof.get("type", "")
        c["lecturer"] = first["meta"].get("lecturer") or prof.get("lecturer", "")
        c["semester"] = first["meta"].get("semester") or prof.get("semester") or sibling_semester(courses, key) or key[0].strip()
        c["assessment"] = prof.get("assessment", "")
        c["icon"] = prof.get("icon", "")
        c["short"], c["glyph"] = prof.get("short", ""), prof.get("glyph", "")
        c["dates"] = prof["dates"]
        c["planned"] = prof["lessons"]
        c["ldates"] = lesson_dates().get(unicodedata.normalize("NFC", key[1]).strip(), {})
        c["syllabus"] = syllabus_links().get(unicodedata.normalize("NFC", key[1]).strip(), "")
        c["updated"] = max([x["updated"] for x in c["items"]] or [t_["fm"].get("fetched") or git_date(t_["rel"].with_suffix(".md")) for t_ in parse_tasks(key)])
        c["url"] = url(key[0], key[1], "index.html")
        lessons = sorted([x for x in c["items"] if x["kind"] == "lesson"], key=lambda x: x["range"] or (99, 99))
        readings = [x for x in c["items"] if x["kind"] == "reading"]
        practices = sorted([x for x in c["items"] if x["kind"] == "practice"], key=lambda x: x["rel"].name)
        c["lessons"], c["readings"], c["practices"] = lessons, readings, practices
        c["combined"] = [x for x in c["items"] if x["kind"] == "combined"]
        c["pages"] = sorted([x for x in c["items"] if x["kind"] == "page"],
                            key=lambda x: (int(x["meta"]["order"]) if str(x["meta"].get("order", "")).isdigit() else 99, x["rel"].name))
        c["tasks"] = parse_tasks(key)
        for t_ in c["tasks"]:
            t_["pages"] = pdf_page_images(t_["pdf"]) if t_["pdf"] else []
        for t_ in c["tasks"]:
            t_["reads"] = [r for r in readings if r["meta"].get("assignment") == t_["id"]]
            for r in t_["reads"]:
                r["task"] = t_
            if re.fullmatch(r"\d{4}-\d{2}-\d{2}", t_["due"]) and not any(d == t_["due"] for d, _ in c["dates"]):
                c["dates"].append((t_["due"], t_["fm"].get("short") or t_["title"].split(":")[0]))
        for r in readings + practices:
            r["home"] = next((l for l in lessons if r["range"] and l["range"] and l["range"][0] <= r["range"][0] <= l["range"][1]), None)
        for i, l in enumerate(lessons):
            l["prev"] = lessons[i - 1] if i > 0 else None
            l["next"] = lessons[i + 1] if i + 1 < len(lessons) else None
            l["reads"] = [r for r in readings if r.get("home") is l]
            l["practs"] = [r for r in practices if r.get("home") is l]
        for x in c["items"]:
            x["course"] = c

    design = design_css(max(summaries, key=lambda x: natural_key(x["meta"].get("system-version", "0")))["text"])
    auth_css = (ASSETS / "auth.css").read_text(encoding="utf-8") if FIREBASE_CONFIG else ""
    (OUT / "site.css").write_text(design + "\n" + SITE_CSS + auth_css, encoding="utf-8")
    (OUT / "x.css").write_text(SHARED_CSS + auth_css, encoding="utf-8")
    (OUT / "site.js").write_text(SITE_JS, encoding="utf-8")
    if NAV2:
        nav2_prepare(courses)

    for s in summaries:
        write_summary(s)
    for c in courses.values():
        write_course(c)
        for t_ in c["tasks"]:
            write_task(c, t_)
    write_home(courses, summaries)
    write_align(courses)
    write_search(summaries)
    write_account_pages(summaries)
    write_pwa(summaries, courses)
    print(f"Built {len(summaries)} summaries in {len(courses)} courses into {OUT}")


def rel_root(rel):
    return "../" * (len(rel.parts) - 1)


def link_from(s, target):
    """Relative link from summary s to summary target."""
    return rel_root(s["rel"]) + url(*target["rel"].parts)


NAV_CSS = """<style>
.topbar .where a{color:var(--muted);text-decoration:none}.topbar .where a:hover{color:var(--accent)}
a.tool{color:var(--ink);text-decoration:none}a.tool.off{opacity:.35;pointer-events:none}
.sitenav{display:grid;grid-template-columns:repeat(auto-fit,minmax(240px,1fr));gap:14px;margin:36px auto 0}
.sitenav a{background:var(--surface);border:1px solid var(--rule);border-radius:var(--r-lg);padding:16px 18px;color:var(--ink);text-decoration:none;display:flex;flex-direction:column;gap:2px;transition:transform .18s,border-color .18s}
.sitenav a:hover{border-color:var(--accent);transform:translateY(-2px)}.sitenav small{color:var(--muted);font-size:13px}
.sitenav b{font-weight:500}.sitenav .rd small{color:var(--ext)}.sitenav .pr small{color:var(--warn)}
@media print{.sitenav,a.tool{display:none!important}}
</style>"""

HASH_JS = """<script>
(function(){function go(){var id=decodeURIComponent(location.hash.slice(1));if(!id||id.indexOf('p-')===0)return;
var el=document.getElementById(id);if(!el)return;var pane=el.closest('.pane');
if(pane){var tab=document.querySelector('[data-pane="'+pane.id+'"]');if(tab&&tab.getAttribute('aria-selected')!=='true')tab.click();}
var d=el.closest('details');while(d){d.open=true;d=d.parentElement&&d.parentElement.closest('details');}
if(el.tagName==='DETAILS')el.open=true;setTimeout(function(){el.scrollIntoView({block:el.tagName==='FIGURE'?'center':'start'});if(el.tagName==='FIGURE'){el.classList.add('x-figflash');setTimeout(function(){el.classList.remove('x-figflash');},2200);}},60);}
addEventListener('load',go);addEventListener('hashchange',go);})();
</script>"""


def write_summary(s):
    c, root, text = s["course"], rel_root(s["rel"]), add_fig_ids(s["text"])
    course_link = rel_root(s["rel"]) + c["url"]
    label = kind_label(s) if s["kind"] != "reading" else "קריאה · " + lesson_label(s)
    where = (f'<nav class="where" aria-label="מיקום"><a href="{root}index.html">סיכומים</a> · '
             f'<a href="{course_link}"><b>{esc(c["name"])}</b></a> · {esc(label)}</nav>')
    text = re.sub(r'<div class="where">.*?</div>', lambda m: where, text, count=1, flags=re.S)

    prev, nxt = s.get("prev"), s.get("next")
    def tool(target, icon, label_):
        if target:
            attr = "data-x-prev" if target is prev else "data-x-next"
            return f'<a class="tool" {attr} href="{link_from(s, target)}" aria-label="{esc(label_)}: {esc(lesson_label(target))}" title="{esc(label_)} ({"→" if target is prev else "←"})">{icon}</a>'
        return f'<a class="tool off" aria-hidden="true" tabindex="-1">{icon}</a>'
    tools = ""
    if s["kind"] == "lesson":
        tools = tool(prev, ICON_PREV, "השיעור הקודם") + tool(nxt, ICON_NEXT, "השיעור הבא")
    tools += f'<a class="tool" href="{root}index.html#search" data-x-search aria-label="חיפוש (/)" title="חיפוש בסיכום ובכל האתר (/)">{ICON_SEARCH}</a>'
    text = text.replace('<button class="tool" id="themeBtn"', tools + '<button class="tool" id="themeBtn"', 1)

    cards = []
    if nav2_on(c):
        text = nav2_summary(s, text)
    elif s["kind"] == "lesson":
        if prev:
            cards.append(f'<a href="{link_from(s, prev)}"><small>→ הקודם בקורס</small><b>{esc(kind_label(prev))} · {esc(prev["title"])}</b></a>')
        for r in s.get("reads", []):
            cards.append(f'<a class="rd" href="{link_from(s, r)}"><small>הקריאה של השיעור</small><b>{esc(lesson_label(r))} · {esc(r["meta"].get("title", r["title"]))}</b></a>')
        for r in s.get("practs", []):
            cards.append(f'<a class="pr" href="{link_from(s, r)}"><small>התרגול של השיעור</small><b>{esc(kind_label(r))} · {esc(short_title(r))}</b></a>')
        if nxt:
            cards.append(f'<a href="{link_from(s, nxt)}"><small>הבא בקורס ←</small><b>{esc(kind_label(nxt))} · {esc(nxt["title"])}</b></a>')
    elif s["kind"] in ("reading", "practice") and s.get("home"):
        h = s["home"]
        cards.append(f'<a href="{link_from(s, h)}"><small>{"השיעור של הקריאה" if s["kind"] == "reading" else "השיעור של התרגול"}</small><b>{esc(kind_label(h))} · {esc(h["title"])}</b></a>')
    if not nav2_on(c):
        cards.append(f'<a href="{course_link}"><small>הקורס</small><b>כל הסיכומים של {esc(c["name"])}</b></a>')
        nav = f'<nav class="sitenav wrap" aria-label="ניווט בקורס">{"".join(cards)}</nav>\n'
        text = text.replace("<footer>", nav + "<footer>", 1)

    head = (HEAD_EXTRA.replace("{root}", root) + f'\n<link rel="stylesheet" href="{root}x.css">\n' + NAV_CSS
            + AUTO_THEME_JS + og_tags(f'{full_title(s)} · {c["name"]}', s["gist"][:200]) + auth_head())
    text = re.sub(r"<body([^>]*)>", lambda m: f'<body{m.group(1)} class="x-hue" style="--h:{c["hue"]}">' if "class=" not in m.group(1)
                  else m.group(0), text, count=1)
    ch = s["meta"].get("changes") and (s["updated"], s["meta"]["changes"]) or git_changes(s["rel"])
    if ch:
        text = text.replace('<section class="hero">', f'<section class="hero"><p class="x-changed" data-d="{ch[0]}"><b>מה השתנה ב-{short_date(ch[0])}</b><span>{esc(ch[1])}</span></p>', 1)
    text = text.replace("</head>", head + "\n</head>", 1)
    script = (f'<script src="{root}site.js" data-root="{root}" data-page="summary" data-u="{su(s)}" '
              f'data-title="{esc(full_title(s))}" data-course="{esc(c["name"])}" data-icon="{esc(ICON_SEARCH)}"></script>')
    if nav2_on(c):
        script = nav2_script(s, root) + script
    text = text.replace("</body>", HASH_JS + script + auth_script(root) + SW_REGISTER.replace("{root}", root) + "\n</body>", 1)
    dst = OUT / s["rel"]
    dst.parent.mkdir(parents=True, exist_ok=True)
    dst.write_text(text, encoding="utf-8")


def type_pill(t):
    if not t:
        return ""
    return f'<span class="x-pill {"r" if "ריאלי" in t else ""}">{esc(t)}</span>'


def count_line(c):
    parts = []
    if c["combined"]:
        rng = c["combined"][0]["range"]
        parts.append("סיכום כולל" + (f" · שיעורים <bdi dir=\"ltr\">{rng[0]}–{rng[1]}</bdi>" if rng else ""))
    if c["lessons"]:
        parts.append(f"{len(c['lessons'])} שיעורים")
    if c["readings"]:
        parts.append(f"{len(c['readings'])} קריאות")
    if c.get("practices"):
        parts.append(f"{len(c['practices'])} תרגולים")
    if not c["items"]:
        parts.append("מטלה אחת" if len(c["tasks"]) == 1 else f"{len(c['tasks'])} מטלות")
    return " · ".join(parts)


def num(rng):
    return f'<bdi dir="ltr">{rng[0]}–{rng[1]}</bdi>' if rng[0] != rng[1] else str(rng[0])


def reading_row(r, here, sub=True):
    return (f'<a class="x-row{" x-sub" if sub else ""}" href="{here(r)}" data-k="reading" {track(r)}><span class="x-pill rd">קריאה</span>'
            f'<span class="x-head"><b>{esc(lesson_label(r))}</b><small>{esc(r["meta"].get("title", r["title"]))}</small></span>'
            f'<span class="x-st"></span></a>')


def practice_row(r, here, sub=True):
    return (f'<a class="x-row x-pr{" x-sub" if sub else ""}" href="{here(r)}" data-k="practice" {track(r)}><span class="x-pill pr">{esc(kind_label(r))}</span>'
            f'<span class="x-head"><b>{esc(short_title(r))}</b><small>{esc(r["meta"].get("sources", ""))}</small></span>'
            f'<span class="x-st"></span><span class="x-end">{short_date(r["updated"])}</span></a>')


def deadline_rows(c, with_course=False):
    rows = []
    for iso, label in sorted(c["dates"]):
        d = datetime.date.fromisoformat(iso)
        rows.append((iso, f'<div class="x-row"><span class="x-days" data-x-date="{iso}"><b>·</b><small></small></span>'
                          f'<span class="x-head"><b>{esc(label)}</b><small>{f"{d.day}.{d.month}.{d.year}"}'
                          f'{" · " + esc(c["name"]) if with_course else ""}</small></span></div>'))
    return rows


def write_course(c):
    if nav2_on(c):
        return nav2_course(c)
    root = "../../"
    here = lambda s: url(*s["rel"].parts[2:])

    # ---- hero, exactly like the top of a summary
    meta = [c["lecturer"], c["assessment"], "עודכן " + short_date(c["updated"])]
    hero = ['<p class="course">' + esc(c["semester"]) + (" · קורס " + esc(c["type"]) if c["type"] else "") + "</p>",
            '<h1 class="title"><i class="x-ico">' + course_icon(c) + '</i>' + esc(c["name"]) + "</h1>",
            '<div class="meta">' + "".join(f"<span>{esc(m)}</span>" for m in meta if m) + f"<span>{count_line(c)}</span></div>"]
    chips = []
    for cs in c["combined"]:
        chips += [f'<li><a href="{here(cs)}#{esc(pid)}"><span class="n">{esc(n)}</span>{esc(label)}</a></li>' for pid, n, label in cs["parts"]]
    if not chips:
        chips = [f'<li><a href="{here(l)}"><span class="n">{num(l["range"] or (0, 0))}</span>{esc(l["title"])}</a></li>' for l in c["lessons"][:6]]
    if chips:
        hero.append('<ul class="chips">' + "".join(chips) + "</ul>")

    panes = []   # (id, tab label, html)

    # ---- tab 1: the summaries (main column + side panel)
    main = []
    for cs in c["combined"]:
        rng = cs["range"]
        lbl = "סיכום כולל" + (f' · שיעורים <bdi dir="ltr">{rng[0]}–{rng[1]}</bdi>' if rng else "")
        main.append(f'<div class="gist"><span class="lbl">{lbl}</span>{esc(cs["gist"] or cs["title"])}'
                    f'<span class="x-open"><span>{esc(cs["meta"].get("sources", ""))} · עודכן {short_date(cs["updated"])}</span>'
                    f'<a class="x-btn" href="{here(cs)}">לפתיחת הסיכום ←</a></span></div>')
    if c["pages"]:
        main.append('<div class="x-rows x-pages">' + "".join(
            f'<a class="x-row" href="{here(p)}" data-k="page"><span class="x-pill">עמוד קורס</span>'
            f'<span class="x-head"><b>{esc(p["title"])}</b><small>{esc(p["meta"].get("sources", ""))}</small></span>'
            f'<span class="x-end">{short_date(p["updated"])}</span></a>' for p in c["pages"]) + "</div>")
    rows, kinds = [], set()
    for cs in c["combined"]:
        rows.append(f'<a class="x-row" href="{here(cs)}" data-k="combined" {track(cs)}><span class="x-pill r">סיכום כולל</span>'
                    f'<span class="x-head"><b>{esc(cs["title"])}</b><small>{esc(cs["meta"].get("sources", ""))}</small></span>'
                    f'<span class="x-st"></span><span class="x-end">{short_date(cs["updated"])}</span></a>')
        kinds.add("combined")
    done = [l["range"] for l in c["lessons"]]
    items = [("s", l["range"] or (99, 99), l) for l in c["lessons"]]
    if not c["combined"]:
        for rng, label, title in c["planned"]:
            if rng and not any(d and d[0] <= rng[0] <= d[1] for d in done):
                items.append(("p", rng, (label, title)))
    items.sort(key=lambda x: x[1])
    for kind, rng, obj in items:
        if kind == "s":
            l = obj
            rows.append(f'<a class="x-row" href="{here(l)}" data-k="lesson" {track(l)}><span class="x-n">{num(rng)}</span><span class="x-head"><b>{esc(l["title"])}</b>'
                        f'<small>{esc(l["meta"].get("sources", ""))}</small></span><span class="x-st"></span><span class="x-end">{short_date(l["updated"])}</span></a>')
            rows += [reading_row(r, here) for r in l["reads"]]
            rows += [practice_row(r, here) for r in l["practs"]]
            kinds.add("lesson")
            if l["reads"]:
                kinds.add("reading")
            if l["practs"]:
                kinds.add("practice")
        else:
            label, title = obj
            skip = "[בלי סיכום]" in title
            title = title.replace("[בלי סיכום]", "").strip()
            rows.append(f'<div class="x-row off" data-k="plan"><span class="x-n off"><bdi dir="ltr">{esc(label)}</bdi></span>'
                        f'<span class="x-head"><b>{esc(title)}</b><small>{"אין מה לסכם" if skip else "עוד לא סוכם"}</small></span></div>')
            kinds.add("plan")
    loose = [r for r in c["readings"] if not r.get("home")]
    rows += [reading_row(r, here, bool(c["lessons"])) for r in loose]
    if loose:
        kinds.add("reading")
    loose_p = [r for r in c["practices"] if not r.get("home")]
    rows += [practice_row(r, here, bool(c["lessons"])) for r in loose_p]
    if loose_p:
        kinds.add("practice")
    if rows:
        flt = [("all", "הכל")] + [(k, n) for k, n in (("combined", "סיכום כולל"), ("lesson", "שיעורים"), ("reading", "קריאות"), ("practice", "תרגולים"), ("plan", "עוד לא סוכם")) if k in kinds]
        flt += [("todo", "לא נלמד עד הסוף"), ("new", "חדש")]
        btns = "".join(f'<button type="button" data-f="{k}" aria-pressed="{str(k == "all").lower()}">{n}</button>' for k, n in flt)
        main.append(f'<h2 class="x-h2">כל הסיכומים בקורס <span class="x-c">{len(c["items"]) - len(c["pages"])}</span></h2>'
                    f'<div class="x-filter" data-for="x-list" role="toolbar" aria-label="סינון">{btns}'
                    f'<button type="button" class="x-search" data-x-search data-scope="{esc(c["name"])}" style="width:auto;flex:1;min-width:180px;box-shadow:none;padding:0 12px;border-radius:999px">{ICON_SEARCH}<span class="x-ph" style="font-size:14px;padding:6px 0">חיפוש בקורס: נושא, מושג, טקסט</span><kbd>/</kbd></button></div>'
                    f'<div class="x-rows" id="x-list">{"".join(rows)}<div class="x-empty" hidden>אין סיכומים שמתאימים לסינון</div></div>')

    side = [f'<div class="x-tile plain" data-x-items="{course_items(c)}"><span class="x-kick"><span>ההתקדמות שלי</span><span class="x-new x-news" hidden></span></span>'
            f'<span class="x-bar"></span><span class="x-bar-t"></span>'
            f'<small style="color:var(--muted);font-size:12px">לפי הסימון "נלמד ✓" בתוך הסיכומים, בדפדפן הזה</small></div>']
    dl = deadline_rows(c)
    if dl or c["assessment"]:
        side.append('<div class="x-tile plain x-list"><span class="x-kick"><span>מטלות ומבחנים</span></span>'
                    + (f'<div class="x-rows x-dl">{"".join(r for _, r in dl)}</div>' if dl else "")
                    + (f'<p class="tgist" style="padding:0 8px 8px">{esc(c["assessment"])}</p>' if c["assessment"] else "") + "</div>")
    for cs in c["combined"]:
        if cs["tabs"]:
            tl = "".join(f'<li><a href="{here(cs)}#{esc(pid)}"><span class="n">{i}</span>{esc(name)}</a></li>' for i, (pid, name) in enumerate(cs["tabs"], 1))
            side.append(f'<div class="x-tile plain"><span class="x-kick"><span>קפיצה ללשונית בסיכום</span></span><ul class="chips">{tl}</ul></div>')
    panes.append(("p-sum", "סיכומים", f'<div class="x-cols"><div class="x-main">{"".join(main)}</div><aside class="x-side">{"".join(side)}</aside></div>'))

    # ---- one tab per tab of a combined summary that holds topics (the material, the examples)
    for cs in c["combined"]:
        for pid, name in cs["tabs"]:
            ts = [t for t in cs["topics"] if t["pane"] == pid]
            if len(ts) < 2:
                continue
            rows = "".join(f'<a class="x-row" href="{here(cs)}#{t["id"]}"><span class="x-n">{esc(t["n"] or str(i))}</span>'
                           f'<span class="x-head"><b>{esc(t["title"])}</b><small>{esc(t["gist"])}</small></span></a>' for i, t in enumerate(ts, 1))
            panes.append(("x" + pid, f'{esc(name)}<span class="count">{len(ts)}</span>', f'<div class="x-rows">{rows}</div>'))

    # ---- concept glossary + flashcards
    concepts = [(x, k) for x in c["items"] if x["kind"] != "page" for k in x["concepts"]]
    if concepts:
        cards = "".join(
            f'<a class="x-term" href="{here(x)}#{k["id"]}" data-k="term" data-t="{esc(k["term"])}" data-en="{esc(k["en"])}" data-d="{esc(k["def"])}" data-s="{esc(k["src"] or kind_label(x))}">'
            f'<b>{esc(k["term"])}</b>' + (f'<i>{esc(k["en"])}</i>' if k["en"] else "") +
            f'<span>{esc(k["def"])}</span><small>{esc(k["src"] or kind_label(x))}</small></a>' for x, k in concepts)
        panes.append(("p-concepts", f'מושגים<span class="count">{len(concepts)}</span>',
                      f'<div class="x-filter" data-for="x-gloss" role="toolbar" aria-label="סינון מושגים">'
                      f'<label class="x-search">{ICON_SEARCH}<input type="search" placeholder="חיפוש מושג או הגדרה" aria-label="חיפוש מושג"></label>'
                      f'<button type="button" class="x-btn" data-x-cards style="border-radius:999px">{ICON_CARDS.replace("<svg ", "<svg width=16 height=16 ")} חזרה בכרטיסיות</button></div>'
                      f'<div class="x-gloss" id="x-gloss">{cards}<div class="x-empty" hidden>לא נמצא מושג כזה</div></div>'))

    tabs = "".join(f'<a href="#{pid}" role="tab" data-pane="{pid}">{label}</a>' for pid, label, _ in panes)
    body = ['<section class="hero">' + "".join(hero) + "</section>",
            f'<div class="tabs"><nav role="tablist" aria-label="חלקי הקורס">{tabs}</nav></div>']
    body += [f'<section class="pane" id="{pid}">{h}</section>' for pid, _, h in panes]
    where = crumbs(root, (c["semester"], None), (c["name"], None))
    dst = OUT / c["dir"][0] / c["dir"][1] / "index.html"
    dst.parent.mkdir(parents=True, exist_ok=True)
    html_ = page(f'{c["name"]} · סיכומי לימודים', root, "\n".join(body), where, kind="course",
                 hue=c["hue"], concepts_href="#p-concepts" if concepts else "#p-sum",
                 og_desc=strip_tags(" · ".join(x for x in (c["lecturer"], count_line(c)) if x)), course=c["name"])
    dst.write_text(html_, encoding="utf-8")


def course_tile(c, latest=False):
    badge = f'<span class="x-pill">עודכן לאחרונה · {short_date(c["updated"])}</span>' if latest else f'<span>עודכן {short_date(c["updated"])}</span>'
    meta = " · ".join(x for x in (c["lecturer"], c["assessment"] and c["type"] and "קורס " + c["type"]) if x)
    wrap = "" if re.search("[א-ת]", c["name"]) else ' style="white-space:normal"'   # in RTL the ellipsis would eat the start of an English name
    return (f'<a class="x-tile x-hue" style="--h:{c["hue"]}" href="{c["url"]}" data-x-items="{course_items(c)}">'
            f'<span class="x-kick"><span><i class="x-dot"></i>{esc(c["type"] and "קורס " + c["type"])}</span>{badge}</span>'
            f'<span class="x-name"{wrap}><i class="x-ico">{course_icon(c)}</i>{esc(c["name"])}</span><span class="tgist">{esc(c["lecturer"])}</span>'
            f'<span class="x-new x-news" hidden style="align-self:flex-start"></span>'
            f'<span class="x-bar"></span><span class="x-bar-t"></span>'
            f'<span class="x-foot"><span>{count_line(c)}</span><b>לעמוד הקורס ←</b></span></a>')


def row_for(s):
    pill = {"reading": "rd", "combined": "r", "practice": "pr"}.get(s["kind"], "")
    return (f'<a class="x-row x-hue" style="--h:{s["course"]["hue"]}" href="{su(s)}" {track(s)}><span class="x-pill {pill}">{esc(kind_label(s))}</span>'
            f'<span class="x-head"><b>{esc(short_title(s))}</b><small>{esc(s["course"]["name"])}</small></span><span class="x-st"></span>'
            f'<span class="x-end">{short_date(s["updated"])}</span></a>')


def agent_pill():
    """שורת המצב של סוכן הלימודים (שלב 7): נקודה צבעונית + "רץ לפני X". רק שעה ומספרים, בלי שמות (האתר ציבורי).
    הקובץ agent-status.json נכתב ע"י הסוכן במק בכל ריצה. הגיל מחושב בדפדפן, כך שהשורה נכונה גם בין בניות."""
    st = {}
    try:
        st = json.loads((ASSETS / "agent-status.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return ""
    if not st.get("last_run"):
        return ""
    bad = st.get("red", 0)
    warn = st.get("yellow", 0)
    note = "יש תקלה" if bad else ("יש דברים לבדוק" if warn else "הכול תקין")
    return (f'<span class="x-agent {"r" if bad else "y" if warn else "g"}" data-at="{esc(st["last_run"])}" data-r="{bad}" data-y="{warn}" '
            f'title="סוכן הלימודים · ריצה הבאה {esc(st.get("next") or "")}"><i></i>'
            f'<span>הסוכן רץ {esc(st["last_run"][8:10] + "." + st["last_run"][5:7] + " " + st["last_run"][11:16])} · {note}</span></span>'
            + AGENT_PILL_JS)


AGENT_PILL_JS = """<script>(function(){var e=document.querySelector('.x-agent');if(!e)return;
var t=new Date(e.dataset.at.replace(' ','T')),h=(Date.now()-t)/36e5,r=+e.dataset.r,y=+e.dataset.y;
var a=h<1?'לפני פחות משעה':h<24?'לפני '+Math.round(h)+' שעות':'לפני '+Math.round(h/24)+' ימים';
var c=r||h>72?'r':(y||h>14?'y':'g');e.className='x-agent '+c;
e.lastChild.textContent='הסוכן רץ '+a+' · '+(h>72?'לא רץ כבר '+Math.round(h/24)+' ימים':r?'יש תקלה':y?'יש דברים לבדוק':'הכול תקין');})();</script>"""


def write_home(courses, summaries):
    by_sem = {}
    for c in courses.values():
        by_sem.setdefault(c["semester"], []).append(c)
    sems = sorted(by_sem, key=semester_key, reverse=True)
    current = sems[0]
    now = sorted(by_sem[current], key=lambda c: (bool(c["items"]), c["updated"]), reverse=True)   # assignments-only courses last
    newest = max(summaries, key=lambda s: (s["updated"], str(s["rel"])))
    last = newest["updated"]
    hero = ('<section class="hero x-home-hero"><div><p class="course">סיכומי לימודים · אוניברסיטת רייכמן</p>'
            f'<h1 class="title">{esc(current)}</h1>'
            f'<div class="meta"><span>{len(courses)} קורסים</span><span>{len(summaries)} סיכומים</span><span>עודכן {short_date(last)}</span>{agent_pill()}</div></div>'
            f'<button class="x-search" type="button" id="search" data-x-search>{ICON_SEARCH}<span class="x-ph">חיפוש: קורס, נושא, מושג, טקסט</span><kbd>/</kbd></button></section>')

    def sec(title, count="", sub="", extra=""):
        c = f' <span class="x-c">{count}</span>' if count != "" else ""
        sb = f'<small>{esc(sub)}</small>' if sub else ""
        return f'<h2 class="x-sec">{esc(title)}{c}{extra}{sb}</h2>'

    # 1. today + tomorrow (private, prep.js fills it) and the deadlines, side by side. One screen on a computer (יועד 22.12)
    me = []
    dl = sorted(r for c in now for r in deadline_rows(c, True))
    if dl:
        dl_html = f'<div class="x-rows x-dl">{"".join(r for _, r in dl)}</div>'
    else:
        dl_html = '<div class="x-rows x-dl">' + "".join(
            f'<a class="x-row x-hue" style="--h:{c["hue"]}" href="{c["url"]}"><span class="x-n">{ICON_CARDS.replace("<svg ", "<svg width=16 height=16 ")}</span>'
            f'<span class="x-head"><b>{esc(c["name"])}</b><small style="-webkit-line-clamp:3">{esc(c["assessment"])}</small></span></a>' for c in now if c["assessment"]) + "</div>"
    if dl or any(c["assessment"] for c in now):
        me.append(f'<div class="x-me-c x-list"><span class="x-kick"><span>מטלות ומבחנים</span></span>{dl_html}</div>')
    body = [hero, '<div class="x-now"><section id="x-prep" hidden></section>' + (f'<div class="x-me n1">{me[0]}</div>' if me else "") + "</div>"]

    # 2. courses of the current semester: equal cards, newest-updated first
    body.append(sec(f"הקורסים שלי · {current}", len(now)))
    body.append('<div class="x-courses">' + "".join(course_tile(c, i == 0) for i, c in enumerate(now)) + "</div>")

    # 3. recently added summaries
    recent = sorted(summaries, key=lambda s: (s["updated"], str(s["rel"])), reverse=True)[:5]
    body.append(sec("נוסף לאחרונה", len(recent)))
    body.append('<div class="x-rows x-recent">' + "".join(row_for(s) for s in recent) + "</div>")

    for sem in sems[1:]:
        body.append(sec(sem, len(by_sem[sem])) + '<div class="x-courses">' + "".join(course_tile(c) for c in by_sem[sem]) + "</div>")
    concepts_href = now[0]["url"] + "#p-concepts"
    html_ = page("סיכומי לימודים", "", "\n".join(body), "<b>סיכומי לימודים</b> · רייכמן",
                 kind="home", concepts_href=concepts_href)
    html_ = home_rail(html_, courses, "", "index.html")
    if any(c.get("nav2") for c in courses.values()):
        html_ = html_.replace("</body>", prep_tag("", courses=courses.values()) + align_tag("") + "\n</body>", 1)
    (OUT / "index.html").write_text(html_, encoding="utf-8")


def home_rail(html_, courses, root, u):
    """The home page and the "יישור קו" page get the same rail and buttons as the course pages."""
    on = [c for c in courses.values() if c.get("nav2")]
    if not on:
        return html_
    d = {"c": {"name": "", "s": "", "g": "book", "h": 0, "lect": "", "u": "index.html", "links": []},
         "rail": on[0]["nav2"]["rail"], "units": [], "loose": [], "order": [], "pages": [],
         "glyphs": on[0]["nav2"]["glyphs"]}
    data = json.dumps(d, ensure_ascii=False).replace("</", "<\\/")
    html_ = html_.replace("</head>", NAV2_HEAD.format(root=root, crs=json.dumps("home"), course="false") + "</head>", 1)
    return html_.replace("</body>", f'<script id="x2-data" type="application/json">{data}</script>'
                                    f'<script src="{root}nav2.js" data-root="{root}" data-page="home" data-u="{u}"></script>\n</body>', 1)


def align_tag(root, c=None, courses=()):
    """The private "יישור קו" (site-assets/align.js). With a course: its card at the top of the course tree."""
    if not FIREBASE_CONFIG:
        return ""
    nfc = lambda x: unicodedata.normalize("NFC", x).strip()
    urls = json.dumps({nfc(x["dir"][1]): x["url"] for x in courses}, ensure_ascii=False)
    return (f'<script src="{root}align.js" defer data-align data-root="{root}" data-course="{esc(nfc(c["dir"][1]) if c else "")}"'
            + (f' data-urls="{esc(urls)}"' if courses else "") + "></script>")


def write_align(courses):
    """board/: the status of every course (יישור קו) and the semester calendar, on one page (יועד 23.12).
    An empty shell: the content comes from Firestore and only the owner may read it (site-assets/align.js)."""
    if not FIREBASE_CONFIG:
        return
    html_ = page("יישור קו · סיכומי לימודים", "../", '<div class="al" id="x-align"><p class="al-msg">טוען…</p></div>',
                 crumbs("../", ("יישור קו", None)), kind="board", concepts_href="../index.html")
    html_ = html_.replace('<body class="', '<body class="al-page-x ', 1).replace("</head>", '<link rel="stylesheet" href="../align.css">\n</head>', 1)
    html_ = home_rail(html_, courses, "../", "board/index.html").replace("</body>", align_tag("../", courses=courses.values()) + "\n</body>", 1)
    (OUT / "board").mkdir(exist_ok=True)
    (OUT / "board" / "index.html").write_text(html_, encoding="utf-8")
    for f in ("align.js", "align.css"):
        shutil.copy2(ASSETS / f, OUT / f)
    (OUT / "fonts").mkdir(exist_ok=True)
    for f in ASSETS.glob("*.woff2"):
        shutil.copy2(f, OUT / "fonts" / f.name)


def write_search(summaries):
    entries, texts, seen = [], [], set()
    for s in summaries:
        u, cc = su(s), s["course"]
        c, st, ic = cc["name"], short_title(s), course_icon(cc)
        if c not in seen:
            seen.add(c)
            entries.append({"t": c, "x": cc["lecturer"], "c": c, "u": cc["url"], "k": "course", "l": "קורס", "g": "course", "i": ic})
        entries.append({"t": st, "x": s["meta"].get("title", "") if s["kind"] == "reading" else s["gist"][:320],
                        "c": c, "u": u, "k": "lesson" if s["kind"] == "page" else s["kind"], "l": kind_label(s), "g": "sum"})
        if s["kind"] == "page":   # עמוד קורס חוזר על תוכן הסיכומים: רק שורה אחת בחיפוש
            continue
        for t in s["topics"]:
            entries.append({"t": t["title"], "x": t["gist"], "s": st, "c": c, "u": f"{u}#{t['id']}", "k": "lesson", "l": "נושא", "g": "topic"})
        for k in s["concepts"]:
            entries.append({"t": k["term"], "x": k["def"][:600], "e": k["en"], "s": st, "c": c, "u": f"{u}#{k['id']}", "k": "concept", "l": "מושג", "g": "concept"})
        for t in s["tools"]:
            entries.append({"t": t["title"], "x": "", "s": st, "c": c, "u": f"{u}#{t['id']}", "k": "combined", "l": "כלי", "g": "topic"})
        tnames = {t["id"]: t["title"] for t in s["topics"]}
        for f in figures(s["text"]):
            e = {"t": f["cap"] or f["note"][:80], "x": f["note"][:400], "s": st, "c": c, "u": f"{u}#{f['id']}", "k": "fig",
                 "l": {"table": "טבלה", "chart": "גרף", "image": "תמונה", "diagram": "תרשים"}[f["kind"]], "g": "fig", "f": f["kind"]}
            if f["topic"] in tnames:
                e["s"] = f"{st} › {tnames[f['topic']]}"
            data = base64.b64decode(f["img"][1]) if "img" in f else svg_file(f["svg"]) if "svg" in f else None
            if data:
                ext = ("jpg" if f["img"][0] == "jpeg" else f["img"][0].split("+")[0]) if "img" in f else "svg"
                name = hashlib.sha1(data).hexdigest()[:14] + "." + ext
                (OUT / "figs").mkdir(exist_ok=True)
                (OUT / "figs" / name).write_bytes(data)
                e["m"] = "figs/" + name
            elif "table" in f:
                e["h"] = f["table"]
            entries.append(e)
        for tid, title, body in section_texts(s["text"]):
            texts.append([f"{u}#{tid}" if tid else u, title or st, st, c, body])
    (OUT / "search.json").write_text(json.dumps(entries, ensure_ascii=False), encoding="utf-8")
    (OUT / "search-text.json").write_text(json.dumps(texts, ensure_ascii=False), encoding="utf-8")


PRIVACY_BODY = """<section class="x-priv">
<h1>מה נשמר עליך ולמה</h1>
<p>הכניסה לאתר היא עם חשבון Google. אין רשימת מורשים: כל מי שנכנס יכול לקרוא הכול.</p>
<h2>מה נשמר</h2>
<ul><li>השם, כתובת המייל ותמונת הפרופיל מחשבון Google שלך.</li>
<li>מתי נכנסת בפעם הראשונה ובפעם האחרונה, כמה ימים ביקרת, ומאיזה סוג מכשיר (מחשב או טלפון).</li>
<li>אילו סיכומים פתחת, מתי, וכמה זמן בערך קראת בכל אחד.</li>
<li>עד איזה חלק של כל סיכום גללת (באחוזים), ובאיזו שעה עגולה ביום קראת.</li>
<li>הנושאים שסימנת "נלמד ✓".</li></ul>
<h2>מה לא נשמר</h2>
<ul><li>מה שהקלדת בחיפוש.</li><li>מיקום או כתובת IP.</li><li>הסיסמה שלך. הכניסה נעשית אצל Google, והאתר לא רואה אותה.</li></ul>
<h2>למה</h2>
<ul><li><b>בשבילך:</b> ההתקדמות שלך נשמרת בחשבון, ולכן היא אותה התקדמות במחשב ובטלפון.</li>
<li><b>בשביל בעל האתר:</b> לראות אילו סיכומים באמת משמשים אנשים, כדי לדעת במה להשקיע.</li></ul>
<h2>מי רואה</h2>
<p>רק אתה ובעל האתר. משתמשים אחרים לא רואים שום דבר עליך. הנתונים נשמרים בשירות Firebase של Google.</p>
<h2>מחיקה</h2>
<p>בכל רגע אפשר למחוק את כל מה שנשמר עליך: לוחצים על העיגול עם האות שלך בסרגל העליון, ואז "מחיקת הנתונים שלי".</p>
</section>"""


def write_account_pages(summaries):
    """Login assets, the owner's back dashboard and the 'what is stored' page (only with Firebase configured)."""
    if not FIREBASE_CONFIG:
        return
    for f in ("auth.js", "admin.js", "slides.js", "slides.css"):
        shutil.copy2(ASSETS / f, OUT / f)
    for f in ASSETS.glob("admin-*.js"):          # לשוניות נוספות בדשבורד (למשל admin-agent.js)
        shutil.copy2(f, OUT / f.name)
    # רשימת כל הסיכומים לדשבורד: כדי להראות גם סיכומים שאף אחד לא פתח, ואחוז נושאים שנלמדו
    index = [{"u": su(s), "t": full_title(s), "c": s["course"]["name"], "k": s["kind"], "n": len(s["topics"])} for s in summaries]
    (OUT / "admin-index.json").write_text(json.dumps(index, ensure_ascii=False), encoding="utf-8")
    root = "../"
    (OUT / "privacy").mkdir(exist_ok=True)
    (OUT / "privacy" / "index.html").write_text(
        page("מה נשמר עליך · סיכומים", root, PRIVACY_BODY, crumbs(root, ("מה נשמר עליך", "")), open_page=True), encoding="utf-8")
    (OUT / "admin").mkdir(exist_ok=True)
    body = '<h1>דשבורד</h1><div id="x-admin"><p class="x-adm-state">טוען…</p></div>'
    tail = f'<script type="module" src="{root}admin.js" data-x-admin data-root="{root}"></script>'
    (OUT / "admin" / "index.html").write_text(
        page("דשבורד · סיכומים", root, body, crumbs(root, ("דשבורד", "")), tail=tail), encoding="utf-8")


def write_pwa(summaries, courses):
    for f in ("icon-192.png", "icon-512.png", "apple-touch-icon.png"):
        if (ASSETS / f).exists():
            shutil.copy2(ASSETS / f, OUT / f)
    if (ASSETS / "agent.html").exists():   # לוח המחוונים של סוכן הלימודים (מתעדכן מהמק), דף לא מקושר
        (OUT / "agent").mkdir(exist_ok=True)
        shutil.copy2(ASSETS / "agent.html", OUT / "agent" / "index.html")
    manifest = {"name": "סיכומי לימודים", "short_name": "סיכומים", "lang": "he", "dir": "rtl",
                "start_url": "./", "scope": "./", "display": "standalone",
                "background_color": "#F5F3FB", "theme_color": "#5A3EA6",
                "icons": [{"src": "icon-192.png", "sizes": "192x192", "type": "image/png"},
                          {"src": "icon-512.png", "sizes": "512x512", "type": "image/png", "purpose": "any maskable"}]}
    (OUT / "manifest.webmanifest").write_text(json.dumps(manifest, ensure_ascii=False, indent=1), encoding="utf-8")
    files = ["./", "index.html", "site.css", "x.css", "site.js", "search.json", "search-text.json", "manifest.webmanifest"]
    files += [c["url"] for c in courses.values()] + [url(*s["rel"].parts) for s in summaries]
    h = hashlib.sha1()
    for p in sorted(OUT.rglob("*")):
        if p.is_file():
            h.update(p.name.encode()); h.update(p.read_bytes())
    digest = h.hexdigest()[:10]
    sw = f"""const CACHE='sum-{digest}';
const FILES={json.dumps(files, ensure_ascii=False)};
self.addEventListener('install',e=>{{e.waitUntil(caches.open(CACHE).then(c=>Promise.all(FILES.map(u=>fetch(u,{{cache:'reload'}}).then(r=>r.ok?c.put(u,r):null).catch(()=>null)))).then(()=>self.skipWaiting()));}});
self.addEventListener('activate',e=>{{e.waitUntil(caches.keys().then(ks=>Promise.all(ks.filter(k=>k!==CACHE&&k!=='x-decks').map(k=>caches.delete(k)))).then(()=>self.clients.claim()));}});
self.addEventListener('fetch',e=>{{if(e.request.method!=='GET')return;
  e.respondWith(fetch(e.request,{{cache:'no-cache'}}).then(r=>{{const copy=r.clone();caches.open(CACHE).then(c=>c.put(e.request,copy));return r;}})
    .catch(()=>caches.match(e.request,{{ignoreSearch:true}}).then(r=>r||caches.match('index.html'))));}});
"""
    (OUT / "sw.js").write_text(sw, encoding="utf-8")
    (OUT / "robots.txt").write_text("User-agent: *\nDisallow: /\n", encoding="utf-8")
    (OUT / ".nojekyll").write_text("")


# ---------------------------------------------------------------- navigation v2 (pilot, behind a flag)
# The approved course/lesson navigation: a narrow course rail + the course tree on the right, content
# centred in the rest; on a phone a bottom position bar + a sheet with the same tree.
# Off by default. Turn it on per course:  NAV2=SQL python3 .github/build_site.py . _site   (or NAV2=all)
# Front end: site-assets/nav2.js + nav2.css. Spec: project memory site-nav-spec.md.
NAV2 = [k.strip() for k in os.environ.get("NAV2", "").split(",") if k.strip()]

# closed glyph library: one line language (24 grid, one stroke width, round ends, no fill, no emoji)
GLYPHS = {
    "db": '<ellipse cx="12" cy="6" rx="7" ry="2.8"/><path d="M5 6v6c0 1.5 3.1 2.8 7 2.8s7-1.3 7-2.8V6M5 12v6c0 1.5 3.1 2.8 7 2.8s7-1.3 7-2.8v-6"/>',
    "grid": '<rect x="4" y="4" width="16" height="16" rx="3.5"/><path d="M12 4v16M4 12h16"/><circle cx="8" cy="8" r=".6" fill="currentColor"/><circle cx="16" cy="16" r=".6" fill="currentColor"/>',
    "globe": '<circle cx="12" cy="12" r="8.5"/><path d="M3.5 12h17M12 3.5c2.5 2.3 3.8 5.1 3.8 8.5s-1.3 6.2-3.8 8.5c-2.5-2.3-3.8-5.1-3.8-8.5S9.5 5.8 12 3.5z"/>',
    "atom": '<circle cx="12" cy="12" r="1.2" fill="currentColor"/><ellipse cx="12" cy="12" rx="9" ry="3.5"/><ellipse cx="12" cy="12" rx="9" ry="3.5" transform="rotate(60 12 12)"/><ellipse cx="12" cy="12" rx="9" ry="3.5" transform="rotate(120 12 12)"/>',
    "spark": '<path d="M10 4.5l1.5 4 4 1.5-4 1.5-1.5 4-1.5-4-4-1.5 4-1.5zM17.5 14l.8 2.2 2.2.8-2.2.8-.8 2.2-.8-2.2-2.2-.8 2.2-.8z"/>',
    "gov": '<path d="M4 9.5 12 4.5l8 5M5 9.5h14M7 12.5v4.5M12 12.5v4.5M17 12.5v4.5M5 19.5h14"/>',
    "chart": '<path d="M4.5 4.5v15h15"/><path d="m8 15 3.5-4 3 2.5 4-5.5"/>',
    "book": '<path d="M5 4.5h10a3 3 0 0 1 3 3v12H8a3 3 0 0 1-3-3z"/><path d="M5 16.5a3 3 0 0 1 3-3h10"/>',
}
GLYPH_DEFAULTS = [("SQL", "SQL", "db"), ("משחקים", "משחקים", "grid"), ("סין", "סין", "globe"), ("גרעינ", "גרעין", "atom"),
                  ("בינה מלאכותית", "AI", "spark"), ("מחקר", "מחקר", "gov"), ("נתונים", "נתונים", "chart")]


# ---------------------------------------------------------------- assignments (מטלות ועבודות)
# One file per assignment: <course>/סיכומים/מטלות/<id>.md, front matter (title, id, due YYYY-MM-DD, weight,
# group, guidelines = a PDF beside it, moodle, fetched) and a short markdown body. A reading joins an
# assignment with meta "assignment": "<id>". The tree shows a group "מטלות ועבודות" (יועד 18.12).
def parse_tasks(key):
    d = SRC / key[0] / key[1] / "סיכומים" / "מטלות"
    out = []
    if not d.is_dir():
        return out
    for f in sorted(d.glob("*.md")):
        m = re.match(r"---\s*\n(.*?)\n---\s*\n?(.*)", f.read_text(encoding="utf-8"), re.S)
        if not m:
            print(f"::warning::{f.relative_to(SRC)}: no front matter, skipped")
            continue
        fm = {}
        for line in m.group(1).splitlines():
            if ":" in line:
                k, v = line.split(":", 1)
                fm[k.strip()] = v.strip()
        g = fm.get("guidelines", "")
        out.append({"id": fm.get("id") or f.stem, "fm": fm, "body": m.group(2), "title": fm.get("title") or f.stem,
                    "due": fm.get("due", ""), "rel": f.relative_to(SRC).with_suffix(".html"),
                    "pdf": (d / g).relative_to(SRC) if g and (d / g).is_file() else None, "reads": []})
    return out


def pdf_page_images(rel):
    """The guidelines PDF as page images beside it in the site (shown in an in-site window, also on iPhone).
    Needs pypdfium2 + Pillow (installed in pages.yml); without them the window falls back to the PDF itself."""
    try:
        import pypdfium2
    except ImportError:
        print(f"::warning::pypdfium2 missing: {rel} will be shown as a PDF, not as page images")
        return []
    dst = OUT / rel
    dst.parent.mkdir(parents=True, exist_ok=True)
    out = []
    try:
        doc = pypdfium2.PdfDocument(str(SRC / rel))
        for i in range(len(doc)):
            name = f"{rel.stem}.p{i + 1}.png"
            doc[i].render(scale=2).to_pil().convert("L").save(dst.parent / name, optimize=False)
            out.append(url(*rel.parent.parts, name))
    except Exception as e:
        print(f"::warning::{rel}: page images failed ({e})")
        return []
    return out


def md_inline(s):
    return re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", esc(s))


def md_html(body):
    """The small markdown of an assignment file: ## headings, - lists, paragraphs."""
    out, items = [], []
    def flush():
        if items:
            out.append("<ul>" + "".join(f"<li>{md_inline(i)}</li>" for i in items) + "</ul>")
            items.clear()
    for line in body.splitlines():
        s = line.strip()
        if s.startswith("- "):
            items.append(s[2:])
            continue
        flush()
        if s.startswith("## "):
            out.append(f'<h2 class="x2-gl">{md_inline(s[3:])}</h2>')
        elif s:
            out.append(f"<p>{md_inline(s)}</p>")
    flush()
    return "\n".join(out)


def nav2_task(t):
    kids = ([{"u": url(*guide_rel(t).parts), "k": "guide", "tag": "PDF", "t": "הנחיות המטלה", "parts": [], "tot": 0, "upd": ""}]
            if t["pdf"] else [])
    kids += [nav2_unit(r) for r in t["reads"]]
    return {"u": url(*t["rel"].parts), "k": "task", "n": "", "tag": "מטלה", "t": t["fm"].get("short") or t["title"].split(":")[0],
            "due": t["due"], "w": t["fm"].get("weight", ""), "tot": 0, "upd": t["fm"].get("fetched", ""), "parts": [], "kids": kids}


def write_task(c, t):
    root = rel_root(t["rel"])
    from_here = lambda target: root + url(*target.parts)
    fm = t["fm"]
    facts = []
    if re.fullmatch(r"\d{4}-\d{2}-\d{2}", t["due"]):
        d = datetime.date.fromisoformat(t["due"])
        facts.append(f'<span class="x-days" data-x-date="{t["due"]}"><b>·</b><small></small></span>'
                     f'<span><b>{d.day}.{d.month}.{d.year}</b>{" · " + esc(fm["due-note"]) if fm.get("due-note") else ""}</span>')
    for k, lab in (("weight", "משקל"), ("kind", "מה"), ("group", "הקבוצה שלי")):
        if fm.get(k):
            facts.append(f'<span>{lab}: <b>{esc(fm[k])}</b></span>')
    hero = (f'<section class="hero x2-hero"><p class="course">{esc(c["name"])} · מטלה</p>'
            f'<h1 class="title">{esc(t["title"])}</h1><div class="meta x2-tfacts">{"".join(facts)}</div></section>')
    links = []
    if t["pdf"]:
        links.append(f'<a class="x-row" href="{from_here(guide_rel(t))}"><span class="x-pill">PDF</span>'
                     f'<span class="x-head"><b>הנחיות המטלה</b><small>{esc(fm.get("guidelines-note", "הקובץ מאתר הקורס"))}</small></span></a>')
    if fm.get("moodle"):
        links.append(f'<a class="x-row" href="{esc(fm["moodle"])}" target="_blank" rel="noopener"><span class="x-pill">Moodle</span>'
                     f'<span class="x-head"><b>המטלה באתר הקורס</b><small>{"נשלף ב-" + esc(fm["fetched"]) if fm.get("fetched") else ""}</small></span></a>')
    reads = "".join(f'<a class="x-row" href="{link_from({"rel": t["rel"]}, r)}" {track(r)}><span class="x-pill rd">קריאה</span>'
                    f'<span class="x-head"><b>{esc(lesson_label(r))}</b><small>{esc(r["meta"].get("title", ""))}</small></span></a>'
                    for r in t["reads"])
    body = (hero + '<section class="pane on" id="p-task">'
            + (f'<div class="x-rows">{"".join(links)}</div>' if links else "")
            + (f'<h2 class="x2-gl">המקורות של המטלה <span class="x-c">{len(t["reads"])}</span></h2><div class="x-rows">{reads}</div>' if reads else "")
            + f'<div class="x2-tbody">{md_html(t["body"])}</div></section>')
    tail = ""
    if c.get("nav2"):
        tail = (f'<script id="x2-data" type="application/json">{nav2_data(c)}</script>'
                f'<script src="{root}nav2.js" data-root="{root}" data-page="task" data-u="{url(*t["rel"].parts)}"></script>' + align_tag(root, c))
    html_ = page(f'{t["title"]} · {c["name"]}', root, body, crumbs(root, (c["name"], root + c["url"]), (t["title"], None)), kind="course",
                 hue=c["hue"], course=c["name"], tail=tail, og_desc=strip_tags(t["body"])[:160])
    if c.get("nav2"):
        html_ = html_.replace("</head>", NAV2_HEAD.format(root=root, crs=json.dumps(c["url"]), course="false") + "</head>", 1)
    dst = OUT / t["rel"]
    dst.parent.mkdir(parents=True, exist_ok=True)
    dst.write_text(html_, encoding="utf-8")
    if t["pdf"]:
        shutil.copy2(SRC / t["pdf"], OUT / t["pdf"])
        write_guide(c, t)


def guide_rel(t):
    return t["rel"].with_name(t["rel"].stem + "_הנחיות.html")


def write_guide(c, t):
    """The guidelines as a page of the site: the PDF pages as content cards, the tree beside them (יועד 18.12)."""
    rel = guide_rel(t)
    root = rel_root(rel)
    pdf = root + url(*t["pdf"].parts)
    n = len(t["pages"])
    hero = (f'<section class="hero x2-hero"><p class="course">{esc(c["name"])} · מטלה</p>'
            f'<h1 class="title">הנחיות המטלה</h1><div class="meta x2-tfacts"><span>{esc(t["title"])}</span>'
            + (f'<span>{n} עמודים</span>' if n else "")
            + f'<a class="x2-gdl" href="{pdf}" download>הורדת PDF</a></div></section>')
    if n:
        cards = "".join(f'<figure class="x2-gpage" id="pg-{i}"><img src="{root + u}" alt="עמוד {i} מתוך {n}" loading="{"eager" if i < 3 else "lazy"}">'
                        f'<figcaption>עמוד {i}</figcaption></figure>' for i, u in enumerate(t["pages"], 1))
    else:
        cards = f'<div class="x2-gpage x2-gframe"><iframe src="{pdf}#view=FitH" title="הנחיות המטלה"></iframe></div>'
    note = f'<p class="x2-gnote">{esc(t["fm"]["guidelines-note"])}</p>' if t["fm"].get("guidelines-note") else ""
    body = hero + f'<section class="pane on" id="p-guide">{note}<div class="x2-gpages">{cards}</div></section>'
    tail = ""
    if c.get("nav2"):
        tail = (f'<script id="x2-data" type="application/json">{nav2_data(c)}</script>'
                f'<script src="{root}nav2.js" data-root="{root}" data-page="task" data-u="{url(*rel.parts)}"></script>' + align_tag(root, c))
    html_ = page(f'הנחיות · {t["title"]} · {c["name"]}', root, body,
                 crumbs(root, (c["name"], root + c["url"]), (t["title"], root + url(*t["rel"].parts)), ("הנחיות", None)),
                 kind="course", hue=c["hue"], course=c["name"], tail=tail)
    if c.get("nav2"):
        html_ = html_.replace("</head>", NAV2_HEAD.format(root=root, crs=json.dumps(c["url"]), course="false") + "</head>", 1)
    (OUT / rel).write_text(html_, encoding="utf-8")


def nav2_on(c):
    return bool(NAV2) and ("all" in NAV2 or any(k in c["name"] or k in c["dir"][1] for k in NAV2))


def glyph_svg(name):
    return ('<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" '
            f'stroke-linejoin="round" aria-hidden="true">{GLYPHS.get(name, GLYPHS["book"])}</svg>')


def course_mark(c):
    """(one-word abbreviation, glyph name) from the profile (קיצור / סמליל), else a keyword guess, else the first word."""
    hit = next(((s, g) for k, s, g in GLYPH_DEFAULTS if k in c["name"] or k in c["dir"][1]), None)
    short = c.get("short") or (hit[0] if hit else c["name"].split()[0])
    glyph = c.get("glyph") if c.get("glyph") in GLYPHS else (hit[1] if hit else "book")
    return short[:6], glyph


PANE_ORDER = {"p-overview": 0, "p-content": 1, "p-cmds": 2}


def nav2_parts(s):
    """The parts of one summary as tree rows: (pane id, label, icon, count text, level-3 items)."""
    text = s["text"]
    starts = [(m.start(), m.group(1)) for m in re.finditer(r'<section class="pane" id="([^"]+)"', text)]
    def pane_at(pos):
        cur = None
        for st, pid in starts:
            if st < pos:
                cur = pid
        return cur
    flash_pane = {m.group(1): pane_at(m.start()) for m in re.finditer(r'<div class="flash" id="([^"]+)"', text)}
    tabs = dict(s["tabs"])
    out = []
    for pid, label in sorted(s["tabs"], key=lambda x: PANE_ORDER.get(x[0], 9)):
        if s["kind"] == "reading" and pid in ("p-source", "p-extract", "p-lesson"):
            continue   # a reading has two rows only: the brief holds source, extracts and the link to the lesson (יועד 16.12)
        topics = [[t["id"], t["title"], t["n"]] for t in s["topics"] if t["pane"] == pid]
        if pid == "p-overview":
            cs = [[k["id"], k["term"], k["en"]] for k in s["concepts"] if flash_pane.get(k["id"]) == pid]
            out.append({"p": pid, "t": "בריף" if s["kind"] == "reading" else "עיקרי השיעור", "ic": "brief", "n": "", "it": [], "kind": "c"})   # the brief: no level 3 (יועד 16.12)
        elif pid == "p-cmds":
            cmds = nav2_commands(text)
            out.append({"p": pid, "t": "פקודות", "ic": "code", "n": str(len(cmds)) if cmds else "", "it": cmds, "kind": "k"})
        else:
            out.append({"p": pid, "t": tabs.get(pid) or label, "ic": "list", "n": f"{len(topics)} פרקים" if topics else "", "it": topics, "kind": "s"})
    return out


def nav2_cmd_section(text):
    m = re.search(r'(<section class="pane" id="p-cmds"[^>]*>)(.*?)(</section>)', text, re.S)
    return m


def nav2_commands(text):
    m = nav2_cmd_section(text)
    if not m:
        return []
    body = re.search(r"<tbody>(.*?)</tbody>", m.group(2), re.S)
    rows = re.findall(r"<tr[^>]*>(.*?)</tr>", body.group(1) if body else m.group(2), re.S)
    out = []
    for i, r in enumerate(rows, 1):
        td = re.search(r"<td[^>]*>(.*?)</td>", r, re.S)
        if td:
            out.append([f"x2k-{i}", strip_tags(td.group(1)).strip()])
    return out


def syllabus_links():
    """Course folder -> the official syllabus PDF on the university's site. The page shows the copy kept
    with the lecture decks (Firestore, after sign-in, slides.js); this address, which downloads a file, is the fallback."""
    try:
        links = json.loads((ASSETS / "syllabus.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return {k: u for k, u in links.items() if u.startswith("https://")}


def lesson_dates():
    """{course folder: {lesson number: ISO date}}. The study agent writes the file from the calendar: numbers and dates only, no hours."""
    try:
        return json.loads((ASSETS / "lesson-dates.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def iso_date(text):
    """'2026-12-21' / '21.12.2026' -> ISO; anything else -> ''."""
    m = re.match(r"\s*(\d{4})-(\d\d)-(\d\d)", text or "")
    if m:
        return "-".join(m.groups())
    m = re.match(r"\s*(\d{1,2})\.(\d{1,2})\.(\d{4})\s*$", text or "")
    return f"{m.group(3)}-{int(m.group(2)):02d}-{int(m.group(1)):02d}" if m else ""


def nav2_schedule(c):
    """Lessons of the course that have no summary: [{n, d, t}]. The browser splits them into past and future by today's date."""
    done = [l["range"] for l in c["lessons"] if l["range"]]
    topic = {}
    for rng, _, title in c["planned"]:
        for k in range(rng[0], rng[1] + 1) if rng else ():
            topic[k] = title
    dates = {int(k): v for k, v in c["ldates"].items()}
    # "[בלי סיכום]" in the profile line (a simulation, student presentations): x = nothing to summarize, not a missing summary (יועד 30.12)
    out = []
    for k in sorted(dates):
        if not any(a <= k <= b for a, b in done):
            t = topic.get(k, "")
            out.append({"n": k, "d": dates[k], "t": t.replace("[בלי סיכום]", "").strip(), **({"x": 1} if "[בלי סיכום]" in t else {})})
    return out


def lesson_day(c, l):
    """The day a summarized lesson took (or will take) place: from the summary itself, otherwise from the calendar."""
    return iso_date(l["meta"].get("date")) or (c["ldates"].get(str(l["range"][1]), "") if l["range"] else "")


def prep_tag(root, c=None, courses=()):
    """The private preparation box. The content comes from Firestore and only the owner may read it (site-assets/prep.js)."""
    if not FIREBASE_CONFIG:
        return ""
    nfc = lambda x: unicodedata.normalize("NFC", x).strip()
    hues = json.dumps({nfc(x["dir"][1]): x["hue"] for x in ([c] if c else courses)}, ensure_ascii=False)
    return f'<script src="{root}prep.js" defer data-prep data-root="{root}" data-course="{esc(nfc(c["dir"][1]) if c else "")}" data-hues="{esc(hues)}"></script>'


def nav2_unit(s):
    tag = kind_label(s) if s["kind"] in ("practice", "reading", "combined", "page") else ""
    n = num(s["range"]).replace("<bdi dir=\"ltr\">", "").replace("</bdi>", "") if s["kind"] == "lesson" and s["range"] else ""
    return {"u": su(s), "k": s["kind"], "n": n, "tag": tag, "t": short_title(s) if s["kind"] != "reading" else lesson_label(s),
            "tot": s["learned"], "upd": s["updated"], "parts": nav2_parts(s)}


def nav2_course_commands(c):
    f = SRC / c["dir"][0] / c["dir"][1] / "סיכומים" / "_קורס" / "פקודות.html"
    if not f.exists():
        return ""
    m = re.search(r"<table>(.*?)</table>", f.read_text(encoding="utf-8"), re.S)
    if not m:
        return ""
    body = m.group(1).replace('href="../', 'href="' + quote("סיכומים") + "/")
    return f'<table class="dt x2-cmdt">{body}</table>'


def nav2_prepare(courses):
    """Per course: the tree data (embedded in every page of the course) and the study order."""
    ordered = sorted(courses.values(), key=lambda c: (semester_key(c["dir"][0]), c["dir"][1]))
    rail = []
    for c in ordered:
        short, glyph = course_mark(c)
        c["mark"] = (short, glyph)
        rail.append({"name": c["name"], "s": short, "g": glyph, "h": c["hue"], "u": c["url"]})
    for c in ordered:
        if not nav2_on(c):
            continue
        units, order = [], []
        for x in c["combined"]:
            units.append(dict(nav2_unit(x), kids=[]))
            order.append(su(x))
        for l in c["lessons"]:
            kids = [nav2_unit(r) for r in l["practs"] + l["reads"]]
            units.append(dict(nav2_unit(l), kids=kids, d=lesson_day(c, l)))
            order += [su(l)] + [k["u"] for k in kids]
        loose = [nav2_unit(r) for r in c["practices"] + c["readings"] if not r.get("home") and not r.get("task")]
        tasks = [nav2_task(t_) for t_ in c["tasks"]]
        for t_ in tasks:
            order += [t_["u"]] + [k["u"] for k in t_["kids"] if k["k"] != "file" and k["u"] not in order]
        order += [k["u"] for k in loose]
        n_concepts = sum(len(x["concepts"]) for x in c["items"] if x["kind"] != "page")
        c["cmd_table"] = nav2_course_commands(c)
        # the syllabus replaced the "סקירת הקורס" row (יועד 23.12); the course page itself still opens from the course rail
        links = [{"id": "p-syl", "t": "סילבוס הקורס", "ic": "doc", "n": "PDF"}] if c["syllabus"] else []
        if n_concepts:
            links.append({"id": "p-concepts", "t": "מילון הקורס", "ic": "az", "n": str(n_concepts)})
        if c["cmd_table"]:
            links.append({"id": "p-cmds", "t": "דף הפקודות המצטבר", "ic": "code"})
        short, glyph = c["mark"]
        c["nav2"] = {"c": {"name": c["name"], "s": short, "g": glyph, "h": c["hue"], "lect": c["lecturer"], "u": c["url"],
                           "links": links},
                     "rail": rail, "units": units, "sched": nav2_schedule(c), "loose": loose, "order": order, "pages": [nav2_unit(x) for x in c["pages"]], "tasks": tasks,
                     "glyphs": {r["g"]: GLYPHS.get(r["g"], GLYPHS["book"]) for r in rail}}
    for f in ("nav2.js", "nav2.css", "prep.js"):
        shutil.copy2(ASSETS / f, OUT / f)


# the head script: entering a course (its page, or arriving from outside it) always opens the tree (יועד 16.12)
NAV2_HEAD = """<link rel="stylesheet" href="{root}nav2.css">
<script>try{{var h=document.documentElement;h.classList.add('x2');var k={crs},l=sessionStorage.getItem('x2-crs');sessionStorage.setItem('x2-crs',k);if({course}||l!==k)localStorage.setItem('x2-fold','0');if(localStorage.getItem('x2-fold')==='1')h.classList.add('x2-fold');if(localStorage.getItem('x2-fs')!=='m')h.classList.add('x2-fs-s');}}catch(e){{}}</script>
"""


def nav2_summary(s, text):
    m = nav2_cmd_section(text)
    if m:
        i = [0]
        def tr(mm):
            i[0] += 1
            return f'<tr id="x2k-{i[0]}"'
        tbody = re.sub(r"<tbody>(.*?)</tbody>", lambda b: "<tbody>" + re.sub(r"<tr(?=[\s>])", tr, b.group(1)) + "</tbody>", m.group(2), flags=re.S)
        text = text[:m.start(2)] + tbody + text[m.end(2):]
    return text.replace("</head>", NAV2_HEAD.format(root=rel_root(s["rel"]), crs=json.dumps(s["course"]["url"]), course="false") + "</head>", 1)


def nav2_data(c):
    return json.dumps(c["nav2"], ensure_ascii=False).replace("</", "<\\/")


def nav2_script(s, root):
    return (f'<script id="x2-data" type="application/json">{nav2_data(s["course"])}</script>'
            f'<script src="{root}nav2.js" data-root="{root}" data-page="summary" data-u="{su(s)}"></script>' + align_tag(root, s["course"]))


def nav2_course(c):
    root = "../../"
    here = lambda s: url(*s["rel"].parts[2:])
    hero = (f'<section class="hero x2-hero"><p class="course">{esc(c["semester"])}{" · " + esc(c["lecturer"]) if c["lecturer"] else ""}</p>'
            f'<h1 class="title">{esc(c["name"])}</h1><div class="meta"><span>{count_line(c)}</span>'
            f'<span class="x2-cprog" data-x2-prog></span></div></section>')
    dl = deadline_rows(c)
    ov = ('<div class="x2-nextl" id="x2-nextl" hidden></div><section id="x-prep" hidden></section>'
          '<a class="x2-cont" id="x2-cont" href="#" hidden><span class="x2-cont-t"><small>להמשיך מאיפה שעצרת</small><b></b><em></em></span>'
          '<span class="x2-go">המשך</span></a>'
          '<h2 class="x2-gl" id="x2-new-h" hidden>חדש מאז הביקור הקודם</h2><div class="x2-list" id="x2-new" hidden></div>'
          '<h2 class="x2-gl">מועדים קרובים</h2>'
          + (f'<div class="x-rows x2-dl">{"".join(r for _, r in dl)}</div>' if dl else '<p class="x2-none">אין מועדים בפרופיל הקורס.</p>'))
    panes = [("ov", "עמוד הקורס", ov)]
    if c["syllabus"]:  # looks like the guidelines page of an assignment (write_guide); slides.js fills in the pages
        key = unicodedata.normalize("NFC", c["dir"][1]).strip() + "/_סילבוס"
        panes.append(("p-syl", "סילבוס הקורס",
                      f'<section class="hero x2-hero"><p class="course">{esc(c["name"])}</p><h1 class="title">סילבוס הקורס</h1>'
                      f'<div class="meta x2-tfacts"><span data-syl-n hidden></span><a class="x2-gdl" href="{esc(c["syllabus"])}" data-syl-dl>הורדת PDF</a></div></section>'
                      f'<div class="x2-gpages" data-syl="{esc(key)}"><p class="x2-none">טוען את הסילבוס…</p></div>'))
    concepts = [(x, k) for x in c["items"] if x["kind"] != "page" for k in x["concepts"]]
    if concepts:
        def card(x, k):
            return (f'<a class="x-term" href="{here(x)}#{k["id"]}" data-k="term" data-t="{esc(k["term"])}" data-en="{esc(k["en"])}" data-d="{esc(k["def"])}" data-s="{esc(k["src"] or kind_label(x))}">'
                    f'<b>{esc(k["term"])}</b>' + (f'<i>{esc(k["en"])}</i>' if k["en"] else "") +
                    f'<span>{esc(k["def"])}</span><small>{esc(k["src"] or kind_label(x))}</small></a>')
        groups, seen = [], {}
        for x, k in concepts:
            if id(x) not in seen:
                seen[id(x)] = len(groups)
                groups.append((x, []))
            groups[seen[id(x)]][1].append(k)
        rank = {u: n for n, u in enumerate(c["nav2"]["order"])}
        groups.sort(key=lambda g: rank.get(su(g[0]), 999))
        cards = "".join(
            f'<section class="x2-gg"><h3><a href="{here(x)}">{esc(kind_label(x))}</a><span>{esc(x["title"])}</span><em>{len(ks)}</em></h3>'
            f'<div class="x2-gr">{"".join(card(x, k) for k in sorted(ks, key=lambda k: k["term"]))}</div></section>' for x, ks in groups)
        panes.append(("p-concepts", "מילון הקורס",
                      f'<h2 class="x2-ph">מילון הקורס <span class="x-c">{len(concepts)}</span></h2>'
                      f'<div class="x-filter" data-for="x-gloss" role="toolbar" aria-label="סינון מושגים">'
                      f'<label class="x-search">{ICON_SEARCH}<input type="search" placeholder="חיפוש מושג או הגדרה" aria-label="חיפוש מושג"></label>'
                      f'<span class="x2-sort" role="group" aria-label="מיון"><button type="button" data-x2-sort="unit" aria-pressed="true">לפי שיעור</button><button type="button" data-x2-sort="az" aria-pressed="false">א׳–ב׳</button></span>'
                      f'<button type="button" class="x-btn" data-x-cards style="border-radius:999px">{ICON_CARDS.replace("<svg ", "<svg width=16 height=16 ")} חזרה בכרטיסיות</button></div>'
                      f'<div class="x-gloss x2-gloss" id="x-gloss">{cards}<div class="x-empty" hidden>לא נמצא מושג כזה</div></div>'))
    if c.get("cmd_table"):
        panes.append(("p-cmds", "דף הפקודות המצטבר", f'<h2 class="x2-ph">דף הפקודות המצטבר</h2><p class="x2-none">כל הפקודות לפי סדר הלימוד.</p>{c["cmd_table"]}'))
    tabs = "".join(f'<a href="#{pid}" role="tab" data-pane="{pid}">{label}</a>' for pid, label, _ in panes)
    body = hero + f'<div class="tabs" hidden><nav role="tablist">{tabs}</nav></div>' + "".join(
        f'<section class="pane" id="{pid}">{h}</section>' for pid, _, h in panes)
    tail = (f'<script id="x2-data" type="application/json">{nav2_data(c)}</script>'
            f'<script src="{root}nav2.js" data-root="{root}" data-page="course" data-u="{c["url"]}"></script>' + prep_tag(root, c) + align_tag(root, c))
    html_ = page(f'{c["name"]} · סיכומי לימודים', root, body, crumbs(root, (c["name"], None)), kind="course",
                 hue=c["hue"], concepts_href="#p-concepts", course=c["name"], tail=tail,
                 og_desc=strip_tags(" · ".join(x for x in (c["lecturer"], count_line(c)) if x)))
    html_ = html_.replace("</head>", NAV2_HEAD.format(root=root, crs=json.dumps(c["url"]), course="true") + "</head>", 1)
    dst = OUT / c["dir"][0] / c["dir"][1] / "index.html"
    dst.parent.mkdir(parents=True, exist_ok=True)
    dst.write_text(html_, encoding="utf-8")


if __name__ == "__main__":
    build()
