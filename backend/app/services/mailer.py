"""Outgoing email over SMTP.

`send` raises (MailNotConfigured, MailRefused) for callers that report the outcome to an administrator;
`send_quiet` is for background tasks after a response and only logs. Background senders receive plain values,
never ORM rows (the request's session is closed by the time they run).

Tests replace `smtplib.SMTP` / `SMTP_SSL` with a function that raises a BaseException subclass (see
tests/conftest.py), so no test can deliver real mail even through `send_quiet`'s `except Exception`.
"""
import logging
import smtplib
import ssl
from email.message import EmailMessage
from email.utils import make_msgid

from app.config import get_settings

log = logging.getLogger(__name__)


class MailNotConfigured(Exception):
    pass


class MailRefused(Exception):
    pass


def configured() -> bool:
    return get_settings().mail_configured


def build(to: list[str], subject: str, body: str, *, cc: list[str] | None = None,
          attachments: list[tuple[str, bytes, str]] | None = None, reply_to: str | None = None) -> EmailMessage:
    cfg = get_settings()
    msg = EmailMessage()
    msg["From"] = cfg.smtp_from
    msg["To"] = ", ".join(to)
    if cc:
        msg["Cc"] = ", ".join(cc)
    if reply_to:
        msg["Reply-To"] = reply_to
    msg["Subject"] = subject
    msg["Message-ID"] = make_msgid()
    msg.set_content(body)
    for name, data, mime in attachments or []:
        maintype, _, subtype = mime.partition("/")
        msg.add_attachment(data, maintype=maintype, subtype=subtype.split(";")[0] or "octet-stream", filename=name)
    return msg


def _deliver(msg: EmailMessage) -> None:
    cfg = get_settings()
    if cfg.smtp_ssl:
        conn = smtplib.SMTP_SSL(cfg.smtp_host, cfg.smtp_port, timeout=cfg.smtp_timeout_seconds,
                                context=ssl.create_default_context())
    else:
        conn = smtplib.SMTP(cfg.smtp_host, cfg.smtp_port, timeout=cfg.smtp_timeout_seconds)
    with conn:
        if not cfg.smtp_ssl and cfg.smtp_starttls:
            conn.starttls(context=ssl.create_default_context())
        if cfg.smtp_user:
            conn.login(cfg.smtp_user, cfg.smtp_password)
        conn.send_message(msg)


def send(to: list[str], subject: str, body: str, **kw) -> None:
    if not configured():
        raise MailNotConfigured("Outgoing email is not configured on this deployment")
    msg = build(to, subject, body, **kw)
    try:
        _deliver(msg)
    except (smtplib.SMTPException, OSError) as e:
        raise MailRefused(f"{type(e).__name__}: {e}") from e


def send_quiet(to: list[str], subject: str, body: str, **kw) -> bool:
    """Send from a background task; never raises an ordinary exception. Returns whether the mail went out."""
    if not to:
        return False
    try:
        send(to, subject, body, **kw)
        return True
    except MailNotConfigured:
        log.info("mail not configured; not sent: %s", subject)
    except Exception as e:  # noqa: BLE001
        log.warning("mail to %d recipient(s) failed: %s", len(to), type(e).__name__)
        try:
            from app.ops.events import capture_event
            capture_event("backend", "warning", f"Outgoing email failed: {type(e).__name__}", route="mail:*",
                          exception_type=type(e).__name__)
        except Exception:  # noqa: BLE001
            pass
    return False
