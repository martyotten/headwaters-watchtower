from wt import control
from wt.settings import Settings


def test_pause_switch(monkeypatch):
    monkeypatch.setenv("WATCHTOWER_PAUSED", "true")
    assert control.skip_if_paused("x")
    monkeypatch.setenv("WATCHTOWER_PAUSED", "false")
    assert not control.is_paused()
    monkeypatch.delenv("WATCHTOWER_PAUSED")
    assert not control.is_paused()


def test_settings_model_override(monkeypatch):
    monkeypatch.setenv("SITE_URLS", "https://a.test, https://b.test")
    assert Settings().site_urls == ["https://a.test", "https://b.test"]
    assert Settings().model_for("digest") == "claude-haiku-5-5"
    monkeypatch.setenv("MODEL_DIGEST", "claude-sonnet-5-5")
    assert Settings().model_for("digest") == "claude-sonnet-5-5"
