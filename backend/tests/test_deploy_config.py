"""Deployment configuration: hosted database URLs and cross-origin settings."""
from app.config import Settings


def test_hosted_database_urls_use_psycopg_driver():
    for url in ("postgres://u:p@host:5432/fsh", "postgresql://u:p@host/fsh"):
        assert Settings(database_url=url).database_url.startswith("postgresql+psycopg://u:p@host")
    explicit = "postgresql+psycopg://u:p@host/fsh"
    assert Settings(database_url=explicit).database_url == explicit


def test_cors_origins_and_preview_regex_from_environment(monkeypatch):
    monkeypatch.setenv("FSH_CORS_ORIGINS", '["https://food-security-hub.vercel.app"]')
    monkeypatch.setenv("FSH_CORS_ORIGIN_REGEX", r"^https://food-security-hub(-[a-z0-9-]+)?\.vercel\.app$")
    s = Settings()
    assert s.cors_origins == ["https://food-security-hub.vercel.app"]
    import re
    assert re.match(s.cors_origin_regex, "https://food-security-hub-git-main-team.vercel.app")
    assert not re.match(s.cors_origin_regex, "https://evil.example.com")


def test_blank_dashboard_values_fall_back_to_defaults(monkeypatch):
    monkeypatch.setenv("FSH_CORS_ORIGINS", "")
    monkeypatch.setenv("FSH_COMTRADE_API_KEY", "")
    s = Settings()
    assert s.cors_origins == ["http://localhost:3000", "http://127.0.0.1:3000"]
    assert s.comtrade_api_key == ""


def test_cors_origins_accept_plain_or_comma_separated_urls(monkeypatch):
    for raw in ("https://food-security-hub.vercel.app", "https://food-security-hub.vercel.app/",
                '["https://food-security-hub.vercel.app"]', " https://food-security-hub.vercel.app , "):
        monkeypatch.setenv("FSH_CORS_ORIGINS", raw)
        assert Settings().cors_origins == ["https://food-security-hub.vercel.app"]
    monkeypatch.setenv("FSH_CORS_ORIGINS", "https://a.example, https://b.example")
    assert Settings().cors_origins == ["https://a.example", "https://b.example"]
    monkeypatch.setenv("FSH_CORS_ORIGINS", " ")
    assert Settings().cors_origins == []
