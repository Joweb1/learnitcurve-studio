#!/usr/bin/env python3
"""
Package Jovibe Video Studio into portable distribution artifacts:
  1. dist/jovibe-video-studio-skill.zip   (portable AI skill & engine bundle, zero caches/secrets)
  2. dist/jovibe-video-studio-manual.pdf  (formatted, readable studio manual compiled from all 14 docs)
"""

from __future__ import annotations

import html
import json
import re
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DIST_DIR = ROOT / "dist"

EXCLUDE_DIRS = {"__pycache__", ".git", ".venv", "analysis", "dist", "rendered", "test_e_audio", "logs"}
EXCLUDE_SUFFIXES = {".pyc", ".pyo", ".mp4", ".log"}

MANUAL_ORDER = [
    ("README.md", "1. Overview & Quickstart"),
    ("SKILL.md", "2. AI Agent Skill Specification"),
    ("references/learnitcurve_content_standard.md", "3. LearnItCurve Content Creation Standard"),
    ("docs/SOURCE_MATERIAL_ANALYSIS.md", "4. Source Material Analysis"),
    ("docs/RESEARCH_AND_TECHNOLOGY_DECISIONS.md", "5. Research & Technology Decisions"),
    ("docs/PRODUCTION_MANUAL.md", "6. End-to-End Production Manual"),
    ("docs/STORYBOARD_AND_SHOT_PLANNING.md", "7. Storyboard & Shot Planning"),
    ("docs/CHARACTER_ANIMATION_GUIDE.md", "8. Character Animation & Rigging Guide"),
    ("docs/VIDEO_EDITING_GUIDE.md", "9. Video Editing & Multi-Track Timeline Guide"),
    ("docs/TRANSITIONS_REFERENCE.md", "10. Scene Transitions Reference (All 13)"),
    ("docs/SOUND_DESIGN_GUIDE.md", "11. Sound Design & Audio Mixing Guide"),
    ("docs/QUALITY_CONTROL.md", "12. Quality Control & Visual QA"),
    ("docs/INSTALLATION_UBUNTU.md", "13. Installation Guide (Ubuntu & Termux ARM64)"),
    ("docs/TROUBLESHOOTING.md", "14. Troubleshooting Guide"),
    ("docs/ASSET_LICENSING.md", "15. Asset Licensing & Attribution"),
]


def build_skill_zip() -> Path:
    DIST_DIR.mkdir(parents=True, exist_ok=True)
    zip_path = DIST_DIR / "learnitcurve-studio-skill.zip"
    file_count = 0
    with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6) as zf:
        for item in sorted(ROOT.rglob("*")):
            if not item.is_file():
                continue
            rel = item.relative_to(ROOT)
            parts = rel.parts
            if any(p in EXCLUDE_DIRS or p.startswith(".work_") for p in parts):
                continue
            if item.name == ".env" or item.suffix.lower() in EXCLUDE_SUFFIXES:
                continue
            arcname = Path("learnitcurve-studio") / rel
            zf.write(item, arcname.as_posix())
            file_count += 1
    print(f"Built {zip_path} ({file_count} files, {zip_path.stat().st_size:,} bytes)")
    return zip_path


def _md_inline(text: str) -> str:
    s = html.escape(text)
    s = re.sub(r"`([^`]+)`", r"<code>\1</code>", s)
    s = re.sub(r"\*\*([^*]+)\*\*", r"<strong>\1</strong>", s)
    s = re.sub(r"\*([^*]+)\*", r"<em>\1</em>", s)
    s = re.sub(r"\[([^\]]+)\]\((https?://[^)]+)\)", r'<a href="\2">\1</a>', s)
    return s


def markdown_to_html(md_text: str) -> str:
    """Clean, dependency-free Markdown-to-HTML converter supporting headings, tables, code blocks, lists & quotes."""
    # Strip YAML frontmatter if present
    if md_text.startswith("---\n"):
        end_fm = md_text.find("\n---\n", 4)
        if end_fm != -1:
            md_text = md_text[end_fm + 5 :]

    lines = md_text.splitlines()
    out: list[str] = []
    in_code = False
    code_buf: list[str] = []
    in_ul = False
    in_ol = False
    table_rows: list[list[str]] = []

    def close_lists() -> None:
        nonlocal in_ul, in_ol
        if in_ul:
            out.append("</ul>")
            in_ul = False
        if in_ol:
            out.append("</ol>")
            in_ol = False

    def flush_table() -> None:
        nonlocal table_rows
        if not table_rows:
            return
        out.append("<table>")
        for ri, row in enumerate(table_rows):
            # Skip markdown separator row (|---|---|)
            if ri == 1 and all(re.match(r"^:?-{2,}:?$", c.strip()) for c in row):
                continue
            tag = "th" if ri == 0 else "td"
            out.append("<tr>" + "".join(f"<{tag}>{_md_inline(c.strip())}</{tag}>" for c in row) + "</tr>")
        out.append("</table>")
        table_rows = []

    for raw in lines:
        if raw.strip().startswith("```"):
            flush_table()
            close_lists()
            if not in_code:
                in_code = True
                code_buf = []
            else:
                out.append("<pre><code>" + html.escape("\n".join(code_buf)) + "</code></pre>")
                in_code = False
            continue
        if in_code:
            code_buf.append(raw)
            continue

        stripped = raw.strip()
        if not stripped:
            flush_table()
            close_lists()
            continue

        if stripped.startswith("|") and stripped.endswith("|"):
            close_lists()
            cells = [c for c in stripped.strip("|").split("|")]
            table_rows.append(cells)
            continue
        else:
            flush_table()

        if stripped == "---":
            close_lists()
            out.append("<hr/>")
            continue

        m_h = re.match(r"^(#{1,4})\s+(.*)$", stripped)
        if m_h:
            close_lists()
            lvl = len(m_h.group(1))
            out.append(f"<h{lvl}>{_md_inline(m_h.group(2))}</h{lvl}>")
            continue

        if stripped.startswith("> "):
            close_lists()
            out.append(f"<blockquote>{_md_inline(stripped[2:])}</blockquote>")
            continue

        if re.match(r"^[-*]\s+", stripped):
            if in_ol:
                out.append("</ol>")
                in_ol = False
            if not in_ul:
                out.append("<ul>")
                in_ul = True
            out.append(f"<li>{_md_inline(re.sub(r'^[-*]\\s+', '', stripped))}</li>")
            continue

        if re.match(r"^\d+\.\s+", stripped):
            if in_ul:
                out.append("</ul>")
                in_ul = False
            if not in_ol:
                out.append("<ol>")
                in_ol = True
            out.append(f"<li>{_md_inline(re.sub(r'^\\d+\\.\\s+', '', stripped))}</li>")
            continue

        close_lists()
        out.append(f"<p>{_md_inline(stripped)}</p>")

    flush_table()
    close_lists()
    return "\n".join(out)


def build_pdf_manual() -> Path:
    from playwright.sync_api import sync_playwright

    DIST_DIR.mkdir(parents=True, exist_ok=True)
    pdf_path = DIST_DIR / "learnitcurve-studio-manual.pdf"

    toc_items = []
    sections_html = []
    for idx, (rel_path, label) in enumerate(MANUAL_ORDER, start=1):
        p = ROOT / rel_path
        if not p.is_file():
            continue
        anchor = f"sec_{idx:02d}"
        toc_items.append(f'<li><a href="#{anchor}">{html.escape(label)}</a> <span class="muted">({html.escape(rel_path)})</span></li>')
        body = markdown_to_html(p.read_text(encoding="utf-8"))
        sections_html.append(f'<section id="{anchor}" class="chapter"><div class="chap-tag">{html.escape(label)}</div>{body}</section>')

    full_html = f"""<!doctype html>
<html>
<head>
<meta charset="utf-8"/>
<title>Learnitcurve Studio — Complete Engineering & Production Manual</title>
<style>
  @page {{ size: A4; margin: 18mm 16mm 20mm 16mm; }}
  body {{ font-family: "DejaVu Sans", Arial, sans-serif; color: #1E293B; line-height: 1.5; font-size: 10pt; }}
  .cover {{ page-break-after: always; padding: 36mm 10mm 10mm 10mm; border-left: 6px solid #D97736; }}
  .cover h1 {{ font-size: 28pt; color: #1E293B; margin: 0 0 8pt 0; }}
  .cover .sub {{ font-size: 13pt; color: #475569; margin-bottom: 24pt; }}
  .cover .meta {{ font-size: 9.5pt; color: #64748B; background: #FCFBF7; border: 1px solid #E2D9C8; padding: 12pt; border-radius: 6px; }}
  .toc {{ page-break-after: always; }}
  .toc h2 {{ color: #1E293B; border-bottom: 2px solid #D97736; padding-bottom: 4pt; }}
  .toc ol {{ line-height: 1.85; }}
  .toc a {{ color: #2563EB; text-decoration: none; font-weight: 600; }}
  .muted {{ color: #64748B; font-size: 8.5pt; }}
  .chapter {{ page-break-before: always; }}
  .chap-tag {{ font-size: 8.5pt; text-transform: uppercase; letter-spacing: 0.8px; color: #D97736; font-weight: 700; margin-bottom: 4pt; }}
  h1 {{ font-size: 17pt; color: #0F172A; border-bottom: 1.5px solid #E2E8F0; padding-bottom: 4pt; margin-top: 4pt; }}
  h2 {{ font-size: 12.5pt; color: #1E3A5F; margin-top: 14pt; margin-bottom: 6pt; }}
  h3 {{ font-size: 10.5pt; color: #334155; margin-top: 10pt; margin-bottom: 4pt; }}
  p {{ margin: 5pt 0; }}
  ul, ol {{ margin: 4pt 0 8pt 18pt; padding: 0; }}
  li {{ margin: 2pt 0; }}
  code {{ font-family: "DejaVu Sans Mono", monospace; background: #F1F5F9; padding: 1px 4px; border-radius: 3px; font-size: 8.6pt; }}
  pre {{ background: #0F172A; color: #F8FAFC; padding: 9pt; border-radius: 6px; overflow-x: hidden; white-space: pre-wrap; word-break: break-word; font-size: 8pt; line-height: 1.4; }}
  pre code {{ background: transparent; color: inherit; padding: 0; }}
  table {{ width: 100%; border-collapse: collapse; margin: 8pt 0 12pt 0; font-size: 8.5pt; }}
  th {{ background: #F8FAFC; color: #0F172A; font-weight: 700; text-align: left; border: 1px solid #CBD5E1; padding: 5pt 6pt; }}
  td {{ border: 1px solid #E2E8F0; padding: 4.5pt 6pt; vertical-align: top; }}
  blockquote {{ border-left: 3px solid #2563EB; background: #F8FAFC; padding: 6pt 10pt; margin: 8pt 0; color: #334155; }}
  hr {{ border: none; border-top: 1px solid #E2E8F0; margin: 12pt 0; }}
</style>
</head>
<body>
  <div class="cover">
    <h1>Learnitcurve Studio</h1>
    <div class="sub">Complete Engineering Architecture, Educational Content Standard &amp; AI Skill Manual</div>
    <div class="meta">
      <strong>Version:</strong> 1.0.0 &nbsp;|&nbsp; <strong>Date:</strong> December 23, 2026<br/>
      <strong>Capabilities:</strong> LearnItCurve Educational Content Creation Standard (5–10 min, 5 Flow Teacher Scenes, JAMB/WAEC/NECO Past Questions, 11-Item Review Gate) · Clean Watermark-Free Whiteboard + Silent Learning Pauses · Selective Hand-Drawn 2D Story Animation · Local Web Studio Asset Manager · Multi-Track FFmpeg Editor (13 Transitions)<br/>
      <strong>Target Platforms:</strong> Ubuntu Linux (x86_64 &amp; ARM64) &amp; Android Termux
    </div>
  </div>
  <div class="toc">
    <h2>Table of Contents</h2>
    <ol>{''.join(toc_items)}</ol>
  </div>
  {''.join(sections_html)}
</body>
</html>
"""
    tmp_html = DIST_DIR / "_manual_build.html"
    tmp_html.write_text(full_html, encoding="utf-8")
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)
            page = browser.new_page()
            page.goto(tmp_html.as_uri(), wait_until="load")
            page.pdf(
                path=str(pdf_path),
                format="A4",
                print_background=True,
                display_header_footer=True,
                header_template='<div style="font-size:8px;color:#94A3B8;width:100%;text-align:right;padding-right:16mm;">Learnitcurve Studio Manual v1.0</div>',
                footer_template='<div style="font-size:8px;color:#64748B;width:100%;text-align:center;">Page <span class="pageNumber"></span> of <span class="totalPages"></span></div>',
                margin={"top": "18mm", "bottom": "20mm", "left": "16mm", "right": "16mm"},
            )
            browser.close()
    finally:
        tmp_html.unlink(missing_ok=True)
    print(f"Built {pdf_path} ({pdf_path.stat().st_size:,} bytes)")
    return pdf_path


def main() -> None:
    z = build_skill_zip()
    pdf = build_pdf_manual()
    print(json.dumps({"ok": True, "zip": str(z), "pdf": str(pdf)}, indent=2))


if __name__ == "__main__":
    main()
