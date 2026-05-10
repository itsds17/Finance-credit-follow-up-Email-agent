from __future__ import annotations

import os
import smtplib
import socket
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from pathlib import Path
from typing import Optional, Tuple

from dotenv import load_dotenv

from agents.utils import validate_email


def _load_env() -> None:
    load_dotenv(dotenv_path=Path(__file__).resolve().parents[1] / ".env", override=False)


def _parse_allowed(raw: str) -> set[str]:
    if not raw:
        return set()
    out = set()
    for e in raw.split(","):
        e = e.strip().strip('"').strip("'")
        v = validate_email(e)
        if v:
            out.add(v.lower())
    return out


def send_email_detailed(to_email: str, subject: str, body: str) -> Tuple[bool, Optional[str]]:
    _load_env()
    sender = os.getenv("EMAIL_ADDRESS", "").strip()
    pwd = os.getenv("EMAIL_PASSWORD", "").strip()
    test_mode = os.getenv("TEST_MODE", "0").strip() == "1"
    whitelist = _parse_allowed(os.getenv("ALLOWED_TEST_EMAILS", ""))

    to_ok = validate_email(to_email)
    sender_ok = validate_email(sender)
    if not to_ok:
        return False, "Invalid recipient email."
    if not sender_ok or not pwd:
        return False, "EMAIL_ADDRESS / EMAIL_PASSWORD missing in .env"
    if test_mode and to_ok.lower() not in whitelist:
        return False, "Blocked by TEST_MODE whitelist."

    msg = MIMEMultipart()
    msg["From"] = sender_ok
    msg["To"] = to_ok
    msg["Subject"] = (subject or "").strip()[:180]
    msg.attach(MIMEText(body or "", "plain", "utf-8"))

    try:
        with smtplib.SMTP("smtp.gmail.com", 587, timeout=20) as server:
            server.ehlo()
            server.starttls()
            server.ehlo()
            server.login(sender_ok, pwd)
            server.sendmail(sender_ok, [to_ok], msg.as_string())
        return True, None
    except (smtplib.SMTPException, socket.timeout, OSError) as e:
        return False, f"SMTP error: {type(e).__name__}: {e}"


def send_email(to_email: str, subject: str, body: str) -> bool:
    ok, _ = send_email_detailed(to_email, subject, body)
    return ok

