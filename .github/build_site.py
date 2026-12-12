#!/usr/bin/env python3
"""Build the summaries site from the summaries themselves.

Every summary made by the study-summaries skill carries <meta name="summary:*">
tags (course, course type, lesson, lecturer, sources...). This script reads
those tags and builds:
  * index.html            home page: current semester, recently added, search
  * <semester>/<course>/index.html   one page per course
  * a copy of every summary, with site navigation added to its existing top bar
  * search.json, manifest, service worker (offline + install on iPhone)

Only summaries in the new format (with summary:* tags) are published.
Your own files are never changed; only the output folder is written.

Usage: python3 .github/build_site.py [source_dir] [output_dir]
"""
import datetime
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
    for m in re.finditer(r'<div class="flash" id="([^"]+)"[^>]*>\s*<p class="t">(.*?)</p>', text, re.S):
        concepts.append({"id": m.group(1), "term": strip_tags(m.group(2))})
    tools = [{"id": m.group(1), "title": strip_tags(m.group(2))}
             for m in re.finditer(r'<div class="lessonhead" id="([^"]+)">(.*?)</div>', text, re.S)]
    hero = re.search(r'<ul class="chips"[^>]*>(.*?)</ul>', text, re.S)
    parts = [(m.group(1), strip_tags(m.group(2)), strip_tags(m.group(3)))
             for m in re.finditer(r'<a href="#([^"]+)"[^>]*><span class="n">(.*?)</span>(.*?)</a>', hero.group(1) if hero else "", re.S)]
    gist = re.search(r'<(?:p|div) class="gist">(.*?)</(?:p|div)>', text, re.S)
    gist = re.sub(r'<span class="(lbl|ref|rs|rf)\b[^"]*">.*?</span>', "", gist.group(1), flags=re.S) if gist else ""
    title = metas.get("lesson-title") or metas.get("title") or rel.stem
    combined = "סיכום-כולל" in rel.name or title.startswith("סיכום כולל")
    kind = "reading" if metas["type"] == "reading" else "combined" if combined else "lesson"
    return {"rel": rel, "meta": metas, "kind": kind, "title": title, "tabs": tabs, "topics": topics,
            "concepts": concepts, "tools": tools, "parts": parts, "gist": strip_tags(gist), "range": lesson_range(metas.get("lesson")),
            "updated": metas.get("updated") or git_date(rel)}


def parse_profile(path):
    info = {"lessons": []}
    if not path.exists():
        return info
    text = path.read_text(encoding="utf-8")
    for key, label in (("lecturer", "מרצה"), ("type", "סוג הקורס"), ("semester", "סמסטר"), ("assessment", "הערכה")):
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
    return info


# ---------------------------------------------------------------- shared look
def design_css(sample_text):
    """The whole stylesheet of the newest summary. Site pages are built from the
    summary's own parts (top bar, hero, tabs, cards, chips), so they always match it."""
    return re.search(r"<style>(.*?)</style>", sample_text, re.S).group(1)


SITE_CSS = r"""
/* ---------- site: only what the summaries don't have ---------- */
.topbar .where a{color:var(--muted);text-decoration:none}.topbar .where a:hover{color:var(--accent)}
a.tool{color:var(--ink);text-decoration:none}
.x-h2{font:400 23.5px/1.3 var(--display);margin:34px 0 14px}
.pane > .x-h2:first-child{margin-top:6px}
.x-grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(290px,1fr));gap:16px}
a.card{display:flex;flex-direction:column;gap:8px;margin:0;color:var(--ink);text-decoration:none;transition:transform .18s,border-color .18s}
a.card:hover{transform:translateY(-2px);border-color:color-mix(in srgb,var(--accent) 45%,var(--rule))}
.card .x-kick{font-size:12.5px;color:var(--muted);display:flex;justify-content:space-between;align-items:center;gap:10px}
.card .x-name{font:400 24px/1.2 var(--display)}
.card .tgist{margin:0}
.card .x-foot{display:flex;justify-content:space-between;align-items:center;gap:10px;font-size:13px;color:var(--muted);margin-top:4px}
.card .x-foot b{color:var(--accent);font-weight:500}
.x-pill{flex:0 0 auto;display:inline-flex;align-items:center;justify-content:center;min-width:58px;border-radius:999px;padding:2px 10px;font-size:11.5px;font-weight:700;background:var(--accent-soft);color:var(--accent);white-space:nowrap}
.x-pill.r{background:color-mix(in srgb,var(--ok) 14%,var(--surface));color:var(--ok)}
.x-pill.rd{background:color-mix(in srgb,var(--ext) 14%,var(--surface));color:var(--ext)}
.x-pill.k{background:color-mix(in srgb,var(--marker-solid) 24%,var(--surface));color:var(--ink)}
.x-rows{background:var(--surface);border:1px solid var(--rule);border-radius:var(--r-lg);box-shadow:var(--shadow);overflow:hidden}
.x-row{display:flex;align-items:center;gap:14px;padding:13px 18px;border-top:1px solid var(--rule);color:var(--ink);text-decoration:none}
.x-row:first-child{border-top:0}
a.x-row:hover{background:var(--accent-soft)}
.x-n{flex:0 0 auto;min-width:32px;height:32px;padding:0 6px;border-radius:10px;background:var(--accent-soft);color:var(--accent);font-weight:700;font-size:13px;display:grid;place-items:center}
.x-n.off{background:transparent;border:1.5px dashed var(--rule);color:var(--muted)}
.x-head{flex:1;min-width:0}
.x-head b{display:block;font-size:15.5px;font-weight:500}
.x-head small{display:block;font-size:12.5px;color:var(--muted);line-height:1.5}
.x-row .x-end{font-size:12px;color:var(--muted);white-space:nowrap}
.x-row.off{color:var(--muted)}
.x-sub{padding-inline-start:64px;background:color-mix(in srgb,var(--ext) 4%,var(--surface))}
.gist .x-open{display:flex;flex-wrap:wrap;align-items:center;justify-content:space-between;gap:12px;margin-top:12px;font-size:12.5px;font-weight:400;color:var(--muted)}
.x-btn{display:inline-flex;align-items:center;gap:6px;background:var(--accent);color:var(--surface);border-radius:10px;padding:8px 16px;font-size:13.5px;font-weight:500;text-decoration:none}
.x-btn:hover{filter:brightness(1.08)}
.x-search{display:flex;align-items:center;gap:10px;background:var(--surface);border:1px solid var(--rule);border-radius:14px;padding:3px 14px;box-shadow:var(--shadow);margin-top:4px}
.x-search:focus-within{border-color:var(--accent)}
.x-search svg{width:18px;height:18px;color:var(--muted);flex:0 0 auto}
.x-search input{border:0;outline:0;background:transparent;color:var(--ink);font:inherit;font-size:16px;flex:1;min-width:0;padding:9px 0}
.x-search kbd{font:500 11.5px var(--body);color:var(--muted);border:1px solid var(--rule);border-radius:6px;padding:1px 7px}
#results{margin-top:10px}
.x-foot-site{color:var(--muted);font-size:11.5px;text-align:center;padding:40px 0 10px;max-width:none!important}
@media (max-width:640px){.x-sub{padding-inline-start:18px}.x-search kbd{display:none}.card .x-name{font-size:21px}.x-row .x-end{display:none}}
"""

ICON_SEARCH = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true"><circle cx="11" cy="11" r="7"/><path d="M20 20l-4-4"/></svg>'
ICON_MOON = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M21 12.8A9 9 0 1 1 11.2 3a7 7 0 0 0 9.8 9.8z"/></svg>'
ICON_PREV = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M9 6l6 6-6 6"/></svg>'
ICON_NEXT = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M15 6l-6 6 6 6"/></svg>'

HEAD_EXTRA = """<meta name="robots" content="noindex, nofollow">
<meta name="theme-color" content="#5A3EA6">
<link rel="manifest" href="{root}manifest.webmanifest">
<link rel="apple-touch-icon" href="{root}apple-touch-icon.png">
<meta name="apple-mobile-web-app-capable" content="yes">
<meta name="apple-mobile-web-app-title" content="סיכומים">"""

SW_REGISTER = """<script>if('serviceWorker' in navigator){addEventListener('load',function(){navigator.serviceWorker.register('{root}sw.js').catch(function(){});});}</script>"""

THEME_JS = """<script>
document.documentElement.classList.add('js');
try{var t=localStorage.getItem('sum-theme');if(t)document.documentElement.dataset.theme=t;}catch(e){}
function toggleTheme(){var r=document.documentElement;var d=r.dataset.theme?r.dataset.theme==='dark':matchMedia('(prefers-color-scheme: dark)').matches;r.dataset.theme=d?'light':'dark';try{localStorage.setItem('sum-theme',r.dataset.theme);}catch(e){}}
</script>"""

SITE_JS = """<script>
(function(){var tabs=[].slice.call(document.querySelectorAll('.tabs [role=tab]'));
function show(id){var ok=false;tabs.forEach(function(t){var on=t.dataset.pane===id;ok=ok||on;t.setAttribute('aria-selected',on);
var p=document.getElementById(t.dataset.pane);if(p)p.classList.toggle('on',on);});return ok;}
tabs.forEach(function(t){t.addEventListener('click',function(e){e.preventDefault();show(t.dataset.pane);history.replaceState(null,'','#'+t.dataset.pane);});});
if(tabs.length&&!show(location.hash.slice(1)))show(tabs[0].dataset.pane);
addEventListener('keydown',function(e){if(e.key!=='/'||/input|textarea/i.test(document.activeElement.tagName))return;
var q=document.getElementById('q');e.preventDefault();if(q)q.focus();else location.href='{root}index.html#search';});})();
</script>"""


def page(title, root, body, where):
    """A site page in the summary's own shell: same top bar, width, fonts and components."""
    return f"""<!DOCTYPE html>
<html lang="he" dir="rtl">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{esc(title)}</title>
{HEAD_EXTRA.replace("{root}", root)}
<link rel="stylesheet" href="{root}site.css">
{THEME_JS}
</head>
<body>
<header class="topbar">
  <div class="wrap">
    <nav class="where" aria-label="מיקום">{where}</nav>
    <a class="tool" href="{root}index.html#search" aria-label="חיפוש (/)">{ICON_SEARCH}</a>
    <button class="tool" type="button" onclick="toggleTheme()" aria-label="מצב לילה">{ICON_MOON}</button>
  </div>
</header>
<main class="wrap">
{body}
<p class="x-foot-site">סיכומי לימודים · האתר נבנה אוטומטית מתוך הסיכומים</p>
</main>
{SITE_JS.replace("{root}", root)}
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
    lo, hi = s["range"] or (0, 0)
    return f"שיעור {lo}" if lo == hi else f"שיעורים \u2066{lo}–{hi}\u2069"


def lesson_label(s):
    if s["kind"] == "reading":
        a = s["meta"].get("authors", "").split(";")
        names = " & ".join(x.strip().split()[-1] for x in a if x.strip())
        return f"{names} ({s['meta'].get('year', '')})" if names else s["title"]
    return s["title"]


# ---------------------------------------------------------------- build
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
    for key, c in courses.items():
        prof = parse_profile(SRC / key[0] / key[1] / PROFILE)
        first = max(c["items"], key=lambda x: x["updated"])
        c["name"] = first["meta"].get("course") or key[1].strip()
        c["type"] = first["meta"].get("course-type") or prof.get("type", "")
        c["lecturer"] = first["meta"].get("lecturer") or prof.get("lecturer", "")
        c["semester"] = first["meta"].get("semester") or prof.get("semester") or key[0].strip()
        c["assessment"] = prof.get("assessment", "")
        c["planned"] = prof["lessons"]
        c["updated"] = max(x["updated"] for x in c["items"])
        c["url"] = url(key[0], key[1], "index.html")
        lessons = sorted([x for x in c["items"] if x["kind"] == "lesson"], key=lambda x: x["range"] or (99, 99))
        readings = [x for x in c["items"] if x["kind"] == "reading"]
        c["lessons"], c["readings"] = lessons, readings
        c["combined"] = [x for x in c["items"] if x["kind"] == "combined"]
        for r in readings:
            r["home"] = next((l for l in lessons if r["range"] and l["range"] and l["range"][0] <= r["range"][0] <= l["range"][1]), None)
        for i, l in enumerate(lessons):
            l["prev"] = lessons[i - 1] if i > 0 else None
            l["next"] = lessons[i + 1] if i + 1 < len(lessons) else None
            l["reads"] = [r for r in readings if r.get("home") is l]
        for x in c["items"]:
            x["course"] = c

    design = design_css(max(summaries, key=lambda x: natural_key(x["meta"].get("system-version", "0")))["text"])
    (OUT / "site.css").write_text(design + "\n" + SITE_CSS, encoding="utf-8")

    # ---- summaries: copy with site navigation added
    for s in summaries:
        write_summary(s)

    # ---- course pages
    for c in courses.values():
        write_course(c)

    # ---- home + search
    write_home(courses, summaries)
    write_search(summaries)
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
.sitenav a{background:var(--surface);border:1px solid var(--rule);border-radius:var(--r-lg);padding:16px 18px;color:var(--ink);text-decoration:none;display:flex;flex-direction:column;gap:2px}
.sitenav a:hover{border-color:var(--accent)}.sitenav small{color:var(--muted);font-size:13px}
.sitenav b{font-weight:500}.sitenav .rd small{color:var(--ext)}
@media print{.sitenav,a.tool{display:none!important}}
</style>"""

HASH_JS = """<script>
(function(){function go(){var id=decodeURIComponent(location.hash.slice(1));if(!id||id.indexOf('p-')===0)return;
var el=document.getElementById(id);if(!el)return;var pane=el.closest('.pane');
if(pane){var tab=document.querySelector('[data-pane="'+pane.id+'"]');if(tab&&tab.getAttribute('aria-selected')!=='true')tab.click();}
var d=el.closest('details');while(d){d.open=true;d=d.parentElement&&d.parentElement.closest('details');}
if(el.tagName==='DETAILS')el.open=true;setTimeout(function(){el.scrollIntoView({block:'start'});},60);}
addEventListener('load',go);addEventListener('hashchange',go);})();
</script>"""


def write_summary(s):
    c, root, text = s["course"], rel_root(s["rel"]), s["text"]
    course_link = rel_root(s["rel"]) + c["url"]
    label = kind_label(s) if s["kind"] != "reading" else "קריאה · " + lesson_label(s)
    where = (f'<nav class="where" aria-label="מיקום"><a href="{root}index.html">סיכומים</a> · '
             f'<a href="{course_link}"><b>{esc(c["name"])}</b></a> · {esc(label)}</nav>')
    text = re.sub(r'<div class="where">.*?</div>', lambda m: where, text, count=1, flags=re.S)

    prev, nxt = s.get("prev"), s.get("next")
    def tool(target, icon, label_):
        if target:
            return f'<a class="tool" href="{link_from(s, target)}" aria-label="{esc(label_)}: {esc(lesson_label(target))}">{icon}</a>'
        return f'<a class="tool off" aria-hidden="true" tabindex="-1">{icon}</a>'
    tools = ""
    if s["kind"] == "lesson":
        tools = tool(prev, ICON_PREV, "השיעור הקודם") + tool(nxt, ICON_NEXT, "השיעור הבא")
    text = text.replace('<button class="tool" id="themeBtn"', tools + '<button class="tool" id="themeBtn"', 1)

    cards = []
    if s["kind"] == "lesson":
        if prev:
            cards.append(f'<a href="{link_from(s, prev)}"><small>→ הקודם בקורס</small><b>{esc(kind_label(prev))} · {esc(prev["title"])}</b></a>')
        for r in s.get("reads", []):
            cards.append(f'<a class="rd" href="{link_from(s, r)}"><small>הקריאה של השיעור</small><b>{esc(lesson_label(r))} · {esc(r["meta"].get("title", r["title"]))}</b></a>')
        if nxt:
            cards.append(f'<a href="{link_from(s, nxt)}"><small>הבא בקורס ←</small><b>{esc(kind_label(nxt))} · {esc(nxt["title"])}</b></a>')
    elif s["kind"] == "reading" and s.get("home"):
        h = s["home"]
        cards.append(f'<a href="{link_from(s, h)}"><small>השיעור של הקריאה</small><b>{esc(kind_label(h))} · {esc(h["title"])}</b></a>')
    cards.append(f'<a href="{course_link}"><small>הקורס</small><b>כל הסיכומים של {esc(c["name"])}</b></a>')
    nav = f'<nav class="sitenav wrap" aria-label="ניווט בקורס">{"".join(cards)}</nav>\n'
    text = text.replace("<footer>", nav + "<footer>", 1)

    text = text.replace("</head>", HEAD_EXTRA.replace("{root}", root) + "\n" + NAV_CSS + "\n</head>", 1)
    text = text.replace("</body>", HASH_JS + SW_REGISTER.replace("{root}", root) + "\n</body>", 1)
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
    return " · ".join(parts)


def num(rng):
    return f'<bdi dir="ltr">{rng[0]}–{rng[1]}</bdi>' if rng[0] != rng[1] else str(rng[0])


def reading_row(r, here, sub=True):
    return (f'<a class="x-row{" x-sub" if sub else ""}" href="{here(r)}"><span class="x-pill rd">קריאה</span>'
            f'<span class="x-head"><b>{esc(lesson_label(r))}</b><small>{esc(r["meta"].get("title", r["title"]))}</small></span></a>')


def write_course(c):
    root = "../../"
    here = lambda s: url(*s["rel"].parts[2:])

    # ---- hero, exactly like the top of a summary
    meta = [c["lecturer"], c["assessment"], "עודכן " + short_date(c["updated"])]
    hero = ['<p class="course">' + esc(c["semester"]) + (" · קורס " + esc(c["type"]) if c["type"] else "") + "</p>",
            '<h1 class="title">' + esc(c["name"]) + "</h1>",
            '<div class="meta">' + "".join(f"<span>{esc(m)}</span>" for m in meta if m) + f"<span>{count_line(c)}</span></div>"]
    chips = []
    for cs in c["combined"]:
        chips += [f'<li><a href="{here(cs)}#{esc(pid)}"><span class="n">{esc(n)}</span>{esc(label)}</a></li>' for pid, n, label in cs["parts"]]
    if not chips:
        chips = [f'<li><a href="{here(l)}"><span class="n">{num(l["range"] or (0, 0))}</span>{esc(l["title"])}</a></li>' for l in c["lessons"][:6]]
    if chips:
        hero.append('<ul class="chips">' + "".join(chips) + "</ul>")

    panes = []   # (id, tab label, html)

    # ---- tab 1: the summaries
    sums = []
    for cs in c["combined"]:
        rng = cs["range"]
        lbl = "סיכום כולל" + (f' · שיעורים <bdi dir="ltr">{rng[0]}–{rng[1]}</bdi>' if rng else "")
        sums.append(f'<div class="gist"><span class="lbl">{lbl}</span>{esc(cs["gist"] or cs["title"])}'
                    f'<span class="x-open"><span>{esc(cs["meta"].get("sources", ""))} · עודכן {short_date(cs["updated"])}</span>'
                    f'<a class="x-btn" href="{here(cs)}">לפתיחת הסיכום ←</a></span></div>')
        if cs["tabs"]:
            tl = "".join(f'<li><a href="{here(cs)}#{esc(pid)}"><span class="n">{i}</span>{esc(name)}</a></li>' for i, (pid, name) in enumerate(cs["tabs"], 1))
            sums.append(f'<h2 class="x-h2">קפיצה ללשונית בסיכום</h2><ul class="chips">{tl}</ul>')
    if c["lessons"] or c["planned"]:
        done = [l["range"] for l in c["lessons"]]
        items = [("s", l["range"] or (99, 99), l) for l in c["lessons"]]
        if not c["combined"]:
            for rng, label, title in c["planned"]:
                if rng and not any(d and d[0] <= rng[0] <= d[1] for d in done):
                    items.append(("p", rng, (label, title)))
        items.sort(key=lambda x: x[1])
        rows = []
        for kind, rng, obj in items:
            if kind == "s":
                l = obj
                rows.append(f'<a class="x-row" href="{here(l)}"><span class="x-n">{num(rng)}</span><span class="x-head"><b>{esc(l["title"])}</b>'
                            f'<small>{esc(l["meta"].get("sources", ""))}</small></span><span class="x-end">{short_date(l["updated"])}</span></a>')
                rows += [reading_row(r, here) for r in l["reads"]]
            else:
                label, title = obj
                rows.append(f'<div class="x-row off"><span class="x-n off"><bdi dir="ltr">{esc(label)}</bdi></span>'
                            f'<span class="x-head"><b>{esc(title)}</b><small>עוד לא סוכם</small></span></div>')
        rows += [reading_row(r, here) for r in c["readings"] if not r.get("home")]
        if rows:
            sums.append('<h2 class="x-h2">שיעורים</h2><div class="x-rows">' + "".join(rows) + "</div>")
    elif c["readings"]:
        sums.append('<h2 class="x-h2">קריאות</h2><div class="x-rows">' + "".join(reading_row(r, here, False) for r in c["readings"]) + "</div>")
    panes.append(("p-sum", "סיכומים", "".join(sums)))

    # ---- one tab per tab of a combined summary that holds topics (the material, the examples)
    for cs in c["combined"]:
        for pid, name in cs["tabs"]:
            ts = [t for t in cs["topics"] if t["pane"] == pid]
            if len(ts) < 2:
                continue
            rows = "".join(f'<a class="x-row" href="{here(cs)}#{t["id"]}"><span class="x-n">{esc(t["n"] or str(i))}</span>'
                           f'<span class="x-head"><b>{esc(t["title"])}</b><small>{esc(t["gist"])}</small></span></a>' for i, t in enumerate(ts, 1))
            panes.append(("x" + pid, f'{esc(name)}<span class="count">{len(ts)}</span>', f'<div class="x-rows">{rows}</div>'))

    # ---- concepts
    concepts = [(x, k) for x in c["items"] for k in x["concepts"]]
    if concepts:
        ch = "".join(f'<li><a href="{here(x)}#{k["id"]}">{esc(k["term"])}</a></li>' for x, k in concepts)
        panes.append(("p-concepts", f'מושגים<span class="count">{len(concepts)}</span>', f'<ul class="chips">{ch}</ul>'))

    tabs = "".join(f'<a href="#{pid}" role="tab" data-pane="{pid}">{label}</a>' for pid, label, _ in panes)
    body = ['<section class="hero">' + "".join(hero) + "</section>",
            f'<div class="tabs"><nav role="tablist" aria-label="חלקי הקורס">{tabs}</nav></div>']
    body += [f'<section class="pane" id="{pid}">{h}</section>' for pid, _, h in panes]
    where = crumbs(root, (c["semester"], None), (c["name"], None))
    dst = OUT / c["dir"][0] / c["dir"][1] / "index.html"
    dst.parent.mkdir(parents=True, exist_ok=True)
    dst.write_text(page(f'{c["name"]} · סיכומי לימודים', root, "\n".join(body), where), encoding="utf-8")


def course_card(c):
    return (f'<a class="card" href="{c["url"]}">'
            f'<span class="x-kick"><span>{type_pill(c["type"])}</span><span>עודכן {short_date(c["updated"])}</span></span>'
            f'<span class="x-name">{esc(c["name"])}</span><span class="tgist">{esc(c["lecturer"])}</span>'
            f'<span class="x-foot"><span>{count_line(c)}</span><b>לעמוד הקורס ←</b></span></a>')


def row_for(s):
    pill = {"reading": "rd", "combined": "r"}.get(s["kind"], "")
    title = lesson_label(s) if s["kind"] == "reading" else s["title"]
    return (f'<a class="x-row" href="{url(*s["rel"].parts)}"><span class="x-pill {pill}">{esc(kind_label(s))}</span>'
            f'<span class="x-head"><b>{esc(title)}</b><small>{esc(s["course"]["name"])}</small></span><span class="x-end">{short_date(s["updated"])}</span></a>')


def write_home(courses, summaries):
    by_sem = {}
    for c in courses.values():
        by_sem.setdefault(c["semester"], []).append(c)
    sems = sorted(by_sem, key=semester_key, reverse=True)
    current = sems[0]
    now = sorted(by_sem[current], key=lambda c: c["updated"], reverse=True)
    last = max(s["updated"] for s in summaries)
    hero = ('<section class="hero"><p class="course">סיכומי לימודים · אוניברסיטת רייכמן</p>'
            f'<h1 class="title">{esc(current)}</h1>'
            f'<div class="meta"><span>{len(courses)} קורסים</span><span>{len(summaries)} סיכומים</span><span>עודכן {short_date(last)}</span></div>'
            f'<label class="x-search" id="search">{ICON_SEARCH}<input id="q" type="search" placeholder="חיפוש קורס, נושא, מושג או מחבר" aria-label="חיפוש" autocomplete="off"><kbd>/</kbd></label>'
            '<div id="results" class="x-rows" hidden></div></section>')
    body = [hero, '<h2 class="x-h2">הקורסים שלי</h2><div class="x-grid">' + "".join(course_card(c) for c in now) + "</div>"]
    recent = sorted(summaries, key=lambda s: (s["updated"], str(s["rel"])), reverse=True)[:6]
    body.append('<h2 class="x-h2">נוסף לאחרונה</h2><div class="x-rows">' + "".join(row_for(s) for s in recent) + "</div>")
    for sem in sems[1:]:
        body.append(f'<h2 class="x-h2">{esc(sem)}</h2><div class="x-grid">' + "".join(course_card(c) for c in by_sem[sem]) + "</div>")
    body.append(SEARCH_JS)
    (OUT / "index.html").write_text(page("סיכומי לימודים", "", "\n".join(body), "<b>סיכומי לימודים</b> · רייכמן"), encoding="utf-8")


SEARCH_JS = """<script>
(function(){var q=document.getElementById('q'),out=document.getElementById('results'),data=null;
function norm(s){return (s||'').toLowerCase().replace(/[\\u0591-\\u05C7]/g,'').replace(/[׳״'"`]/g,'').replace(/\\s+/g,' ');}
function load(){if(data)return Promise.resolve(data);return fetch('search.json').then(function(r){return r.json();}).then(function(d){data=d;d.forEach(function(e){e.n=norm(e.t+' '+(e.x||'')+' '+e.c);});return d;});}
function esc(s){return s.replace(/[&<>"]/g,function(c){return {'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c];});}
function run(){var t=norm(q.value.trim());if(!t){out.hidden=true;out.innerHTML='';return;}
load().then(function(d){var words=t.split(' ');var hits=d.filter(function(e){return words.every(function(w){return e.n.indexOf(w)>=0;});}).slice(0,40);
var P={reading:'rd',combined:'r',concept:'k'};out.hidden=false;out.innerHTML=hits.length?hits.map(function(e){return '<a class="x-row" href="'+e.u+'"><span class="x-pill '+(P[e.k]||'')+'">'+esc(e.l)+'</span><span class="x-head"><b>'+esc(e.t)+'</b><small>'+esc(e.x?e.x+' · '+e.c:e.c)+'</small></span></a>';}).join(''):'<div class="x-row off"><span class="x-head">לא נמצאו תוצאות</span></div>';});}
q.addEventListener('input',run);q.addEventListener('focus',load);if(location.hash==='#search')q.focus();})();
</script>"""


def write_search(summaries):
    entries = []
    for s in summaries:
        u = url(*s["rel"].parts)
        c = s["course"]["name"]
        entries.append({"t": lesson_label(s) if s["kind"] == "reading" else s["title"], "x": s["meta"].get("title", "") if s["kind"] == "reading" else "",
                        "c": c, "u": u, "k": s["kind"], "l": kind_label(s)})
        for t in s["topics"]:
            entries.append({"t": t["title"], "x": t["gist"], "c": c, "u": f"{u}#{t['id']}", "k": "lesson", "l": "נושא"})
        for k in s["concepts"]:
            entries.append({"t": k["term"], "x": "", "c": c, "u": f"{u}#{k['id']}", "k": "concept", "l": "מושג"})
        for t in s["tools"]:
            entries.append({"t": t["title"], "x": "", "c": c, "u": f"{u}#{t['id']}", "k": "combined", "l": "כלי"})
    (OUT / "search.json").write_text(json.dumps(entries, ensure_ascii=False), encoding="utf-8")


def write_pwa(summaries, courses):
    for f in ("icon-192.png", "icon-512.png", "apple-touch-icon.png"):
        if (ASSETS / f).exists():
            shutil.copy2(ASSETS / f, OUT / f)
    manifest = {"name": "סיכומי לימודים", "short_name": "סיכומים", "lang": "he", "dir": "rtl",
                "start_url": "./", "scope": "./", "display": "standalone",
                "background_color": "#F5F3FB", "theme_color": "#5A3EA6",
                "icons": [{"src": "icon-192.png", "sizes": "192x192", "type": "image/png"},
                          {"src": "icon-512.png", "sizes": "512x512", "type": "image/png", "purpose": "any maskable"}]}
    (OUT / "manifest.webmanifest").write_text(json.dumps(manifest, ensure_ascii=False, indent=1), encoding="utf-8")
    files = ["./", "index.html", "site.css", "search.json", "manifest.webmanifest"]
    files += [c["url"] for c in courses.values()] + [url(*s["rel"].parts) for s in summaries]
    h = hashlib.sha1()
    for p in sorted(OUT.rglob("*")):
        if p.is_file():
            h.update(p.name.encode()); h.update(p.read_bytes())
    digest = h.hexdigest()[:10]
    sw = f"""const CACHE='sum-{digest}';
const FILES={json.dumps(files, ensure_ascii=False)};
self.addEventListener('install',e=>{{e.waitUntil(caches.open(CACHE).then(c=>c.addAll(FILES)).then(()=>self.skipWaiting()));}});
self.addEventListener('activate',e=>{{e.waitUntil(caches.keys().then(ks=>Promise.all(ks.filter(k=>k!==CACHE).map(k=>caches.delete(k)))).then(()=>self.clients.claim()));}});
self.addEventListener('fetch',e=>{{if(e.request.method!=='GET')return;
  e.respondWith(fetch(e.request).then(r=>{{const copy=r.clone();caches.open(CACHE).then(c=>c.put(e.request,copy));return r;}})
    .catch(()=>caches.match(e.request,{{ignoreSearch:true}}).then(r=>r||caches.match('index.html'))));}});
"""
    (OUT / "sw.js").write_text(sw, encoding="utf-8")
    (OUT / "robots.txt").write_text("User-agent: *\nDisallow: /\n", encoding="utf-8")
    (OUT / ".nojekyll").write_text("")


if __name__ == "__main__":
    build()
