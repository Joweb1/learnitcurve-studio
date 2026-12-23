#!/usr/bin/env python3
"""
Extract audio from optional uploaded Teacher clips (dynamic count 0..N, e.g., Google Flow / Veo clips),
transcribe what the teacher says, and automatically map which scene & timestamp window each
clip belongs to on the authoritative master narration timeline.

Supports both:
  - Single clip mode:  --teacher-clip teacher/clip1.mp4
  - Batch folder mode: --teacher-dir teacher/  (maps all uploaded clips chronologically to scenes!)
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from jovibe.storyboard import map_master_to_timeline_sec
from jovibe.teacher import match_clip_transcript_to_master, transcribe_with_word_timestamps
from jovibe.utils import probe_media

VIDEO_EXTS = {".mp4", ".mov", ".m4v", ".webm", ".mkv"}


def _attach_timeline_coords(match: dict[str, Any], pause_map: dict[str, Any] | None) -> dict[str, Any]:
    out = dict(match)
    if pause_map is not None:
        out["timeline_start_sec"] = map_master_to_timeline_sec(float(match["master_start_sec"]), pause_map)
        out["timeline_end_sec"] = map_master_to_timeline_sec(float(match["master_end_sec"]), pause_map)
    else:
        out["timeline_start_sec"] = float(match["master_start_sec"])
        out["timeline_end_sec"] = float(match["master_end_sec"])
    return out


def match_batch_teacher_clips(
    clip_transcripts: list[dict[str, Any]],
    master_words: list[dict[str, Any]],
    pause_map: dict[str, Any] | None = None,
) -> list[dict[str, Any]]:
    """
    Match a dynamic batch of uploaded teacher clips (any count 1..N with arbitrary
    filenames) against master narration word timestamps and sort them in chronological timeline order.
    """
    mapped: list[dict[str, Any]] = []
    for item in clip_transcripts:
        match = match_clip_transcript_to_master(
            item["text"],
            master_words,
            clip_duration_sec=item.get("clip_duration_sec"),
        )
        mapped.append(
            {
                "teacher_clip": item["path"],
                "clip_duration_sec": item.get("clip_duration_sec"),
                "extracted_clip_text": item["text"],
                "alignment": _attach_timeline_coords(match, pause_map),
            }
        )
    mapped.sort(key=lambda r: float(r["alignment"].get("timeline_start_sec", 0.0)))
    for idx, rec in enumerate(mapped, start=1):
        rec["suggested_teacher_slot"] = f"teacher_slot_{idx:02d}"
    return mapped


def main() -> None:
    parser = argparse.ArgumentParser(description="Match one or all optional external teacher clips to the master narration timeline.")
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--teacher-clip", help="Path to a single teacher clip (.mp4/.mov/.webm)")
    group.add_argument("--teacher-dir", help="Folder containing optional uploaded teacher clips (dynamic count)")
    parser.add_argument("--master-transcript", required=True, help="Path to master_transcript.json from ingest_audio.py")
    parser.add_argument("--pause-map", help="Optional pause_map.json to convert master_sec -> exact timeline_sec")
    parser.add_argument("--clip-text", help="Optional manual transcript override (single clip mode)")
    parser.add_argument("--whisper-model", default="base.en", help="faster-whisper model size")
    parser.add_argument("--out-json", help="Optional path to save alignment report JSON")
    args = parser.parse_args()

    master_data = json.loads(Path(args.master_transcript).read_text(encoding="utf-8"))
    master_words = master_data.get("words", [])
    pause_map = json.loads(Path(args.pause_map).read_text(encoding="utf-8")) if args.pause_map else None

    if args.teacher_clip:
        clip_p = Path(args.teacher_clip).expanduser().resolve()
        info = probe_media(clip_p)
        clip_dur = float(info.get("duration_sec") or 0.0)
        clip_text = args.clip_text or transcribe_with_word_timestamps(clip_p, model_size=args.whisper_model).get("text", "")
        match = _attach_timeline_coords(match_clip_transcript_to_master(clip_text, master_words, clip_duration_sec=clip_dur), pause_map)
        report: Any = {
            "teacher_clip": str(clip_p),
            "clip_duration_sec": clip_dur,
            "extracted_clip_text": clip_text,
            "alignment": match,
            "mute_source_audio_in_final": True,
        }
    else:
        tdir = Path(args.teacher_dir).expanduser().resolve()
        clips = sorted(p for p in tdir.iterdir() if p.is_file() and p.suffix.lower() in VIDEO_EXTS)
        extracted: list[dict[str, Any]] = []
        for cp in clips:
            info = probe_media(cp)
            dur = float(info.get("duration_sec") or 0.0)
            tr = transcribe_with_word_timestamps(cp, model_size=args.whisper_model)
            extracted.append({"path": str(cp), "clip_duration_sec": dur, "text": tr.get("text", "")})
        mapped = match_batch_teacher_clips(extracted, master_words, pause_map=pause_map)
        report = {
            "teacher_dir": str(tdir),
            "clip_count": len(mapped),
            "pause_map_applied": pause_map is not None,
            "mute_source_audio_in_final": True,
            "mapped_clips": mapped,
        }

    if args.out_json:
        Path(args.out_json).parent.mkdir(parents=True, exist_ok=True)
        Path(args.out_json).write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    print(json.dumps(report, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
