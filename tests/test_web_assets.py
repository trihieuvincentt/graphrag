from pathlib import Path


WEB_DIR = Path(__file__).parents[1] / "web"


def test_ui_uses_project_chat_api_and_rag_modes():
    html = (WEB_DIR / "index.html").read_text(encoding="utf-8")
    js = (WEB_DIR / "app.js").read_text(encoding="utf-8")

    assert 'fetch("/api/chat"' in js
    assert "message: query, mode: settings.mode" in js
    assert 'option value="auto"' in html
    assert 'option value="search"' in html
    assert 'id="retrieval-strategy"' in html
    assert "data.reply" in js
    assert "data.sources" in js


def test_ui_does_not_offer_unimplemented_upload_or_voice_features():
    html = (WEB_DIR / "index.html").read_text(encoding="utf-8")
    js = (WEB_DIR / "app.js").read_text(encoding="utf-8")

    assert "/api/ingest" not in js
    assert "SpeechRecognition" not in js
    assert 'id="upload-documents"' not in html
    assert 'id="voice-button"' not in html
