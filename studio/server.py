#!/usr/bin/env python3
"""
Jovibe Video Studio — Local-First Web Asset Manager & Video Viewer.

Zero external web framework required (pure Python 3 standard library ThreadingHTTPServer):
  - Runs on Ubuntu Linux (x86_64/ARM64) and Android Termux with <40 MB RAM
  - View all video projects & finished MP4 renders in one clean dashboard
  - Create new video projects with custom title, aspect ratio, and Creative Direction/Script
  - Upload Master Audio (ElevenLabs / AI Studio), Teacher Clips (Google Flow ~10s),
    External Video/Animation Clips, Images/Character References, Custom SFX/Music, & Docs
  - Attach per-file usage notes so Antigravity knows exactly where/how to use each asset
  - Full HTTP Byte-Range streaming for smooth browser <video> playback & QA contact sheet viewing
"""

from __future__ import annotations

import argparse
import html
import json
import mimetypes
import os
import re
import shutil
import sys
import urllib.parse
from datetime import datetime, timezone
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

STUDIO_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_PROJECTS_ROOT = Path(os.environ.get("JOVIBE_PROJECTS_ROOT") or (STUDIO_ROOT / "projects"))

ASSET_CATEGORIES = {
    "audio": {"label": "Master Audio", "desc": "ElevenLabs, AI Studio, or recorded master narration (leave empty for AI TTS)"},
    "teacher": {"label": "Teacher Scenes (~10s)", "desc": "Google Flow / Veo teacher clips (audio extracted for sync only, muted -an in final)"},
    "animation": {"label": "External Video / Animation", "desc": "Additional clips or B-roll to incorporate into the timeline"},
    "images": {"label": "Images & Character Refs", "desc": "Illustrations, diagrams, photos, or character reference sheets"},
    "sfx": {"label": "Custom SFX & Music", "desc": "Optional custom sound effects or music tracks"},
    "references": {"label": "Scripts & References", "desc": "Past exam questions (WAEC/JAMB), PDFs, or reference notes"},
    "output": {"label": "Rendered Outputs", "desc": "Preview and final MP4 renders plus QA contact sheets"},
}

PROJECT_FOLDERS = ["audio", "teacher", "animation", "images", "images/generated", "sfx", "characters", "script", "references", "output", "logs"]


def slugify(text: str) -> str:
    s = re.sub(r"[^a-zA-Z0-9]+", "-", text.strip().lower()).strip("-")
    return s or f"project-{datetime.now().strftime('%Y%m%d-%H%M%S')}"


def safe_filename(name: str) -> str:
    base = Path(name).name
    cleaned = re.sub(r"[^a-zA-Z0-9._-]+", "_", base).strip("._")
    return cleaned or f"upload_{datetime.now().strftime('%H%M%S')}.bin"


def ensure_project(projects_root: Path, slug: str, title: str = "", aspect: str = "16:9", direction: str = "") -> Path:
    pdir = projects_root / slug
    for sub in PROJECT_FOLDERS:
        (pdir / sub).mkdir(parents=True, exist_ok=True)
    meta_p = pdir / "project.json"
    if not meta_p.is_file():
        meta = {
            "project_id": slug,
            "title": title or slug.replace("-", " ").title(),
            "aspect_ratio": aspect,
            "created_at": datetime.now(timezone.utc).isoformat(),
            "creative_direction": direction,
            "assets": {},
        }
        meta_p.write_text(json.dumps(meta, indent=2, ensure_ascii=False), encoding="utf-8")
    if direction:
        (pdir / "script" / "direction.md").write_text(direction, encoding="utf-8")
    return pdir


def load_project_meta(pdir: Path) -> dict[str, Any]:
    meta_p = pdir / "project.json"
    if meta_p.is_file():
        return json.loads(meta_p.read_text(encoding="utf-8"))
    return {"project_id": pdir.name, "title": pdir.name, "aspect_ratio": "16:9", "creative_direction": "", "assets": {}}


def save_project_meta(pdir: Path, meta: dict[str, Any]) -> None:
    (pdir / "project.json").write_text(json.dumps(meta, indent=2, ensure_ascii=False), encoding="utf-8")


def list_project_files(pdir: Path) -> dict[str, list[dict[str, Any]]]:
    meta = load_project_meta(pdir)
    notes_map = meta.get("assets", {})
    out: dict[str, list[dict[str, Any]]] = {cat: [] for cat in ASSET_CATEGORIES}
    for cat in ASSET_CATEGORIES:
        folder = pdir / cat
        if not folder.is_dir():
            continue
        for item in sorted(folder.rglob("*")):
            if not item.is_file() or any(part.startswith(".") for part in item.relative_to(pdir).parts):
                continue
            rel = item.relative_to(pdir).as_posix()
            out[cat].append(
                {
                    "name": item.name,
                    "rel_path": rel,
                    "size_bytes": item.stat().st_size,
                    "note": notes_map.get(rel, ""),
                    "is_video": item.suffix.lower() in {".mp4", ".webm", ".mov", ".m4v"},
                    "is_image": item.suffix.lower() in {".png", ".jpg", ".jpeg", ".webp", ".gif"},
                    "is_audio": item.suffix.lower() in {".wav", ".mp3", ".m4a", ".ogg", ".aac"},
                }
            )
    return out


def parse_multipart_upload(headers: Any, rfile: Any, max_bytes: int = 1024 * 1024 * 1024) -> tuple[dict[str, str], list[tuple[str, str, bytes]]]:
    """Minimal dependency-free multipart/form-data parser supporting file uploads + form fields."""
    ctype = headers.get("Content-Type", "")
    m = re.search(r"boundary=([^;]+)", ctype)
    if not m:
        raise ValueError("Missing multipart boundary")
    boundary = m.group(1).strip().strip('"').encode("utf-8")
    length = int(headers.get("Content-Length", "0"))
    if length <= 0 or length > max_bytes:
        raise ValueError(f"Invalid Content-Length: {length}")
    body = rfile.read(length)
    delimiter = b"--" + boundary
    fields: dict[str, str] = {}
    files: list[tuple[str, str, bytes]] = []
    for part in body.split(delimiter)[1:]:
        if part.startswith(b"--") or not part.strip():
            continue
        if part.startswith(b"\r\n"):
            part = part[2:]
        if part.endswith(b"\r\n"):
            part = part[:-2]
        sep = part.find(b"\r\n\r\n")
        if sep == -1:
            continue
        hdr_raw = part[:sep].decode("utf-8", "ignore")
        payload = part[sep + 4 :]
        name_m = re.search(r'name="([^"]+)"', hdr_raw)
        fname_m = re.search(r'filename="([^"]*)"', hdr_raw)
        if not name_m:
            continue
        field_name = name_m.group(1)
        if fname_m and fname_m.group(1):
            files.append((field_name, fname_m.group(1), payload))
        else:
            fields[field_name] = payload.decode("utf-8", "replace")
    return fields, files


CSS_STYLE = """
:root { --bg:#0f172a; --card:#1e293b; --border:#334155; --text:#f8fafc; --muted:#94a3b8; --accent:#e88d38; --blue:#38bdf8; --green:#10b981; }
* { box-sizing:border-box; }
body { margin:0; font-family:system-ui,-apple-system,sans-serif; background:var(--bg); color:var(--text); line-height:1.5; }
header { background:#111827; border-bottom:1px solid var(--border); padding:16px 24px; display:flex; justify-content:space-between; align-items:center; flex-wrap:wrap; gap:12px; }
header a { color:var(--text); text-decoration:none; font-weight:700; font-size:1.2rem; }
.badge { background:#1e3a5f; color:var(--blue); padding:3px 10px; border-radius:999px; font-size:.78rem; font-weight:600; }
main { max-width:1180px; margin:24px auto; padding:0 18px 60px; }
.grid { display:grid; grid-template-columns:repeat(auto-fill,minmax(310px,1fr)); gap:18px; }
.card { background:var(--card); border:1px solid var(--border); border-radius:12px; padding:18px; }
h1,h2,h3 { margin-top:0; }
input,textarea,select { width:100%; background:#0f172a; color:var(--text); border:1px solid var(--border); border-radius:8px; padding:10px; font:inherit; margin:6px 0 12px; }
button,.btn { background:var(--accent); color:#111827; border:none; border-radius:8px; padding:10px 16px; font-weight:700; cursor:pointer; text-decoration:none; display:inline-block; }
button.secondary,.btn.secondary { background:#334155; color:var(--text); }
.file-row { display:flex; justify-content:space-between; align-items:center; gap:10px; padding:8px 10px; background:#0f172a; border:1px solid #263447; border-radius:8px; margin-bottom:8px; font-size:.9rem; }
.muted { color:var(--muted); font-size:.86rem; }
video { width:100%; border-radius:10px; background:#000; max-height:460px; }
img.qa { width:100%; border-radius:8px; border:1px solid var(--border); margin-top:8px; }
pre.prompt { background:#0b1220; border:1px solid var(--border); padding:12px; border-radius:8px; white-space:pre-wrap; font-size:.88rem; color:#fde68a; }
"""


def render_dashboard_html(projects_root: Path) -> str:
    projects = []
    if projects_root.is_dir():
        for d in sorted(projects_root.iterdir(), key=lambda x: x.stat().st_mtime, reverse=True):
            if d.is_dir() and not d.name.startswith("."):
                meta = load_project_meta(d)
                files = list_project_files(d)
                videos = [f for f in files["output"] if f["is_video"]]
                projects.append((d.name, meta, files, videos))

    cards_html = []
    for slug, meta, files, videos in projects:
        latest_vid = (
            f'<video controls preload="metadata" src="/media/{urllib.parse.quote(slug)}/{urllib.parse.quote(videos[-1]["rel_path"])}"></video>'
            if videos
            else '<div class="muted" style="padding:28px;text-align:center;border:1px dashed #334155;border-radius:8px;">No rendered video yet</div>'
        )
        counts = f"Audio: {len(files['audio'])} · Teacher: {len(files['teacher'])} · Clips: {len(files['animation'])} · Images: {len(files['images'])} · Outputs: {len(videos)}"
        cards_html.append(
            f"""<div class="card">
              <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:8px;">
                <h3 style="margin:0;">{html.escape(meta.get('title', slug))}</h3>
                <span class="badge">{html.escape(meta.get('aspect_ratio', '16:9'))}</span>
              </div>
              {latest_vid}
              <p class="muted" style="margin:10px 0;">{counts}</p>
              <a class="btn" href="/project/{urllib.parse.quote(slug)}">Open Workspace &amp; Upload Assets</a>
            </div>"""
        )

    return f"""<!doctype html><html><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Learnitcurve Studio</title><style>{CSS_STYLE}</style></head><body>
<header><a href="/">Learnitcurve Studio</a><span class="badge">Local Hybrid Studio · Zero-Dependency Server</span></header>
<main>
  <div class="card" style="margin-bottom:24px;">
    <h2>Create New Video Project</h2>
    <form method="POST" action="/api/projects/create">
      <div style="display:grid;grid-template-columns:2fr 1fr;gap:14px;">
        <div><label>Project Title</label><input name="title" required placeholder="e.g., Cell Biology Lesson 01 — Lagos Morning Edition"></div>
        <div><label>Aspect Ratio</label><select name="aspect_ratio"><option value="16:9">16:9 Landscape (1080p)</option><option value="9:16">9:16 Vertical (Reels/Shorts)</option><option value="1:1">1:1 Square</option></select></div>
      </div>
      <label>Creative Direction / Script / Instructions for Antigravity</label>
      <textarea name="creative_direction" rows="3" placeholder="Tell Antigravity how you want this video structured (tone, pacing, where to place teacher scenes, 2D animations, and clean whiteboard diagrams)..."></textarea>
      <button type="submit">+ Create Video Project</button>
    </form>
  </div>
  <h2>All Studio Projects ({len(projects)})</h2>
  <div class="grid">{''.join(cards_html) if cards_html else '<p class="muted">No projects yet. Create your first video project above.</p>'}</div>
</main></body></html>"""


def render_project_html(projects_root: Path, slug: str) -> str:
    pdir = projects_root / slug
    meta = load_project_meta(pdir)
    files = list_project_files(pdir)
    videos = [f for f in files["output"] if f["is_video"]]
    qa_sheets = [f for f in files["output"] if f["is_image"]]

    cat_blocks = []
    for cat, info in ASSET_CATEGORIES.items():
        if cat == "output":
            continue
        rows = []
        for f in files[cat]:
            kb = f["size_bytes"] / 1024.0
            sz = f"{kb/1024:.2f} MB" if kb > 1024 else f"{kb:.1f} KB"
            note_html = f'<div class="muted">Note: {html.escape(f["note"])}</div>' if f["note"] else ""
            rows.append(
                f"""<div class="file-row"><div><strong>{html.escape(f['name'])}</strong> <span class="muted">({sz})</span>{note_html}</div>
                <a class="btn secondary" style="padding:5px 10px;font-size:.8rem;" href="/media/{urllib.parse.quote(slug)}/{urllib.parse.quote(f['rel_path'])}" target="_blank">View</a></div>"""
            )
        cat_blocks.append(
            f"""<div class="card">
              <h3>{html.escape(info['label'])}</h3>
              <p class="muted">{html.escape(info['desc'])}</p>
              <form method="POST" action="/api/projects/{urllib.parse.quote(slug)}/upload" enctype="multipart/form-data">
                <input type="hidden" name="category" value="{cat}">
                <input type="file" name="file" required>
                <input type="text" name="note" placeholder="Optional instruction (e.g., use at 1:20 or teacher intro clip)">
                <button type="submit">Upload to {cat}/</button>
              </form>
              <div style="margin-top:12px;">{''.join(rows) if rows else '<div class="muted">No files uploaded yet.</div>'}</div>
            </div>"""
        )

    out_html = []
    for v in videos:
        url = f"/media/{urllib.parse.quote(slug)}/{urllib.parse.quote(v['rel_path'])}"
        out_html.append(f'<div style="margin-bottom:18px;"><h4>{html.escape(v["name"])}</h4><video controls src="{url}"></video></div>')
    for img in qa_sheets:
        url = f"/media/{urllib.parse.quote(slug)}/{urllib.parse.quote(img['rel_path'])}"
        out_html.append(f'<div style="margin-bottom:14px;"><div class="muted">QA Sheet: {html.escape(img["name"])}</div><img class="qa" src="{url}"/></div>')

    agent_prompt = (
        f"Use the jovibe-video-studio skill to inspect project '{slug}' "
        f"(run python3 scripts/inspect_project.py {pdir}), follow my creative direction in script/direction.md, "
        f"sync any uploaded teacher/video clips to the master audio (muting clip audio -an), "
        f"use uploaded images where noted, animate 2D cartoon + clean whiteboard scenes for the rest, "
        f"and save the finished video to {pdir / 'output' / 'final_video.mp4'}."
    )

    return f"""<!doctype html><html><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>{html.escape(meta.get('title', slug))} — Jovibe Studio</title><style>{CSS_STYLE}</style></head><body>
<header><a href="/">← All Projects</a><div><strong>{html.escape(meta.get('title', slug))}</strong> <span class="badge">{html.escape(meta.get('aspect_ratio', '16:9'))}</span></div></header>
<main>
  <div class="card" style="margin-bottom:20px;">
    <h2>Creative Direction &amp; Script (Your Control Panel)</h2>
    <form method="POST" action="/api/projects/{urllib.parse.quote(slug)}/direction">
      <textarea name="creative_direction" rows="5">{html.escape(meta.get('creative_direction', ''))}</textarea>
      <button type="submit">Save Direction</button>
    </form>
    <h3 style="margin-top:16px;">Ready-to-Paste Antigravity Prompt</h3>
    <pre class="prompt">{html.escape(agent_prompt)}</pre>
  </div>
  <div class="card" style="margin-bottom:20px;">
    <h2>Rendered Videos &amp; Visual QA ({len(videos)} videos)</h2>
    {''.join(out_html) if out_html else '<p class="muted">No outputs rendered yet. Upload assets below (or leave empty for full autonomous generation) and prompt Antigravity.</p>'}
  </div>
  <h2>Upload Studio Assets</h2>
  <div class="grid">{''.join(cat_blocks)}</div>
</main></body></html>"""


def make_handler(projects_root: Path):
    class StudioHandler(BaseHTTPRequestHandler):
        def log_message(self, fmt: str, *args: Any) -> None:
            pass

        def _send_html(self, body: str, status: int = 200) -> None:
            data = body.encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def _send_json(self, obj: Any, status: int = 200) -> None:
            data = json.dumps(obj, indent=2, ensure_ascii=False).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

        def _redirect(self, loc: str) -> None:
            self.send_response(HTTPStatus.SEE_OTHER)
            self.send_header("Location", loc)
            self.end_headers()

        def _serve_media(self, slug: str, rel_path: str) -> None:
            pdir = (projects_root / slug).resolve()
            target = (pdir / rel_path).resolve()
            if not str(target).startswith(str(pdir)) or not target.is_file():
                self.send_error(404, "File not found")
                return
            size = target.stat().st_size
            ctype, _ = mimetypes.guess_type(str(target))
            ctype = ctype or "application/octet-stream"
            rng = self.headers.get("Range")
            if rng and rng.startswith("bytes="):
                m = re.match(r"bytes=(\d+)-(\d*)", rng)
                if m:
                    st = int(m.group(1))
                    en = int(m.group(2)) if m.group(2) else size - 1
                    en = min(en, size - 1)
                    chunk_len = max(0, en - st + 1)
                    self.send_response(206)
                    self.send_header("Content-Type", ctype)
                    self.send_header("Accept-Ranges", "bytes")
                    self.send_header("Content-Range", f"bytes {st}-{en}/{size}")
                    self.send_header("Content-Length", str(chunk_len))
                    self.end_headers()
                    with target.open("rb") as fp:
                        fp.seek(st)
                        rem = chunk_len
                        while rem > 0:
                            buf = fp.read(min(262144, rem))
                            if not buf:
                                break
                            self.wfile.write(buf)
                            rem -= len(buf)
                    return
            self.send_response(200)
            self.send_header("Content-Type", ctype)
            self.send_header("Accept-Ranges", "bytes")
            self.send_header("Content-Length", str(size))
            self.end_headers()
            with target.open("rb") as fp:
                shutil.copyfileobj(fp, self.wfile, length=262144)

        def do_GET(self) -> None:
            parsed = urllib.parse.urlparse(self.path)
            path = urllib.parse.unquote(parsed.path)
            if path == "/api/health":
                self._send_json({"ok": True, "projects_root": str(projects_root)})
            elif path == "/api/projects":
                items = [d.name for d in sorted(projects_root.iterdir()) if d.is_dir() and not d.name.startswith(".")] if projects_root.is_dir() else []
                self._send_json({"projects": items})
            elif path == "/" or path == "":
                self._send_html(render_dashboard_html(projects_root))
            elif path.startswith("/project/"):
                slug = path[len("/project/") :].strip("/")
                if not (projects_root / slug).is_dir():
                    self.send_error(404, "Project not found")
                    return
                self._send_html(render_project_html(projects_root, slug))
            elif path.startswith("/media/"):
                rest = path[len("/media/") :]
                parts = rest.split("/", 1)
                if len(parts) == 2:
                    self._serve_media(parts[0], parts[1])
                else:
                    self.send_error(400)
            else:
                self.send_error(404)

        def do_POST(self) -> None:
            parsed = urllib.parse.urlparse(self.path)
            path = urllib.parse.unquote(parsed.path)
            if path == "/api/projects/create":
                length = int(self.headers.get("Content-Length", "0"))
                form = urllib.parse.parse_qs(self.rfile.read(length).decode("utf-8"))
                title = (form.get("title") or ["Untitled"])[0]
                aspect = (form.get("aspect_ratio") or ["16:9"])[0]
                direction = (form.get("creative_direction") or [""])[0]
                slug = slugify(title)
                ensure_project(projects_root, slug, title=title, aspect=aspect, direction=direction)
                self._redirect(f"/project/{urllib.parse.quote(slug)}")
                return
            m_dir = re.match(r"^/api/projects/([^/]+)/direction$", path)
            if m_dir:
                slug = m_dir.group(1)
                pdir = projects_root / slug
                length = int(self.headers.get("Content-Length", "0"))
                form = urllib.parse.parse_qs(self.rfile.read(length).decode("utf-8"))
                direction = (form.get("creative_direction") or [""])[0]
                meta = load_project_meta(pdir)
                meta["creative_direction"] = direction
                save_project_meta(pdir, meta)
                (pdir / "script" / "direction.md").write_text(direction, encoding="utf-8")
                self._redirect(f"/project/{urllib.parse.quote(slug)}")
                return
            m_up = re.match(r"^/api/projects/([^/]+)/upload$", path)
            if m_up:
                slug = m_up.group(1)
                pdir = projects_root / slug
                fields, files = parse_multipart_upload(self.headers, self.rfile)
                cat = fields.get("category", "references")
                if cat not in ASSET_CATEGORIES or cat == "output":
                    cat = "references"
                note = fields.get("note", "").strip()
                meta = load_project_meta(pdir)
                for _, fname, payload in files:
                    clean = safe_filename(fname)
                    dest = pdir / cat / clean
                    dest.parent.mkdir(parents=True, exist_ok=True)
                    dest.write_bytes(payload)
                    rel = dest.relative_to(pdir).as_posix()
                    if note:
                        meta.setdefault("assets", {})[rel] = note
                save_project_meta(pdir, meta)
                self._redirect(f"/project/{urllib.parse.quote(slug)}")
                return
            self.send_error(404)

    return StudioHandler


def main() -> None:
    parser = argparse.ArgumentParser(description="Run Jovibe Video Studio local web interface.")
    parser.add_argument("--host", default=os.environ.get("JOVIBE_STUDIO_HOST", "127.0.0.1"))
    parser.add_argument("--port", type=int, default=int(os.environ.get("JOVIBE_STUDIO_PORT", "8765")))
    parser.add_argument("--projects-root", default=str(DEFAULT_PROJECTS_ROOT))
    args = parser.parse_args()

    proot = Path(args.projects_root).expanduser().resolve()
    proot.mkdir(parents=True, exist_ok=True)
    server = ThreadingHTTPServer((args.host, args.port), make_handler(proot))
    print(f"Jovibe Video Studio Web UI listening on http://{args.host}:{args.port} (projects: {proot})", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        server.shutdown()


if __name__ == "__main__":
    main()
