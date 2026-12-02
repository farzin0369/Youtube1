from scripts import bamo_visuals
from scripts.bamo_hyperframes_factory import _write_composition


def test_visual_search_uses_agent_scene_queries_first(monkeypatch, tmp_path):
    seen = []
    monkeypatch.setattr(
        bamo_visuals,
        "nasa_media",
        lambda query, images=3, videos=2: (seen.append(query) or ([], [])),
    )
    monkeypatch.setattr(bamo_visuals, "wikimedia_image_urls", lambda query, limit=2: [])
    images, videos = bamo_visuals.collect_visuals(
        "A science short",
        "Science",
        tmp_path,
        scene_queries=[
            "A spacecraft passing Saturn's rings in deep space",
            "A close-up of ice crystals forming under magnification",
        ],
        max_images=2,
        max_videos=1,
    )
    assert images == []
    assert videos == []
    assert seen[:2] == [
        "A spacecraft passing Saturn's rings in deep space",
        "A close-up of ice crystals forming under magnification",
    ]


def test_hyperframes_composition_includes_agent_scene_callouts(tmp_path):
    _write_composition(
        tmp_path,
        title="A science short",
        hook="Look closer.",
        narration=" ".join(["word"] * 50),
        duration=21,
        has_aroll=False,
        scene_plan=[
            {"spoken_text": "First phrase.", "visual_prompt": "Scene one", "on_screen_text": "Scene one label", "duration_seconds": 7},
            {"spoken_text": "Second phrase.", "visual_prompt": "Scene two", "on_screen_text": "Scene two label", "duration_seconds": 7},
            {"spoken_text": "Third phrase.", "visual_prompt": "Scene three", "on_screen_text": "Scene three label", "duration_seconds": 7},
        ],
        caption_cues=[
            {"scene_index": 0, "text": "First agent caption"},
            {"scene_index": 1, "text": "Second agent caption"},
            {"scene_index": 2, "text": "Third agent caption"},
        ],
    )
    html = (tmp_path / "index.html").read_text(encoding="utf-8")
    assert "callout-0" in html
    assert "First agent caption" in html
    assert "Second agent caption" in html
    assert "Third agent caption" in html
