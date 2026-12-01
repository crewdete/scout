"""Operator command-line tool.

    scout auth issue-setup-token --purpose bootstrap|operator_recovery [--issued-by NAME]

Run on the server (e.g. the hosting dashboard shell). The token is printed once and
stored only as a hash. It is single-use, purpose-bound, expires within 30 minutes,
supersedes earlier unused tokens of the same purpose, and is recorded as a security
event when issued and when consumed.
"""

from __future__ import annotations

import argparse
import asyncio
import sys
from datetime import timedelta

from scout.auth.errors import AuthError
from scout.auth.secrets import RecoveryCodeHasher
from scout.auth.service import SETUP_TOKEN_MAX_LIFETIME, SETUP_TOKEN_PURPOSES, AuthService
from scout.clock import SystemClock
from scout.config import load_settings
from scout.db import create_engine, create_sessionmaker


async def _issue(purpose: str, issued_by: str, ttl_minutes: int) -> int:
    settings = load_settings()
    engine = create_engine(settings)
    try:
        async with create_sessionmaker(engine)() as db:
            svc = AuthService(db, settings, SystemClock(), RecoveryCodeHasher(settings))
            try:
                issued = await svc.issue_setup_token(
                    purpose=purpose, issued_by=issued_by, ttl=timedelta(minutes=ttl_minutes)
                )
            except AuthError as exc:
                print(f"error: {exc.message}", file=sys.stderr)
                return 2
    finally:
        await engine.dispose()
    print(f"purpose:    {issued.purpose}")
    print(f"expires_at: {issued.expires_at.isoformat()}")
    print(f"token:      {issued.token}")
    print("This token is shown only once and works once. Do not store it.", file=sys.stderr)
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="scout")
    sub = parser.add_subparsers(dest="group", required=True)
    auth = sub.add_parser("auth", help="authentication operations").add_subparsers(
        dest="command", required=True
    )
    issue = auth.add_parser("issue-setup-token", help="issue a one-time setup token")
    issue.add_argument("--purpose", choices=SETUP_TOKEN_PURPOSES, required=True)
    issue.add_argument("--issued-by", default="operator-cli")
    max_minutes = int(SETUP_TOKEN_MAX_LIFETIME.total_seconds() // 60)
    issue.add_argument("--ttl-minutes", type=int, default=max_minutes)
    args = parser.parse_args(argv)
    if not 1 <= args.ttl_minutes <= max_minutes:
        parser.error(f"--ttl-minutes must be between 1 and {max_minutes}")
    return asyncio.run(_issue(args.purpose, args.issued_by, args.ttl_minutes))


if __name__ == "__main__":
    raise SystemExit(main())
