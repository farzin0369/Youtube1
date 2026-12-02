import json
import urllib.request

from scripts.bamo_delegation_factory import discover_wikipedia_sources


class FakeResponse:
    def __init__(self, payload):
        self.payload = json.dumps(payload).encode("utf-8")

    def read(self):
        return self.payload

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb):
        return False


def test_wikipedia_source_discovery_returns_real_page_and_excerpt(monkeypatch):
    responses = [
        FakeResponse({"query": {"search": [{"title": "Change blindness"}]}}),
        FakeResponse({
            "query": {
                "pages": {
                    "123": {
                        "pageid": 123,
                        "title": "Change blindness",
                        "extract": "Change blindness is a perceptual phenomenon that occurs when a change in a visual stimulus is introduced and the observer does not notice it. " * 3,
                    }
                }
            }
        }),
    ]
    monkeypatch.setattr(urllib.request, "urlopen", lambda request, timeout=15: responses.pop(0))
    result = discover_wikipedia_sources({
        "title": "Why Your Brain Deletes Most of What You See",
        "summary": "Change blindness and attention.",
    })
    assert len(result) == 1
    assert result[0]["title"] == "Change blindness"
    assert result[0]["url"] == "https://en.wikipedia.org/?curid=123"
    assert len(result[0]["excerpt"]) > 120
