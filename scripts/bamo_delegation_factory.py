#!/usr/bin/env python3
"""BAMO multi-agent production pipeline, using the existing provider and renderer.

The Delegation is the visual team workspace; this server-side pipeline performs
the production work without exposing provider or YouTube credentials in a browser.
"""
from __future__ import annotations

import argparse
import json
import re
import subprocess
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

ROOT = Path(__file__).resolve().parents[1]

import sys
sys.path.insert(0, str(ROOT))

from app.llm_provider import generate_text
from scripts.bamo_brain import append_history, build_youtube_package, mark_used, select_idea
from scripts.bamo_hyperframes_factory import render_short


def extract_json_object(raw: str) -> dict[str, Any]:
    """Parse one JSON object from plain text or a fenced model response."""
    text = str(raw or "").strip()
    decoder = json.JSONDecoder()
    for index, char in enumerate(text):
        if char != "{":
            continue
        try:
            value, _ = decoder.raw_decode(text[index:])
        except json.JSONDecodeError:
            continue
        if isinstance(value, dict):
            return value
    raise ValueError("Agent returned no valid JSON object")


def _agent(role: str, instruction: str, payload: dict[str, Any], *, max_tokens: int = 1200) -> tuple[dict[str, Any], str]:
    system = (
        "You are a specialist in the BAMO English YouTube Shorts production team. "
        "Follow the task exactly. Never invent facts, citations, URLs, statistics, quotes, "
        "or source details. If evidence is missing, say it is missing. Return one JSON object only."
    )
    prompt = (
        f"ROLE: {role}\nTASK: {instruction}\n"
        "INPUT JSON:\n" + json.dumps(payload, ensure_ascii=False) +
        "\nReturn a JSON object only. Do not include markdown fences."
    )
    raw, provider = generate_text(
        system, prompt, max_tokens=max_tokens, temperature=0.35,
        json_mode=True, timeout=180,
    )
    return extract_json_object(raw), provider


def _valid_http_urls(values: Any) -> list[str]:
    urls: list[str] = []
    for value in values if isinstance(values, list) else []:
        candidate = str(value or "").strip()
        parsed = urlparse(candidate)
        if parsed.scheme in {"http", "https"} and parsed.netloc:
            urls.append(candidate)
    return list(dict.fromkeys(urls))


def _word_count(text: str) -> int:
    return len(re.findall(r"\b[\w’'-]+\b", text or "", flags=re.UNICODE))


def _split_narration(text: str) -> list[str]:
    parts = [p.strip() for p in re.split(r"(?<=[.!?])\s+", text or "") if p.strip()]
    return parts


def validate_agent_package(
    *,
    title: str,
    hook: str,
    narration: str,
    scene_plan: Any,
    source_urls: list[str],
    qa_review: dict[str, Any],
) -> dict[str, Any]:
    errors: list[str] = []
    warnings: list[str] = []
    words = _word_count(narration)
    if not title.strip():
        errors.append("missing_title")
    if len(title) > 100:
        errors.append("title_over_100_characters")
    if not hook.strip():
        errors.append("missing_hook")
    if not 40 <= words <= 75:
        errors.append(f"narration_word_count_outside_40_75:{words}")
    if not isinstance(scene_plan, list) or not 3 <= len(scene_plan) <= 5:
        errors.append("scene_count_outside_3_5")
        scene_plan = []
    scene_seconds = 0.0
    for index, scene in enumerate(scene_plan):
        if not isinstance(scene, dict):
            errors.append(f"invalid_scene_{index}")
            continue
        if not str(scene.get("visual_prompt") or "").strip():
            errors.append(f"scene_{index}_missing_visual_prompt")
        if not str(scene.get("spoken_text") or "").strip():
            errors.append(f"scene_{index}_missing_spoken_text")
        try:
            duration = float(scene.get("duration_seconds") or 0)
        except (TypeError, ValueError):
            duration = 0
        if not 2 <= duration <= 10:
            errors.append(f"scene_{index}_duration_outside_2_10")
        scene_seconds += duration
    if scene_plan and not 20 <= scene_seconds <= 30:
        errors.append(f"scene_total_duration_outside_20_30:{scene_seconds:.1f}")
    if not source_urls:
        warnings.append("no_verifiable_source_urls_supplied")
    if qa_review.get("approved") is not True:
        errors.append("qa_agent_did_not_approve")
    if qa_review.get("issues"):
        warnings.extend(str(item) for item in qa_review["issues"] if str(item).strip())
    return {
        "ok": not errors,
        "publish_eligible": not errors and bool(source_urls),
        "errors": errors,
        "warnings": warnings,
        "narration_words": words,
        "scene_duration_seconds": round(scene_seconds, 2),
        "source_url_count": len(source_urls),
    }


def run_factory(*, prefer_category: str | None = None, render_preview: bool = False, publish: bool = False, privacy: str = "private") -> dict[str, Any]:
    idea = select_idea(prefer_curated=True, prefer_category=prefer_category)
    base_package = build_youtube_package(idea)
    supplied_sources = _valid_http_urls(idea.get("sources"))

    brief, p1 = _agent(
        "Executive Producer",
        "Create a concise editorial brief. Return angle, audience_promise, key_claims (array), and editorial_risks (array). Do not add unsupported claims.",
        {"idea": idea, "source_urls_supplied": supplied_sources},
        max_tokens=900,
    )
    research, p2 = _agent(
        "Research and Fact Checker",
        "Assess only the supplied source references and idea text. Return source_assessment, claims_to_verify (array), unsupported_claims (array), and review_required (boolean). You cannot browse; never pretend you verified a source. If URLs are absent, review_required must be true.",
        {"idea": idea, "brief": brief, "source_urls": supplied_sources},
        max_tokens=900,
    )
    script, p3 = _agent(
        "Shorts Scriptwriter",
        "Write a natural spoken-English YouTube Short. Return hook and narration. Narration must be 40-75 words, clear and conversational, preserve the idea's factual scope, include one memorable reveal, and end with 'BAMO. Follow at twelve bamo.' Do not add facts absent from the input.",
        {"idea": idea, "brief": brief, "research_review": research},
        max_tokens=900,
    )
    hook = str(script.get("hook") or idea.get("hook") or "").strip()
    narration = str(script.get("narration") or "").strip()
    director, p4 = _agent(
        "Visual Director",
        "Create 3-5 chronological scenes for a 20-30 second vertical 9:16 Short. Return scene_plan as an array of objects with spoken_text, visual_prompt, on_screen_text, duration_seconds. Durations must sum to 20-30 seconds. Visual prompts must be specific, cinematic, topic-matched, and contain no logos or generated text. spoken_text must quote portions of the narration without changing them.",
        {"idea": idea, "hook": hook, "narration": narration, "brief": brief},
        max_tokens=1500,
    )
    scene_plan = director.get("scene_plan") if isinstance(director.get("scene_plan"), list) else []
    seo, p5 = _agent(
        "YouTube Growth and SEO",
        "Prepare metadata for an English educational YouTube Short. Return title (max 100 chars), description, tags (max 20), hashtags (max 10). Be accurate and relevant; do not keyword-stuff or promise virality.",
        {"idea": idea, "hook": hook, "narration": narration, "source_urls": supplied_sources},
        max_tokens=900,
    )
    qa, p6 = _agent(
        "Independent QA Editor",
        "Review the proposed short for clarity, factual overreach, unsupported claims, pacing, and visual alignment. Return approved (boolean) and issues (array). Reject if unsupported factual claims are presented as verified, or if the script/scene plan is incomplete.",
        {"idea": idea, "brief": brief, "research_review": research, "hook": hook, "narration": narration, "scene_plan": scene_plan, "source_urls": supplied_sources},
        max_tokens=900,
    )

    title = str(seo.get("title") or base_package["title"]).strip()[:100]
    description = str(seo.get("description") or base_package["description"]).strip()
    tags = [str(x).strip()[:30] for x in (seo.get("tags") or base_package["tags"]) if str(x).strip()][:20]
    hashtags = [str(x).strip() for x in (seo.get("hashtags") or base_package["hashtags"]) if str(x).strip()][:10]
    qa_result = validate_agent_package(
        title=title, hook=hook, narration=narration, scene_plan=scene_plan,
        source_urls=supplied_sources, qa_review=qa,
    )
    if research.get("review_required") is True:
        qa_result["publish_eligible"] = False
        qa_result["warnings"].append("research_agent_requires_human_source_verification")
    if not supplied_sources:
        qa_result["publish_eligible"] = False

    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    artifact_dir = ROOT / "outputs" / "daily"
    artifact_dir.mkdir(parents=True, exist_ok=True)
    artifact_path = artifact_dir / f"BAMO_DELEGATION_{idea.get('id', 'idea')}_{stamp}.json"
    result: dict[str, Any] = {
        "ok": qa_result["ok"],
        "idea_id": idea.get("id"),
        "category": idea.get("category"),
        "brief": brief,
        "research_review": research,
        "hook": hook,
        "narration": narration,
        "scene_plan": scene_plan,
        "seo": {"title": title, "description": description, "tags": tags, "hashtags": hashtags},
        "quality_gate": qa_result,
        "providers": {
            "executive_producer": p1, "researcher": p2, "scriptwriter": p3,
            "visual_director": p4, "seo": p5, "qa_editor": p6,
        },
        "render": {"attempted": False, "ok": False},
        "upload": {"attempted": False, "ok": False},
        "artifact": str(artifact_path.relative_to(ROOT)),
    }

    if publish and not qa_result["publish_eligible"]:
        result["upload"]["error"] = "Publishing blocked: quality gate or verifiable source URLs missing."
    should_render = render_preview or publish
    if should_render:
        out = artifact_dir / f"BAMO_DELEGATION_{idea.get('id', 'idea')}_{stamp}.mp4"
        result["render"]["attempted"] = True
        try:
            video = render_short(
                narration, out, title=title, hook=hook,
                category=str(idea.get("category") or "science"),
            )
            thumb = video.with_suffix(".jpg")
            subprocess.run(
                ["ffmpeg", "-y", "-ss", "2.5", "-i", str(video), "-frames:v", "1", "-q:v", "2", str(thumb)],
                check=True, capture_output=True,
            )
            result["render"].update({"ok": True, "video": str(video.relative_to(ROOT)), "thumbnail": str(thumb.relative_to(ROOT))})
            if publish and qa_result["publish_eligible"]:
                from app.youtube_client import upload_video
                upload = upload_video(
                    video_path=video, title=title, description=description,
                    tags=tags, privacy=privacy, thumbnail_path=thumb,
                    category_id="27",
                )
                result["upload"] = {"attempted": True, **upload}
                if upload.get("ok"):
                    mark_used(str(idea.get("id")))
        except Exception as exc:
            result["render"]["error"] = f"{type(exc).__name__}: {exc}"
            result["ok"] = False

    if publish and not result["upload"].get("ok"):
        result["ok"] = False
    append_history({
        "ts": datetime.now(timezone.utc).isoformat(),
        "idea_id": idea.get("id"), "title": title, "category": idea.get("category"),
        "pipeline": "delegation", "quality_gate": qa_result,
        "render": result["render"], "upload": result["upload"],
        "artifact": result["artifact"],
    })
    artifact_path.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    return result


def main() -> int:
    parser = argparse.ArgumentParser(description="Run the BAMO multi-agent production team.")
    parser.add_argument("--prefer-category", default="")
    parser.add_argument("--render-preview", action="store_true", help="Render a local preview; never publishes.")
    parser.add_argument("--publish", action="store_true", help="Upload only when QA passes and source URLs are supplied.")
    parser.add_argument("--privacy", choices=["private", "unlisted", "public"], default="private")
    args = parser.parse_args()
    result = run_factory(
        prefer_category=args.prefer_category.strip() or None,
        render_preview=args.render_preview, publish=args.publish, privacy=args.privacy,
    )
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0 if result.get("ok") and (not args.publish or result.get("upload", {}).get("ok")) else 1


if __name__ == "__main__":
    raise SystemExit(main())
