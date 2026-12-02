#!/usr/bin/env python3
"""BAMO multi-agent production pipeline, using the existing provider and renderer.

The Delegation is the visual team workspace; this server-side pipeline performs
the production work without exposing provider or YouTube credentials in a browser.
"""
from __future__ import annotations

import argparse
import difflib
import json
import os
import random
import re
import subprocess
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from urllib.parse import urlencode, urlparse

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
    return [part.strip() for part in re.split(r"(?<=[.!?])\s+", text or "") if part.strip()]


def repair_scene_spoken_text(scene_plan: list[dict[str, Any]], narration: str) -> list[dict[str, Any]]:
    """Ensure scene narration covers every narration sentence without inventing words."""
    scenes = [dict(scene) for scene in scene_plan if isinstance(scene, dict)]
    sentences = _split_narration(narration)
    covered = re.sub(r"[^a-z0-9]+", "", " ".join(str(scene.get("spoken_text") or "") for scene in scenes).lower())
    missing = [
        sentence for sentence in sentences
        if re.sub(r"[^a-z0-9]+", "", sentence.lower()) not in covered
    ]
    empty_scenes = [scene for scene in scenes if not str(scene.get("spoken_text") or "").strip()]
    for sentence, scene in zip(missing, empty_scenes):
        scene["spoken_text"] = sentence
    remaining = missing[len(empty_scenes):]
    if remaining and scenes:
        last = scenes[-1]
        last["spoken_text"] = " ".join(
            part for part in [str(last.get("spoken_text") or "").strip(), *remaining] if part
        )
    return scenes


def discover_wikipedia_sources(idea: dict[str, Any], limit: int = 3) -> list[dict[str, str]]:
    """Retrieve public Wikipedia excerpts as source leads; never treat a search hit as proof."""
    import urllib.request

    query = " ".join([
        str(idea.get("title") or ""),
        str(idea.get("summary") or ""),
    ]).strip()
    if not query:
        return []
    search_params = urlencode({
        "action": "query", "list": "search", "srsearch": query,
        "srlimit": str(max(1, min(5, limit))), "format": "json", "utf8": "1",
    })
    headers = {
        "User-Agent": "BAMO-Research/1.0 (https://github.com/farzin0369/Youtube1)",
        "Accept": "application/json",
    }
    try:
        req = urllib.request.Request(f"https://en.wikipedia.org/w/api.php?{search_params}", headers=headers)
        with urllib.request.urlopen(req, timeout=15) as response:
            search_data = json.loads(response.read().decode("utf-8", errors="replace"))
        hits = search_data.get("query", {}).get("search", [])
        titles = [str(hit.get("title") or "").strip() for hit in hits if hit.get("title")]
        if not titles:
            return []
        extract_params = urlencode({
            "action": "query", "prop": "extracts", "exintro": "1",
            "explaintext": "1", "titles": "|".join(titles),
            "format": "json", "utf8": "1",
        })
        req = urllib.request.Request(f"https://en.wikipedia.org/w/api.php?{extract_params}", headers=headers)
        with urllib.request.urlopen(req, timeout=15) as response:
            extract_data = json.loads(response.read().decode("utf-8", errors="replace"))
        pages = extract_data.get("query", {}).get("pages", {})
        page_values = pages if isinstance(pages, list) else list(pages.values())
        sources: list[dict[str, str]] = []
        for page in page_values:
            title = str(page.get("title") or "").strip()
            excerpt = re.sub(r"\s+", " ", str(page.get("extract") or "")).strip()
            page_id = page.get("pageid")
            if not title or len(excerpt) < 120 or not page_id:
                continue
            sources.append({
                "title": title,
                "url": "https://en.wikipedia.org/?curid=" + str(page_id),
                "excerpt": excerpt[:1800],
                "source_type": "Wikipedia secondary reference; independently verify before high-stakes use",
            })
        return sources[:limit]
    except Exception as exc:
        print(f"source discovery unavailable: {type(exc).__name__}: {exc}", flush=True)
        return []


def _recent_history(limit: int = 60) -> list[dict[str, Any]]:
    history_path = ROOT / "data" / "publish_history.jsonl"
    if not history_path.exists():
        return []
    rows: list[dict[str, Any]] = []
    for line in history_path.read_text(encoding="utf-8").splitlines():
        try:
            item = json.loads(line)
            if isinstance(item, dict):
                rows.append(item)
        except json.JSONDecodeError:
            continue
    return rows[-limit:]


def _select_fresh_idea(prefer_category: str | None = None) -> dict[str, Any]:
    idea_path = ROOT / "data" / "ideas" / "ideas.jsonl"
    ideas: list[dict[str, Any]] = []
    if idea_path.exists():
        for line in idea_path.read_text(encoding="utf-8").splitlines():
            try:
                value = json.loads(line)
                if isinstance(value, dict):
                    ideas.append(value)
            except json.JSONDecodeError:
                continue
    available = [item for item in ideas if (item.get("status") or "available") == "available"]
    curated = [item for item in available if item.get("curated") is True]
    if curated:
        available = curated
    if prefer_category:
        category_matches = [
            item for item in available
            if prefer_category.lower() in str(item.get("category") or "").lower()
        ]
        if category_matches:
            available = category_matches
    recent_ids = {str(item.get("idea_id") or "") for item in _recent_history()}
    fresh = [item for item in available if str(item.get("id") or "") not in recent_ids]
    if fresh:
        available = fresh
    if not available:
        return select_idea(prefer_curated=True, prefer_category=prefer_category)
    available.sort(
        key=lambda item: float(item.get("virality_score") or 0),
        reverse=True,
    )
    return random.choice(available[: min(25, len(available))])


def check_duplicate(idea_id: str, title: str, narration: str) -> dict[str, Any]:
    recent = _recent_history()
    title_norm = re.sub(r"[^a-z0-9]+", " ", title.lower()).strip()
    script_norm = re.sub(r"\s+", " ", narration.lower()).strip()
    matches: list[dict[str, Any]] = []
    for item in recent:
        old_id = str(item.get("idea_id") or "")
        old_title = str(item.get("title") or "")
        old_script = str(item.get("narration") or "")
        old_title_norm = re.sub(r"[^a-z0-9]+", " ", old_title.lower()).strip()
        old_script_norm = re.sub(r"\s+", " ", old_script.lower()).strip()
        title_ratio = difflib.SequenceMatcher(None, title_norm, old_title_norm).ratio() if old_title_norm else 0.0
        script_ratio = difflib.SequenceMatcher(None, script_norm, old_script_norm).ratio() if old_script_norm else 0.0
        if (idea_id and old_id == idea_id) or title_ratio >= 0.86 or script_ratio >= 0.82:
            matches.append({"idea_id": old_id, "title": old_title, "title_similarity": round(title_ratio, 3), "script_similarity": round(script_ratio, 3)})
    return {"is_duplicate": bool(matches), "matches": matches[:5], "history_window": len(recent)}


def build_learning_summary(history: list[dict[str, Any]]) -> dict[str, Any]:
    recent = history[-20:]
    category_counts: dict[str, int] = {}
    for item in recent:
        category = str(item.get("category") or "unknown")
        category_counts[category] = category_counts.get(category, 0) + 1
    return {
        "basis": "local production history only; no YouTube views or retention metrics were queried",
        "runs_reviewed": len(recent),
        "category_counts": category_counts,
        "recommendations": [
            "Use YouTube Analytics integration before making performance-based claims.",
            "Avoid repeating recently used idea IDs and near-identical titles or narration.",
        ],
    }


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
    idea = _select_fresh_idea(prefer_category=prefer_category)
    base_package = build_youtube_package(idea)
    supplied_sources = _valid_http_urls(idea.get("sources"))
    source_material = discover_wikipedia_sources(idea)
    discovered_urls = _valid_http_urls([item.get("url") for item in source_material])
    supplied_sources = list(dict.fromkeys(supplied_sources + discovered_urls))

    brief, p1 = _agent(
        "Executive Producer",
        "Create a concise editorial brief. Return angle, audience_promise, key_claims (array), and editorial_risks (array). Do not add unsupported claims.",
        {"idea": idea, "source_urls_supplied": supplied_sources},
        max_tokens=900,
    )
    research, p2 = _agent(
        "Research and Fact Checker",
        "Assess only the supplied idea text and retrieved source excerpts. Return source_assessment, supported_claims (array), claims_to_verify (array), unsupported_claims (array), and review_required (boolean). You cannot browse beyond these excerpts and must not claim full independent verification. If excerpts do not support the claims, or URLs are absent, review_required must be true.",
        {"idea": idea, "brief": brief, "source_urls": supplied_sources, "source_excerpts": source_material},
        max_tokens=1000,
    )
    script, p3 = _agent(
        "Shorts Scriptwriter",
        "Write a natural spoken-English YouTube Short. Return hook and narration. Narration MUST be 45-60 words (aim for 50-55), not 20-30 words. Include a clear setup, explanation, memorable reveal, and the exact closing 'BAMO. Follow at twelve bamo.' Preserve the idea's factual scope and do not add facts absent from the supplied source excerpts. Count the words before returning.",
        {"idea": idea, "brief": brief, "research_review": research},
        max_tokens=900,
    )
    hook = str(script.get("hook") or idea.get("hook") or "").strip()
    narration = str(script.get("narration") or "").strip()
    scriptwriter_rewrite_provider = None
    if not 40 <= _word_count(narration) <= 75:
        rewrite, scriptwriter_rewrite_provider = _agent(
            "Scriptwriter — corrective rewrite",
            "The previous narration was outside the required length. Rewrite it to 45-60 words (aim for 50-55). Preserve only supported facts, explain the concept clearly, keep a strong hook, and end with 'BAMO. Follow at twelve bamo.' Return hook and narration only.",
            {"idea": idea, "brief": brief, "research_review": research, "previous_narration": narration, "source_excerpts": source_material},
            max_tokens=800,
        )
        revised = str(rewrite.get("narration") or "").strip()
        if 40 <= _word_count(revised) <= 75:
            narration = revised
            hook = str(rewrite.get("hook") or hook).strip()
    audience, p4 = _agent(
        "Audience Strategist",
        "Assess the first two seconds and retention arc for a broad English-speaking audience. Return retention_strategy and opening_recommendation. Do not change facts or add claims.",
        {"idea": idea, "hook": hook, "narration": narration, "brief": brief},
        max_tokens=650,
    )
    visual_direction, p5 = _agent(
        "Visual Director",
        "Define one coherent cinematic visual style for this short. Return visual_style and visual_motifs (array). Keep visuals topic-matched, realistic where appropriate, and free of logos or generated text.",
        {"idea": idea, "hook": hook, "narration": narration, "brief": brief},
        max_tokens=650,
    )
    director, p6 = _agent(
        "Scene Planner",
        "Create 3-5 chronological scenes for a 20-30 second vertical 9:16 Short. Return scene_plan as an array of objects with spoken_text, visual_prompt, on_screen_text, duration_seconds. Durations must sum to 20-30 seconds. Visual prompts must be specific, cinematic, topic-matched, and contain no logos or generated text. spoken_text must quote portions of the narration without changing them.",
        {"idea": idea, "hook": hook, "narration": narration, "brief": brief, "visual_direction": visual_direction},
        max_tokens=1500,
    )
    scene_plan = [scene for scene in director.get("scene_plan", []) if isinstance(scene, dict)] if isinstance(director.get("scene_plan"), list) else []
    scene_plan = repair_scene_spoken_text(scene_plan, narration)
    if not isinstance(visual_direction, dict):
        visual_direction = {}
    captions, p7 = _agent(
        "Caption Editor",
        "Prepare 3-5 concise on-screen caption cues aligned to the scenes. Return caption_cues (array of objects with text and scene_index) and accessibility_notes. Each caption should be short, readable on a phone, and faithful to the spoken narration.",
        {"narration": narration, "scene_plan": scene_plan},
        max_tokens=700,
    )
    seo, p8 = _agent(
        "YouTube Growth and SEO",
        "Prepare metadata for an English educational YouTube Short. Return title (max 100 chars), description, tags (max 20), hashtags (max 10). Be accurate and relevant; do not keyword-stuff or promise virality.",
        {"idea": idea, "hook": hook, "narration": narration, "source_urls": supplied_sources, "source_excerpts": source_material},
        max_tokens=900,
    )
    caption_cues = [cue for cue in captions.get("caption_cues", []) if isinstance(cue, dict)] if isinstance(captions.get("caption_cues"), list) else []
    qa, p9 = _agent(
        "Independent QA Editor",
        "Review the proposed short for clarity, factual overreach, unsupported claims, pacing, captions, and visual alignment. Return approved (boolean) and issues (array). Reject if unsupported factual claims are presented as verified, or if the script, scenes, or captions are incomplete.",
        {"idea": idea, "brief": brief, "research_review": research, "hook": hook, "narration": narration, "scene_plan": scene_plan, "caption_cues": caption_cues, "source_urls": supplied_sources, "source_excerpts": source_material},
        max_tokens=900,
    )

    title = str(seo.get("title") or base_package["title"]).strip()[:100]
    description = str(seo.get("description") or base_package["description"]).strip()
    if supplied_sources:
        source_block = "\n\nSources:\n" + "\n".join(f"- {url}" for url in supplied_sources[:3])
        if "Sources:" not in description:
            description = (description + source_block).strip()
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
    duplicate_check = check_duplicate(str(idea.get("id") or ""), title, narration)
    if duplicate_check["is_duplicate"]:
        qa_result["ok"] = False
        qa_result["publish_eligible"] = False
        qa_result["errors"].append("recent_duplicate_detected")
    production_approved = (os.getenv("BAMO_PRODUCTION_VISUALS_APPROVED") or "").strip().lower() == "true"
    publish_gate = {
        "cli_publish_requested": bool(publish),
        "production_visuals_approved": production_approved,
        "quality_gate_passed": bool(qa_result["ok"]),
        "verifiable_source_urls_present": bool(supplied_sources),
        "allowed": bool(publish and production_approved and qa_result["publish_eligible"]),
    }
    learning = build_learning_summary(_recent_history())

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
        "source_material": source_material,
        "source_urls": supplied_sources,
        "audience_strategy": audience,
        "visual_direction": visual_direction,
        "hook": hook,
        "narration": narration,
        "scene_plan": scene_plan,
        "captions": captions,
        "seo": {"title": title, "description": description, "tags": tags, "hashtags": hashtags},
        "duplicate_check": duplicate_check,
        "quality_gate": qa_result,
        "publish_gate": publish_gate,
        "learning_analyst": learning,
        "providers": {
            "executive_producer": p1, "research_and_fact_checker": p2, "scriptwriter": p3,
            "scriptwriter_rewrite": scriptwriter_rewrite_provider,
            "audience_strategist": p4, "visual_director": p5, "scene_planner": p6,
            "caption_editor": p7, "seo_growth": p8, "qa_editor": p9,
        },
        "render": {"attempted": False, "ok": False},
        "upload": {"attempted": False, "ok": False},
        "artifact": str(artifact_path.relative_to(ROOT)),
    }

    if publish and not publish_gate["allowed"]:
        result["upload"]["error"] = "Publishing blocked: QA/source checks or BAMO_PRODUCTION_VISUALS_APPROVED=true gate missing."
    should_render = render_preview or publish
    if should_render:
        out = artifact_dir / f"BAMO_DELEGATION_{idea.get('id', 'idea')}_{stamp}.mp4"
        result["render"]["attempted"] = True
        try:
            video = render_short(
                narration, out, title=title, hook=hook,
                category=str(idea.get("category") or "science"),
                scene_plan=scene_plan,
                visual_direction=visual_direction,
                caption_cues=caption_cues,
            )
            thumb = video.with_suffix(".jpg")
            subprocess.run(
                ["ffmpeg", "-y", "-ss", "2.5", "-i", str(video), "-frames:v", "1", "-q:v", "2", str(thumb)],
                check=True, capture_output=True,
            )
            result["render"].update({"ok": True, "video": str(video.relative_to(ROOT)), "thumbnail": str(thumb.relative_to(ROOT))})
            if publish and publish_gate["allowed"]:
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
        "narration": narration, "pipeline": "delegation", "quality_gate": qa_result,
        "duplicate_check": duplicate_check, "render": result["render"], "upload": result["upload"],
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
