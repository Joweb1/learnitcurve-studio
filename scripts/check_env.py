#!/usr/bin/env python3
"""Verify host environment, FFmpeg, Python deps, disk space, and build the CC0 SFX library."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from jovibe.sfx_synth import build_sfx_library
from jovibe.utils import check_environment


def main() -> None:
    parser = argparse.ArgumentParser(description="Check Jovibe Video Studio environment and initialize SFX library.")
    parser.add_argument("--rebuild-sfx", action="store_true", help="Force regenerate all 9-category CC0 SFX assets")
    parser.add_argument("--min-disk-mb", type=int, default=200, help="Minimum required free disk space in MB")
    args = parser.parse_args()

    env = check_environment(require_ffmpeg=True, min_disk_mb=args.min_disk_mb)
    lib_path = build_sfx_library(overwrite=args.rebuild_sfx)
    lib_data = json.loads(lib_path.read_text(encoding="utf-8"))
    env["sfx_library"] = {
        "path": str(lib_path),
        "asset_count": lib_data.get("asset_count", 0),
        "categories": lib_data.get("categories", []),
    }
    print(json.dumps(env, indent=2))


if __name__ == "__main__":
    main()
