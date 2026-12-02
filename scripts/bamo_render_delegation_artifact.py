#!/usr/bin/env python3
"""Render a previously generated BAMO delegation package without calling an LLM."""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from scripts.bamo_hyperframes_factory import render_short


def render_artifact(path: Path) -> dict[str, Any]:
    path = path.resolve()
    data = json.loads(path.read_text(encoding="utf-8"))
    narration = str(data.get("narration") or "").strip()
    if not narration:
        raise ValueError("Agent artifact has no narration.")
    seo = data.get("seo") if isinstance(data.get("seo"), dict) else {}
    captions = data.get("captions") if isinstance(data.get("captions"), dict) else {}
    scene_plan = data.get("scene_plan") if isinstance(data.get("scene_plan"), list) else []
    caption_cues = captions.get("caption_cues") if isinstance(captions.get("caption_cues"), list) else []
    video_path = path.with_suffix(".mp4")
    rendered = render_short(
        narration,
        video_path,
        title=str(seo.get("title") or data.get("idea_id") or "BAMO Short"),
        hook=str(data.get("hook") or ""),
        category=str(data.get("category") or "science"),
        scene_plan=[scene for scene in scene_plan if isinstance(scene, dict)],
        visual_direction=data.get("visual_direction") if isinstance(data.get("visual_direction"), dict) else {},
        caption_cues=[cue for cue in caption_cues if isinstance(cue, dict)],
    )
    thumbnail_path = rendered.with_suffix(".jpg")
    subprocess.run(
        ["ffmpeg", "-y", "-ss", "2.5", "-i", str(rendered), "-frames:v", "1", "-q:v", "2", str(thumbnail_path)],
        check=True,
        capture_output=True,
    )
    data["render"] = {
        "attempted": True,
        "ok": True,
        "video": str(rendered.relative_to(ROOT)),
        "thumbnail": str(thumbnail_path.relative_to(ROOT)),
        "preview_only": True,
    }
    data["upload"] = {"attempted": False, "ok": False, "reason": "preview-only renderer; no YouTube upload"}
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    return data


def main() -> int:
    parser = argparse.ArgumentParser(description="Render a saved BAMO multi-agent artifact.")
    parser.add_argument("artifact", nargs="?", help="Path to a BAMO_DELEGATION_*.json artifact.")
    parser.add_argument("--latest", action="store_true", help="Render the newest agent artifact in outputs/daily.")
    args = parser.parse_args()
    if args.latest or not args.artifact:
        candidates = sorted((ROOT / "outputs" / "daily").glob("BAMO_DELEGATION_*.json"), key=lambda p: p.stat().st_mtime)
        if not candidates:
            raise SystemExit("No BAMO delegation JSON artifacts found.")
        path = candidates[-1]
    else:
        path = Path(args.artifact)
        if not path.is_absolute():
            path = ROOT / path
    result = render_artifact(path)
    print(json.dumps(result.get("render", {}), ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
