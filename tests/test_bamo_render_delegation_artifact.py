import json
from pathlib import Path

from scripts import bamo_render_delegation_artifact as renderer


def test_render_artifact_uses_agent_scene_and_caption_data(monkeypatch, tmp_path):
    artifact_path = tmp_path / "BAMO_DELEGATION_test.json"
    artifact_path.write_text(json.dumps({
        "idea_id": "test",
        "category": "Science",
        "hook": "Look closer.",
        "narration": "A short narration for the test.",
        "seo": {"title": "Test short"},
        "scene_plan": [{"visual_prompt": "A cinematic test scene", "duration_seconds": 20}],
        "visual_direction": {"visual_style": "Documentary"},
        "captions": {"caption_cues": [{"scene_index": 0, "text": "Test caption"}]},
    }), encoding="utf-8")
    monkeypatch.setattr(renderer, "ROOT", tmp_path)
    seen = {}

    def fake_render(narration, out_mp4, **kwargs):
        seen.update(kwargs)
        return out_mp4

    def fake_run(args, check, capture_output):
        Path(args[-1]).write_bytes(b"thumbnail")

    monkeypatch.setattr(renderer, "render_short", fake_render)
    monkeypatch.setattr(renderer.subprocess, "run", fake_run)
    result = renderer.render_artifact(artifact_path)
    assert seen["scene_plan"][0]["visual_prompt"] == "A cinematic test scene"
    assert seen["caption_cues"][0]["text"] == "Test caption"
    assert result["render"]["ok"] is True
    assert result["upload"]["attempted"] is False
