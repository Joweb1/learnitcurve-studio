#!/usr/bin/env python3
"""
Ingest user-uploaded master audio:
  - Extracts word-level timestamps (`faster-whisper` via FFmpeg PCM decode)
  - Detects natural breath/sentence silences (`ffmpeg silencedetect`)
  - Optionally inserts lossless silent learning pauses and outputs `pause_map.json`
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from jovibe.audio import build_paused_master_audio, detect_silences
from jovibe.teacher import transcribe_with_word_timestamps


def main() -> None:
    parser = argparse.ArgumentParser(description="Ingest master narration audio for timestamp sync and learning pauses.")
    parser.add_argument("--audio", required=True, help="Path to master audio file (.wav, .mp3, .m4a)")
    parser.add_argument("--out-dir", required=True, help="Directory for transcript, silences, and optional paused WAV")
    parser.add_argument("--whisper-model", default="base.en", help="faster-whisper model size (default: base.en)")
    parser.add_argument("--skip-transcribe", action="store_true", help="Only run silence detection / pause splicing")
    parser.add_argument("--pauses-json", help="Optional pauses_input.json to build lossless paused master WAV")
    args = parser.parse_args()

    audio_p = Path(args.audio).expanduser().resolve()
    out_dir = Path(args.out_dir).expanduser().resolve()
    out_dir.mkdir(parents=True, exist_ok=True)

    result: dict = {"master_audio": str(audio_p)}

    silences = detect_silences(audio_p)
    sil_path = out_dir / "silences.json"
    sil_path.write_text(json.dumps({"silence_count": len(silences), "silences": silences}, indent=2), encoding="utf-8")
    result["silences_file"] = str(sil_path)
    result["silence_count"] = len(silences)

    if not args.skip_transcribe:
        tr = transcribe_with_word_timestamps(audio_p, model_size=args.whisper_model)
        tr_path = out_dir / "master_transcript.json"
        tr_path.write_text(json.dumps(tr, indent=2, ensure_ascii=False), encoding="utf-8")
        result["transcript_file"] = str(tr_path)
        result["word_count"] = len(tr.get("words", []))
        result["duration_sec"] = tr.get("duration_sec")

    if args.pauses_json:
        raw = json.loads(Path(args.pauses_json).read_text(encoding="utf-8"))
        pauses = raw if isinstance(raw, list) else raw.get("pauses", [])
        pmap = build_paused_master_audio(
            audio_p,
            pauses,
            output_wav=out_dir / "timeline_master_audio.wav",
            output_pause_map=out_dir / "pause_map.json",
        )
        result["paused_audio"] = str(out_dir / "timeline_master_audio.wav")
        result["pause_map"] = str(out_dir / "pause_map.json")
        result["final_timeline_duration_sec"] = pmap["final_timeline_duration_sec"]

    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
