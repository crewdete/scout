"""Project guardrails enforced as tests (SCOUT_SPEC §2, §10A; architecture §9.2, §10.2).

- No email, WhatsApp, Telegram, SMS or other external messaging libraries.
- No outbound-mail standard-library modules in application code.
- The Anthropic SDK may only ever be imported by the future ``scout.llm_gateway``
  module (spend-cap enforcement point); in Phase 04.1 it is not a dependency at all.
"""

from __future__ import annotations

import re
import tomllib
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1]
SRC_DIR = BACKEND_DIR / "src" / "scout"

FORBIDDEN_PACKAGES = {
    # email
    "sendgrid",
    "aiosmtplib",
    "yagmail",
    "fastapi-mail",
    "flask-mail",
    "postmarker",
    "mailgun",
    "mailjet-rest",
    "boto3-ses",
    "resend",
    "emails",
    "redmail",
    # SMS / WhatsApp / voice
    "twilio",
    "vonage",
    "nexmo",
    "plivo",
    "messagebird",
    "pywhatkit",
    "heyoo",
    "whatsapp-api-client-python",
    "pywa",
    "whatsapp-python",
    # Telegram
    "python-telegram-bot",
    "pytelegrambotapi",
    "aiogram",
    "telethon",
    "pyrogram",
    # other chat/messaging platforms
    "slack-sdk",
    "slackclient",
    "discord-py",
    "discord.py",
    "pushbullet-py",
    "pushover",
}

FORBIDDEN_STDLIB_IMPORTS = re.compile(r"^\s*(from|import)\s+(smtplib|imaplib|poplib)\b", re.M)
ANTHROPIC_IMPORT = re.compile(r"^\s*(from|import)\s+anthropic\b", re.M)
LLM_GATEWAY_PACKAGE = SRC_DIR / "llm_gateway"


def _normalize(name: str) -> str:
    return re.split(r"[\s\[<>=!~;]", name.strip(), maxsplit=1)[0].lower().replace("_", "-")


def _declared_packages() -> set[str]:
    data = tomllib.loads((BACKEND_DIR / "pyproject.toml").read_text(encoding="utf-8"))
    names = {_normalize(d) for d in data["project"]["dependencies"]}
    for group in data.get("dependency-groups", {}).values():
        names |= {_normalize(d) for d in group if isinstance(d, str)}
    return names


def _locked_packages() -> set[str]:
    lock = BACKEND_DIR / "uv.lock"
    if not lock.exists():
        return set()
    data = tomllib.loads(lock.read_text(encoding="utf-8"))
    return {_normalize(p["name"]) for p in data.get("package", [])}


def _source_files() -> list[Path]:
    return sorted(SRC_DIR.rglob("*.py"))


def test_no_messaging_packages_declared_or_locked() -> None:
    forbidden = {_normalize(p) for p in FORBIDDEN_PACKAGES}
    offenders = (_declared_packages() | _locked_packages()) & forbidden
    assert not offenders, f"external messaging packages are not allowed: {sorted(offenders)}"


def test_no_mail_protocol_modules_in_application_code() -> None:
    offenders = [
        str(path.relative_to(BACKEND_DIR))
        for path in _source_files()
        if FORBIDDEN_STDLIB_IMPORTS.search(path.read_text(encoding="utf-8"))
    ]
    assert not offenders, f"mail protocol modules are not allowed: {offenders}"


def test_anthropic_sdk_only_inside_llm_gateway() -> None:
    offenders = [
        str(path.relative_to(BACKEND_DIR))
        for path in _source_files()
        if ANTHROPIC_IMPORT.search(path.read_text(encoding="utf-8"))
        and LLM_GATEWAY_PACKAGE not in path.parents
    ]
    assert not offenders, f"Claude calls must go through scout.llm_gateway: {offenders}"


def test_claude_sdk_not_a_dependency_in_phase_04_1() -> None:
    assert "anthropic" not in _declared_packages()


def test_example_env_keeps_live_fetching_disabled() -> None:
    example = (BACKEND_DIR / ".env.example").read_text(encoding="utf-8")
    assert re.search(r"^SCOUT_SOURCES_LIVE_FETCH_ENABLED=false$", example, re.M)
