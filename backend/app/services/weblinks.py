"""The public web address, for links in emails and feeds."""
from app.config import get_settings


def web_base() -> str:
    cfg = get_settings()
    if cfg.public_web_url:
        return cfg.public_web_url.rstrip("/")
    return next((o.rstrip("/") for o in cfg.cors_origins if o.startswith("https://")), "").rstrip("/") or \
        (cfg.cors_origins[0].rstrip("/") if cfg.cors_origins else "")
