#!/usr/bin/env python3
"""
STRICTLY ON-DEMAND AI Image Generator for Jovibe Video Studio.

Policy:
  - NEVER run this script automatically during normal 2D animation or whiteboard production.
  - Only invoke when the user EXPLICITLY instructs AI image generation and provides or
    approves the exact prompt (`--confirm-user-requested` flag required).
  - Reads GEMINI_API_KEY strictly from `.env` or environment; never prints secrets.
"""

from __future__ import annotations

import argparse
import base64
import json
import os
import sys
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from jovibe.utils import load_dotenv


def main() -> None:
    parser = argparse.ArgumentParser(description="On-demand AI image generator (requires explicit user instruction).")
    parser.add_argument("--prompt", required=True, help="Exact user-provided or user-approved image prompt")
    parser.add_argument("--out", required=True, help="Target PNG output path")
    parser.add_argument("--model", default="imagen-3.0-generate-002", help="Google AI Studio image model")
    parser.add_argument("--aspect", default="16:9", choices=["16:9", "9:16", "1:1", "4:3"], help="Aspect ratio")
    parser.add_argument("--confirm-user-requested", action="store_true", required=True, help="Must be passed to confirm explicit user request")
    args = parser.parse_args()

    load_dotenv()
    api_key = os.environ.get("GEMINI_API_KEY", "").strip()
    if not api_key:
        print(json.dumps({"ok": False, "error": "GEMINI_API_KEY not found in .env or environment."}), file=sys.stderr)
        sys.exit(1)

    url = f"https://generativelanguage.googleapis.com/v1beta/models/{args.model}:predict"
    payload = {
        "instances": [{"prompt": args.prompt}],
        "parameters": {"sampleCount": 1, "aspectRatio": args.aspect},
    }
    req = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json", "x-goog-api-key": api_key},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=90) as resp:
        data = json.loads(resp.read().decode("utf-8"))

    b64 = data["predictions"][0]["bytesBase64Encoded"]
    out_p = Path(args.out).expanduser().resolve()
    out_p.parent.mkdir(parents=True, exist_ok=True)
    out_p.write_bytes(base64.b64decode(b64))
    print(json.dumps({"ok": True, "output": str(out_p), "bytes": out_p.stat().st_size}, indent=2))


if __name__ == "__main__":
    main()
