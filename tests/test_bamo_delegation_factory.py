from scripts.bamo_delegation_factory import (
    extract_json_object,
    validate_agent_package,
    run_factory,
    repair_scene_spoken_text,
)


def test_extract_json_object_handles_fenced_response():
    assert extract_json_object("json: {\"approved\": true}") == {"approved": True}


def test_quality_gate_accepts_complete_agent_output():
    scenes = [
        {"spoken_text": "One. Two.", "visual_prompt": "A detailed cinematic visual", "on_screen_text": "A reveal", "duration_seconds": 6},
        {"spoken_text": "Three.", "visual_prompt": "A second cinematic visual", "on_screen_text": "The science", "duration_seconds": 6},
        {"spoken_text": "Four.", "visual_prompt": "A third cinematic visual", "on_screen_text": "BAMO", "duration_seconds": 8},
    ]
    result = validate_agent_package(
        title="A useful science fact",
        hook="Look closer.",
        narration=" ".join(["word"] * 50),
        scene_plan=scenes,
        source_urls=["https://example.org/source"],
        qa_review={"approved": True, "issues": []},
    )
    assert result["ok"] is True
    assert result["publish_eligible"] is True


def test_quality_gate_blocks_unverified_source_and_bad_script():
    result = validate_agent_package(
        title="A useful science fact",
        hook="Look closer.",
        narration="Too short.",
        scene_plan=[],
        source_urls=[],
        qa_review={"approved": False, "issues": ["unsupported claim"]},
    )
    assert result["ok"] is False
    assert result["publish_eligible"] is False
    assert "no_verifiable_source_urls_supplied" in result["warnings"]


def test_factory_runs_agent_roles_without_render_or_upload(monkeypatch, tmp_path):
    idea = {
        "id": "test-idea",
        "title": "Test idea",
        "category": "Science",
        "hook": "Look closely.",
        "narration": " ".join(["word"] * 50),
        "sources": ["https://example.org/source"],
        "seo_keywords": ["science"],
    }
    monkeypatch.setattr("scripts.bamo_delegation_factory.select_idea", lambda **kwargs: idea)
    monkeypatch.setattr(
        "scripts.bamo_delegation_factory.build_youtube_package",
        lambda item: {"title": "Base title", "description": "Base description", "tags": ["science"], "hashtags": ["#science"]},
    )
    monkeypatch.setattr("scripts.bamo_delegation_factory.ROOT", tmp_path)
    monkeypatch.setattr("scripts.bamo_delegation_factory.discover_wikipedia_sources", lambda item: [])
    monkeypatch.setattr("scripts.bamo_delegation_factory.append_history", lambda record: None)
    responses = iter([
        ({"angle": "curiosity", "audience_promise": "learn", "key_claims": [], "editorial_risks": []}, "test"),
        ({"source_assessment": "provided URL only", "claims_to_verify": [], "unsupported_claims": [], "review_required": False}, "test"),
        ({"hook": "Look closely.", "narration": " ".join(["word"] * 50)}, "test"),
        ({"retention_strategy": "Open with a surprise", "opening_recommendation": "Look closely."}, "test"),
        ({"visual_style": "Cinematic science documentary", "visual_motifs": ["light", "scale"]}, "test"),
        ({"scene_plan": [
            {"spoken_text": "word", "visual_prompt": "Cinematic visual one", "on_screen_text": "One", "duration_seconds": 7},
            {"spoken_text": "word", "visual_prompt": "Cinematic visual two", "on_screen_text": "Two", "duration_seconds": 7},
            {"spoken_text": "word", "visual_prompt": "Cinematic visual three", "on_screen_text": "Three", "duration_seconds": 7},
        ]}, "test"),
        ({"caption_cues": [{"text": "Look closely", "scene_index": 0}], "accessibility_notes": []}, "test"),
        ({"title": "A science fact", "description": "Description", "tags": ["science"], "hashtags": ["#science"]}, "test"),
        ({"approved": True, "issues": []}, "test"),
    ])
    monkeypatch.setattr("scripts.bamo_delegation_factory._agent", lambda *args, **kwargs: next(responses))
    result = run_factory(render_preview=False, publish=False)
    assert result["ok"] is True
    assert result["quality_gate"]["publish_eligible"] is True
    assert result["render"]["attempted"] is False
    assert result["upload"]["attempted"] is False
    assert result["publish_gate"]["allowed"] is False
    assert len(result["providers"]) == 10



def test_scene_repair_assigns_uncovered_narration_to_empty_scene():
    narration = "First sentence. Second sentence. Follow at twelve bamo."
    scenes = [
        {"spoken_text": "First sentence.", "visual_prompt": "One", "duration_seconds": 7},
        {"spoken_text": "Second sentence.", "visual_prompt": "Two", "duration_seconds": 7},
        {"spoken_text": "", "visual_prompt": "Three", "duration_seconds": 7},
    ]
    repaired = repair_scene_spoken_text(scenes, narration)
    assert repaired[2]["spoken_text"] == "Follow at twelve bamo."
