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
        topics.append({"id": m.group(1), "title": strip_tags(h.group(1)) if h else strip_tags(m.group(2)),
                       "gist": strip_tags(g.group(1)) if g else "", "pane": pane_at(m.start())})
    concepts = []
    for m in re.finditer(r'<div class="flash" id="([^"]+)"[^>]*>\s*<p class="t">(.*?)</p>', text, re.S):
        concepts.append({"id": m.group(1), "term": strip_tags(m.group(2))})
    tools = [{"id": m.group(1), "title": strip_tags(m.group(2))}
             for m in re.finditer(r'<div class="lessonhead" id="([^"]+)">(.*?)</div>', text, re.S)]
    title = metas.get("lesson-title") or metas.get("title") or rel.stem
    combined = "סיכום-כולל" in rel.name or title.startswith("סיכום כולל")
    kind = "reading" if metas["type"] == "reading" else "combined" if combined else "lesson"
    return {"rel": rel, "meta": metas, "kind": kind, "title": title, "tabs": tabs, "topics": topics,
            "concepts": concepts, "tools": tools, "range": lesson_range(metas.get("lesson")),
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
    """Fonts and colour tokens, taken from a summary so the site always matches it."""
    style = re.search(r"<style>(.*?)</style>", sample_text, re.S).group(1)
    fonts = "\n".join(re.findall(r"@font-face\{[^}]*\}", style))
    tokens = re.search(r"(:root\{.*?)/\* -{5,} 2\.", style, re.S)
    tokens = tokens.group(1) if tokens else re.search(r":root\{.*?\}", style, re.S).group(0)
    return fonts + "\n" + tokens


SITE_CSS = r"""
*{box-sizing:border-box}
body{margin:0;background:var(--page);color:var(--ink);font:400 16px/1.6 var(--body)}
a{color:var(--accent);text-decoration:none}a:hover{text-decoration:underline}
.wrap{max-width:1120px;margin:0 auto;padding:0 24px}
.bar{position:sticky;top:0;z-index:20;background:color-mix(in srgb,var(--surface) 92%,transparent);
  -webkit-backdrop-filter:blur(8px);backdrop-filter:blur(8px);border-bottom:1px solid var(--rule)}
.bar .wrap{display:flex;align-items:center;gap:14px;min-height:64px;flex-wrap:wrap;padding-top:8px;padding-bottom:8px}
.brand{display:flex;align-items:center;gap:10px;color:var(--ink);font-family:var(--display);font-size:20px}
.brand:hover{text-decoration:none}
.logo{width:34px;height:34px;border-radius:10px;background:var(--accent);color:var(--surface);display:inline-flex;align-items:center;justify-content:center;font-size:18px}
.crumbs{display:flex;gap:8px;align-items:center;flex-wrap:wrap;font-size:15px;color:var(--muted)}
.crumbs b{color:var(--ink);font-weight:500}
.grow{flex:1}
.iconbtn{width:44px;height:44px;border-radius:12px;border:1px solid var(--rule);background:var(--surface);color:var(--ink);display:inline-flex;align-items:center;justify-content:center;cursor:pointer}
.iconbtn svg{width:18px;height:18px}
main{padding:40px 0 72px}
.kicker{font-size:14px;font-weight:500;color:var(--accent);margin:0}
h1{font-family:var(--display);font-weight:400;font-size:clamp(32px,5vw,46px);line-height:1.15;margin:6px 0 10px}
h2{font-family:var(--display);font-weight:400;font-size:24px;margin:0 0 14px}
.lead{color:var(--muted);font-size:17px;margin:0}
.section{margin-top:44px}
.grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(300px,1fr));gap:20px}
.card{background:var(--surface);border-radius:var(--r-lg);padding:24px;box-shadow:var(--shadow);display:flex;flex-direction:column;gap:12px;color:var(--ink);border:1px solid transparent}
a.card:hover{text-decoration:none;border-color:var(--rule)}
.card .name{font-family:var(--display);font-size:25px;line-height:1.2}
.row{display:flex;justify-content:space-between;align-items:center;gap:10px;flex-wrap:wrap;font-size:14px}
.muted{color:var(--muted)}
.chip{display:inline-flex;align-items:center;gap:6px;border-radius:999px;padding:4px 12px;font-size:13px;font-weight:500;background:var(--surface);border:1px solid var(--rule);color:var(--ink)}
.chip.h{background:var(--accent-soft);border-color:transparent;color:var(--accent)}
.chip.r{background:color-mix(in srgb,var(--ok) 14%,var(--surface));border-color:transparent;color:var(--ok)}
.chips{display:flex;gap:8px;flex-wrap:wrap}
.list{background:var(--surface);border-radius:var(--r-lg);box-shadow:var(--shadow);overflow:hidden}
.list a{display:flex;align-items:center;gap:14px;padding:14px 20px;border-bottom:1px solid var(--rule);color:var(--ink)}
.list a:last-child{border-bottom:0}
.list a:hover{text-decoration:none;background:var(--accent-soft)}
.tag{flex:0 0 auto;min-width:72px;text-align:center;border-radius:8px;padding:3px 8px;font-size:12px;font-weight:500;background:var(--accent-soft);color:var(--accent)}
.tag.reading{background:color-mix(in srgb,var(--ext) 14%,var(--surface));color:var(--ext)}
.tag.combined{background:color-mix(in srgb,var(--ok) 14%,var(--surface));color:var(--ok)}
.tag.concept{background:color-mix(in srgb,var(--marker-solid) 22%,var(--surface));color:var(--ink)}
.fill{flex:1;min-width:0}
.search{display:flex;align-items:center;gap:10px;background:var(--surface);border:1px solid var(--rule);border-radius:999px;padding:10px 18px;max-width:640px;margin-top:22px}
.search input{border:0;outline:0;background:transparent;color:var(--ink);font:inherit;font-size:17px;flex:1;min-width:0}
.search svg{width:18px;height:18px;color:var(--muted);flex:0 0 auto}
#results{margin-top:14px;max-width:820px}
.cols{display:flex;flex-wrap:wrap;gap:28px;align-items:flex-start}
.cols>.main{flex:999 1 560px;min-width:0}
.cols>aside{flex:1 1 300px;display:flex;flex-direction:column;gap:16px;min-width:0}
.tl{display:flex;gap:18px}
.tl .rail{flex:0 0 48px;display:flex;flex-direction:column;align-items:center}
.tl .num{width:48px;height:48px;border-radius:50%;background:var(--accent);color:var(--surface);display:flex;align-items:center;justify-content:center;font-weight:700;font-size:15px}
.tl .num.off{background:var(--rule);color:var(--muted)}
.tl .line{flex:1;width:2px;background:var(--rule);min-height:20px}
.tl .body{flex:1;min-width:0;padding-bottom:20px;display:flex;flex-direction:column;gap:10px}
.tl .lcard{background:var(--surface);border-radius:16px;padding:18px 20px;box-shadow:var(--shadow);display:flex;flex-direction:column;gap:4px;color:var(--ink)}
.tl .lcard.off{background:transparent;box-shadow:none;border:1.5px dashed var(--rule);color:var(--muted)}
.tl .lcard b{font-size:19px;font-weight:500}
.rcard{margin-inline-start:24px;background:var(--surface);border:1px solid color-mix(in srgb,var(--ext) 30%,var(--rule));border-radius:14px;padding:12px 16px;display:flex;align-items:center;gap:12px;color:var(--ink)}
.hero{background:var(--accent);color:var(--surface);border-radius:22px;padding:30px;display:flex;flex-wrap:wrap;gap:20px;align-items:center;justify-content:space-between}
.hero:hover{text-decoration:none}
.hero .t{font-family:var(--display);font-size:30px;line-height:1.2;display:block}
.hero .s{opacity:.85;font-size:15px}
.hero .go{background:var(--surface);color:var(--accent);border-radius:999px;padding:12px 22px;font-weight:500}
.tabsgrid{display:grid;grid-template-columns:repeat(auto-fit,minmax(170px,1fr));gap:12px}
.tabsgrid a{background:var(--surface);border-radius:16px;padding:16px 18px;box-shadow:var(--shadow);color:var(--ink);font-weight:500}
.n{width:30px;height:30px;border-radius:50%;background:var(--accent-soft);color:var(--accent);display:inline-flex;align-items:center;justify-content:center;font-size:13px;font-weight:700;flex:0 0 auto}
.box{background:var(--surface);border-radius:16px;padding:20px;box-shadow:var(--shadow)}
.box h3{margin:0 0 12px;font-size:16px;font-weight:500}
footer.site{border-top:1px solid var(--rule);padding:20px 0 40px;color:var(--muted);font-size:14px}
@media (max-width:640px){.crumbs{display:none}.bar .wrap{flex-wrap:nowrap}.wrap{padding:0 16px}.search{border-radius:16px}.tl .rail{flex-basis:40px}.tl .num{width:40px;height:40px}}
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
try{var t=localStorage.getItem('sum-theme');if(t)document.documentElement.dataset.theme=t;}catch(e){}
function toggleTheme(){var r=document.documentElement;var d=r.dataset.theme?r.dataset.theme==='dark':matchMedia('(prefers-color-scheme: dark)').matches;r.dataset.theme=d?'light':'dark';try{localStorage.setItem('sum-theme',r.dataset.theme);}catch(e){}}
</script>"""


def page(title, root, body, bar):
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
<header class="bar"><div class="wrap">{bar}
<button class="iconbtn" type="button" onclick="toggleTheme()" aria-label="מצב לילה">{ICON_MOON}</button>
</div></header>
<main><div class="wrap">
{body}
</div></main>
{SW_REGISTER.replace("{root}", root)}
</body>
</html>
"""


def brand(root):
    return f'<a class="brand" href="{root}index.html"><span class="logo" aria-hidden="true">ס</span>סיכומי לימודים</a>'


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
    (OUT / "site.css").write_text(design + SITE_CSS, encoding="utf-8")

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


def type_chip(t):
    if not t:
        return ""
    return f'<span class="chip {"r" if "ריאלי" in t else "h"}">{esc(t)}</span>'


def count_line(c):
    parts = []
    if c["combined"]:
        rng = c["combined"][0]["range"]
        parts.append("סיכום כולל" + (f" · שיעורים <bdi dir=\"ltr\">{rng[0]}–{rng[1]}</bdi>" if rng else ""))
    if c["lessons"]:
        parts.append(f"<b>{len(c['lessons'])}</b> שיעורים")
    if c["readings"]:
        parts.append(f"<b>{len(c['readings'])}</b> קריאות")
    return " · ".join(parts)


def write_course(c):
    root = "../../"
    here = lambda s: url(*s["rel"].parts[2:])
    chips = [type_chip(c["type"])]
    if c["lessons"]:
        chips.append(f'<span class="chip">{len(c["lessons"])} סיכומי שיעור</span>')
    if c["readings"]:
        chips.append(f'<span class="chip">{len(c["readings"])} סיכומי קריאה</span>')
    if c["combined"]:
        chips.append('<span class="chip">סיכום כולל</span>')
    if c["assessment"]:
        chips.append(f'<span class="chip">{esc(c["assessment"])}</span>')
    sources = {x["meta"].get("sources", "") for x in c["items"] if x["kind"] != "reading"}
    meta_line = " · ".join(p for p in (c["lecturer"], c["semester"]) if p)
    body = [f'<p class="chips">{"".join(chips)}</p>',
            f'<h1>{esc(c["name"])}</h1>',
            f'<p class="lead">{esc(meta_line)}</p>']

    for cs in c["combined"]:
        rng = cs["range"]
        body.append(f'''<div class="section"><a class="hero" href="{here(cs)}">
<span><span class="s">סיכום כולל{f' · שיעורים <bdi dir="ltr">{rng[0]}–{rng[1]}</bdi>' if rng else ''} · עודכן {short_date(cs["updated"])}</span>
<span class="t">{esc(cs["title"].replace("סיכום כולל:", "").strip())}</span>
<span class="s">{esc(cs["meta"].get("sources", ""))}</span></span>
<span class="go">לפתיחת הסיכום ←</span></a></div>''')
        if cs["tabs"]:
            tabs = "".join(f'<a href="{here(cs)}#{esc(pid)}">{esc(name)}</a>' for pid, name in cs["tabs"])
            body.append(f'<div class="section"><h2>קפיצה ישירה ללשונית</h2><div class="tabsgrid">{tabs}</div></div>')
        theory = [t for t in cs["topics"] if t["pane"] == "p-content"]
        examples = [t for t in cs["topics"] if t["pane"] == "p-examples"]
        cols = []
        if theory:
            rows = "".join(f'<a href="{here(cs)}#{t["id"]}"><span class="n">{i}</span><span class="fill">{esc(t["title"])}<br><small class="muted">{esc(t["gist"])}</small></span></a>'
                           for i, t in enumerate(theory, 1))
            cols.append(f'<div class="main"><h2>נושאי התיאוריה</h2><div class="list">{rows}</div></div>')
        if examples:
            ex = "".join(f'<a class="chip" href="{here(cs)}#{t["id"]}">{esc(t["title"])}</a>' for t in examples)
            cols.append(f'<aside><h2>דוגמאות</h2><div class="chips">{ex}</div></aside>')
        if cols:
            body.append(f'<div class="section cols">{"".join(cols)}</div>')

    if c["lessons"] or c["planned"]:
        done = [l["range"] for l in c["lessons"]]
        rows = []
        items = [("s", l["range"] or (99, 99), l) for l in c["lessons"]]
        if not c["combined"]:
            for rng, label, title in c["planned"]:
                if rng and not any(d and d[0] <= rng[0] <= d[1] for d in done):
                    items.append(("p", rng, (label, title)))
        items.sort(key=lambda x: x[1])
        for kind, rng, obj in items:
            if kind == "s":
                l = obj
                num = f'<bdi dir="ltr">{rng[0]}–{rng[1]}</bdi>' if rng[0] != rng[1] else str(rng[0])
                reads = "".join(f'<a class="rcard" href="{here(r)}"><span class="tag reading">קריאה</span><span class="fill">{esc(lesson_label(r))} · {esc(r["meta"].get("title", r["title"]))}</span></a>' for r in l["reads"])
                rows.append(f'''<div class="tl"><div class="rail"><span class="num">{num}</span><span class="line"></span></div>
<div class="body"><a class="lcard" href="{here(l)}"><b>{esc(l["title"])}</b><span class="muted">{esc(l["meta"].get("sources", ""))}</span></a>{reads}</div></div>''')
            else:
                label, title = obj
                rows.append(f'''<div class="tl"><div class="rail"><span class="num off"><bdi dir="ltr">{esc(label)}</bdi></span><span class="line"></span></div>
<div class="body"><div class="lcard off"><b>{esc(title)}</b><span>עוד לא סוכם</span></div></div></div>''')
        loose = [r for r in c["readings"] if not r.get("home")]
        aside = []
        concepts = [(s, k) for s in c["items"] for k in s["concepts"]]
        if concepts:
            chips_c = "".join(f'<a class="chip" href="{here(s)}#{k["id"]}">{esc(k["term"])}</a>' for s, k in concepts[:40])
            aside.append(f'<div class="box"><h3>מושגים בקורס</h3><div class="chips">{chips_c}</div></div>')
        if loose:
            lr = "".join(f'<a href="{here(r)}"><span class="tag reading">קריאה</span><span class="fill">{esc(lesson_label(r))}</span></a>' for r in loose)
            aside.append(f'<div class="list">{lr}</div>')
        body.append(f'<div class="section cols"><div class="main"><h2>שיעורים</h2>{"".join(rows)}</div>'
                    + (f'<aside>{"".join(aside)}</aside>' if aside else "") + "</div>")
    elif c["readings"]:
        lr = "".join(f'<a href="{here(r)}"><span class="tag reading">קריאה</span><span class="fill">{esc(lesson_label(r))}</span></a>' for r in c["readings"])
        body.append(f'<div class="section"><h2>קריאות</h2><div class="list">{lr}</div></div>')

    bar = (brand(root) + f'<nav class="crumbs" aria-label="מיקום"><span>/</span><span>{esc(c["semester"])}</span><span>/</span><b>{esc(c["name"])}</b></nav><span class="grow"></span>'
           + f'<a class="iconbtn" href="{root}index.html#search" aria-label="חיפוש">{ICON_SEARCH}</a>')
    dst = OUT / c["dir"][0] / c["dir"][1] / "index.html"
    dst.parent.mkdir(parents=True, exist_ok=True)
    dst.write_text(page(f'{c["name"]} · סיכומי לימודים', root, "\n".join(body), bar), encoding="utf-8")


def course_card(c):
    return f'''<a class="card" href="{c["url"]}">
<span class="row">{type_chip(c["type"])}<span class="muted">עודכן {short_date(c["updated"])}</span></span>
<span class="name">{esc(c["name"])}</span>
<span class="muted">{esc(c["lecturer"])}</span>
<span class="row"><span>{count_line(c)}</span><span style="color:var(--accent);font-weight:500">לעמוד הקורס ←</span></span></a>'''


def write_home(courses, summaries):
    by_sem = {}
    for c in courses.values():
        by_sem.setdefault(c["semester"], []).append(c)
    sems = sorted(by_sem, key=semester_key, reverse=True)
    body = []
    current = sems[0]
    body.append(f'<p class="kicker">{esc(current)}</p><h1>הסמסטר שלי</h1>'
                f'<p class="lead">{len(summaries)} סיכומים · {len(courses)} קורסים</p>'
                f'<label class="search" id="search">{ICON_SEARCH}<input id="q" type="search" placeholder="חיפוש קורס, נושא, מושג או מחבר" aria-label="חיפוש" autocomplete="off"></label>'
                f'<div id="results" class="list" hidden></div>')
    body.append('<div class="section grid">' + "".join(course_card(c) for c in sorted(by_sem[current], key=lambda c: c["updated"], reverse=True)) + "</div>")
    recent = sorted(summaries, key=lambda s: (s["updated"], str(s["rel"])), reverse=True)[:6]
    rows = "".join(f'<a href="{url(*s["rel"].parts)}"><span class="tag {s["kind"]}">{esc(kind_label(s))}</span>'
                   f'<span class="fill">{esc(lesson_label(s) if s["kind"] == "reading" else s["title"])}</span>'
                   f'<span class="muted">{esc(s["course"]["name"])}</span></a>' for s in recent)
    body.append(f'<div class="section"><h2>נוסף לאחרונה</h2><div class="list">{rows}</div></div>')
    for sem in sems[1:]:
        body.append(f'<div class="section"><h2>{esc(sem)}</h2><div class="grid">' + "".join(course_card(c) for c in by_sem[sem]) + "</div></div>")
    body.append('<footer class="site section">האתר נבנה אוטומטית מתוך הסיכומים בכל עדכון.</footer>')
    body.append(SEARCH_JS)
    (OUT / "index.html").write_text(page("סיכומי לימודים", "", "\n".join(body), brand("") + '<span class="grow"></span>'), encoding="utf-8")


SEARCH_JS = """<script>
(function(){var q=document.getElementById('q'),out=document.getElementById('results'),data=null;
function norm(s){return (s||'').toLowerCase().replace(/[\\u0591-\\u05C7]/g,'').replace(/[׳״'"`]/g,'').replace(/\\s+/g,' ');}
function load(){if(data)return Promise.resolve(data);return fetch('search.json').then(function(r){return r.json();}).then(function(d){data=d;d.forEach(function(e){e.n=norm(e.t+' '+(e.x||'')+' '+e.c);});return d;});}
function esc(s){return s.replace(/[&<>"]/g,function(c){return {'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c];});}
function run(){var t=norm(q.value.trim());if(!t){out.hidden=true;out.innerHTML='';return;}
load().then(function(d){var words=t.split(' ');var hits=d.filter(function(e){return words.every(function(w){return e.n.indexOf(w)>=0;});}).slice(0,40);
out.hidden=false;out.innerHTML=hits.length?hits.map(function(e){return '<a href="'+e.u+'"><span class="tag '+e.k+'">'+esc(e.l)+'</span><span class="fill">'+esc(e.t)+(e.x?'<br><small class="muted">'+esc(e.x)+'</small>':'')+'</span><span class="muted">'+esc(e.c)+'</span></a>';}).join(''):'<a><span class="fill muted">לא נמצאו תוצאות</span></a>';});}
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
