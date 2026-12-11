#!/usr/bin/env python3
"""Build the public summaries site.

Copies every summary HTML file into an output folder, removes the old
Firebase login guard (so pages open without signing in), and writes a
home page (index.html) that lists the summaries by semester and course.

Usage: python3 .github/build_site.py [source_dir] [output_dir]
Your own files are never changed; only the output folder is written.
"""
import html
import os
import re
import shutil
import sys
from pathlib import Path
from urllib.parse import quote

SRC = Path(sys.argv[1] if len(sys.argv) > 1 else ".").resolve()
OUT = Path(sys.argv[2] if len(sys.argv) > 2 else "_site").resolve()

ASSET_EXT = {".html", ".css", ".js", ".svg"}
ARCHIVE_DIR = "אתר סיכומים"

GUARD_SCRIPT = re.compile(
    r"<script\b[^>]*>(?:(?!</script>).)*onAuthStateChanged(?:(?!</script>).)*</script>",
    re.S,
)
HIDDEN_BODY = re.compile(r"body\s*\{\s*display\s*:\s*none\s*;?\s*\}")
TITLE = re.compile(r"<title[^>]*>(.*?)</title>", re.S | re.I)


def natural_key(text):
    return [int(t) if t.isdigit() else t for t in re.split(r"(\d+)", text)]


def semester_key(name):
    year = 0 if "ראשונה" in name else 1 if "שניה" in name or "שנייה" in name else 2 if "שלישית" in name else 9
    sem = 0 if re.search(r"א['׳]", name) else 1 if re.search(r"ב['׳]", name) else 2
    return (name == ARCHIVE_DIR, year, sem, name)


def page_title(path, text):
    m = TITLE.search(text)
    title = html.unescape(m.group(1)).strip() if m else ""
    if not title or title.startswith("["):
        title = path.stem
    return " ".join(title.split())


def collect():
    pages = []
    for root, dirs, files in os.walk(SRC):
        rel_root = Path(root).relative_to(SRC)
        dirs[:] = [d for d in dirs if not d.startswith((".", "_site"))]
        for name in files:
            p = Path(root) / name
            if p.suffix.lower() not in ASSET_EXT:
                continue
            rel = rel_root / name
            if rel.parts and rel.parts[0].startswith("."):
                continue
            pages.append(rel)
    return pages


def build():
    if OUT.exists():
        shutil.rmtree(OUT)
    OUT.mkdir(parents=True)
    groups = {}
    for rel in collect():
        src, dst = SRC / rel, OUT / rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        if rel.suffix.lower() != ".html":
            shutil.copy2(src, dst)
            continue
        text = src.read_text(encoding="utf-8", errors="replace")
        text = GUARD_SCRIPT.sub("", text)
        text = HIDDEN_BODY.sub("", text)
        dst.write_text(text, encoding="utf-8")
        if len(rel.parts) < 2:
            continue
        semester = rel.parts[0].strip()
        course = rel.parts[1].strip() if len(rel.parts) > 2 else "כללי"
        groups.setdefault(semester, {}).setdefault(course, []).append(
            (page_title(rel, text), "/".join(quote(p) for p in rel.parts), rel)
        )
    (OUT / "index.html").write_text(render(groups), encoding="utf-8")
    (OUT / ".nojekyll").write_text("")
    total = sum(len(v) for c in groups.values() for v in c.values())
    print(f"Built {total} summaries into {OUT}")


def render(groups):
    sections = []
    for semester in sorted(groups, key=semester_key):
        is_archive = semester == ARCHIVE_DIR
        label = "ארכיון ותבניות" if is_archive else semester
        courses = []
        for course in sorted(groups[semester], key=natural_key):
            items = sorted(groups[semester][course], key=lambda x: natural_key(str(x[2])))
            links = "\n".join(
                f'<li><a href="{href}">{html.escape(title)}</a></li>' for title, href, _ in items
            )
            courses.append(
                f'<details class="course"{"" if is_archive else " open"}>'
                f'<summary><span>{html.escape(course)}</span><span class="count">{len(items)}</span></summary>'
                f"<ul>{links}</ul></details>"
            )
        sections.append(
            f'<section class="semester{" archive" if is_archive else ""}"><h2>{html.escape(label)}</h2>'
            + "\n".join(courses)
            + "</section>"
        )
    return PAGE.replace("{{SECTIONS}}", "\n".join(sections))


PAGE = """<!DOCTYPE html>
<html lang="he" dir="rtl">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>סיכומי לימודים · רייכמן</title>
<style>
  :root { --bg:#f7f6f2; --card:#fff; --text:#1d1d1f; --muted:#6b6b70; --line:#e4e2dc; --accent:#1f5fbf; }
  @media (prefers-color-scheme: dark) {
    :root { --bg:#141416; --card:#1e1e22; --text:#ececef; --muted:#9a9aa2; --line:#2e2e34; --accent:#7fb0ff; }
  }
  * { box-sizing:border-box; }
  body { margin:0; background:var(--bg); color:var(--text);
         font-family:"Assistant","Heebo",system-ui,-apple-system,"Segoe UI",Arial,sans-serif; line-height:1.6; }
  main { max-width:860px; margin:0 auto; padding:48px 20px 80px; }
  header h1 { font-size:2rem; margin:0 0 4px; }
  header p { color:var(--muted); margin:0 0 24px; }
  #q { width:100%; padding:12px 16px; font-size:1rem; border:1px solid var(--line); border-radius:12px;
       background:var(--card); color:var(--text); margin-bottom:32px; }
  h2 { font-size:1.25rem; margin:36px 0 12px; padding-bottom:6px; border-bottom:2px solid var(--line); }
  .archive h2 { color:var(--muted); }
  details.course { background:var(--card); border:1px solid var(--line); border-radius:12px; margin:10px 0; }
  summary { cursor:pointer; padding:14px 18px; font-weight:600; display:flex; justify-content:space-between; gap:12px; }
  .count { color:var(--muted); font-weight:400; font-size:.9rem; }
  ul { list-style:none; margin:0; padding:0 18px 12px; }
  li { border-top:1px solid var(--line); }
  li a { display:block; padding:9px 0; color:var(--accent); text-decoration:none; }
  li a:hover { text-decoration:underline; }
  .hidden { display:none !important; }
</style>
</head>
<body>
<main>
  <header>
    <h1>סיכומי לימודים</h1>
    <p>תואר ראשון בממשל, אוניברסיטת רייכמן · סיכומי שיעורים ומקורות</p>
  </header>
  <input id="q" type="search" placeholder="חיפוש סיכום או קורס…" aria-label="חיפוש">
  {{SECTIONS}}
</main>
<script>
  const q = document.getElementById('q');
  q.addEventListener('input', () => {
    const t = q.value.trim().toLowerCase();
    document.querySelectorAll('details.course').forEach(d => {
      const courseHit = d.querySelector('summary').textContent.toLowerCase().includes(t);
      let any = false;
      d.querySelectorAll('li').forEach(li => {
        const hit = !t || courseHit || li.textContent.toLowerCase().includes(t);
        li.classList.toggle('hidden', !hit); any = any || hit;
      });
      d.classList.toggle('hidden', !any);
      if (t) d.open = any;
    });
    document.querySelectorAll('section.semester').forEach(s =>
      s.classList.toggle('hidden', !s.querySelector('details.course:not(.hidden)')));
  });
</script>
</body>
</html>
"""

if __name__ == "__main__":
    build()
