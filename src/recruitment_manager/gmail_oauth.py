"""Official Google Desktop OAuth 2.0 workflow for standalone systemd Gmail operations.

Provides encrypted token storage (Fernet vault, 0600 permissions), silent refresh
in headless systemd workers, authorized direct-email sending with PDF attachments,
and recruiter inbox polling without ever touching unsupported plugin credentials.
"""

from __future__ import annotations

import argparse
import base64
import json
import mimetypes
from email.message import EmailMessage
from pathlib import Path
from typing import Any

from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow
from googleapiclient.discovery import build

from recruitment_manager.config import settings
from recruitment_manager.vault import get_vault

GMAIL_SCOPES = [
    "https://www.googleapis.com/auth/gmail.readonly",
    "https://www.googleapis.com/auth/gmail.send",
    "https://www.googleapis.com/auth/calendar.readonly",
]

TOKEN_VAULT_NAME = "gmail_oauth_token"


def find_desktop_oauth_client() -> Path | None:
    """Locates user-supplied Google Desktop OAuth client JSON in private_dir (0600)."""
    settings.ensure_directories()
    patterns = (
        "*google-desktop-client*.json",
        "*client_secret*.json",
        "gmail_oauth_client.json",
    )
    for pat in patterns:
        matches = sorted(settings.private_dir.glob(pat))
        if matches:
            return matches[0]
    return None


def load_refreshed_credentials() -> tuple[Credentials | None, str]:
    """Loads Fernet-encrypted OAuth credentials from local vault and refreshes silently if expired."""
    vault = get_vault()
    token_data = vault.read_json(TOKEN_VAULT_NAME)
    if not token_data:
        return None, "missing_vault_token"

    creds = Credentials.from_authorized_user_info(token_data, scopes=GMAIL_SCOPES)
    if creds.expired and creds.refresh_token:
        try:
            creds.refresh(Request())
            vault.write_json(TOKEN_VAULT_NAME, json.loads(creds.to_json()))
        except Exception as exc:
            return None, f"refresh_failed:{type(exc).__name__}"

    if not creds.valid:
        return None, "invalid_credentials"
    return creds, "valid"


def check_standalone_oauth_status() -> dict[str, Any]:
    """Reports honest standalone systemd OAuth status (never confuses session-only plugin CLI)."""
    vault = get_vault()
    client_path = find_desktop_oauth_client()
    if vault.exists(TOKEN_VAULT_NAME):
        creds, reason = load_refreshed_credentials()
        if creds is not None:
            return {
                "status": "connected_standalone_oauth",
                "configured": True,
                "unattended_capable": True,
                "mode": "desktop_oauth",
                "has_refresh_token": bool(creds.refresh_token),
                "detail": "Encrypted Google Desktop OAuth token verified in vault with automatic refresh for standalone systemd workers.",
            }
        return {
            "status": "oauth_refresh_required",
            "configured": False,
            "unattended_capable": False,
            "mode": "desktop_oauth",
            "detail": f"Encrypted OAuth token requires re-authorization ({reason}). Run: .venv/bin/python -m recruitment_manager.gmail_oauth authorize",
        }

    if client_path:
        return {
            "status": "awaiting_oauth_consent",
            "configured": False,
            "unattended_capable": False,
            "mode": "desktop_oauth",
            "client_file": client_path.name,
            "detail": (
                f"Google Desktop OAuth client detected ({client_path.name}). "
                "Complete one-time browser consent via: .venv/bin/python -m recruitment_manager.gmail_oauth authorize"
            ),
        }

    return {
        "status": "standalone_oauth_not_configured",
        "configured": False,
        "unattended_capable": False,
        "mode": "none",
        "testing_mode_expiry_note": (
            "IMPORTANT: Google Cloud OAuth apps left in 'Testing' publishing status expire refresh tokens after 7 days. "
            "For sustainable uninterrupted 24/7 systemd Gmail operations, switch the OAuth Consent Screen publishing "
            "status to 'In Production' (or re-authorize every 6 days if kept in Testing)."
        ),
        "detail": (
            f"Standalone systemd Gmail requires a one-time Google Desktop OAuth client JSON at "
            f"{settings.private_dir / 'google-desktop-client.json'} (chmod 600), followed by "
            "`.venv/bin/python -m recruitment_manager.gmail_oauth authorize`."
        ),
    }


def run_interactive_oauth_authorization(port: int = 8790, open_browser: bool = False) -> dict[str, Any]:
    """Runs one-time official Google Desktop OAuth consent flow (headless-safe: prints auth URL cleanly without X11)."""
    client_path = find_desktop_oauth_client()
    if not client_path:
        raise FileNotFoundError(
            f"Google Desktop OAuth client JSON not found in {settings.private_dir}. "
            f"Place your OAuth Desktop client JSON at {settings.private_dir / 'google-desktop-client.json'} (chmod 600)."
        )

    if client_path.stat().st_mode & 0o077:
        raise PermissionError("Desktop OAuth client must be owner-only (chmod 600)")

    flow = InstalledAppFlow.from_client_secrets_file(
        str(client_path), GMAIL_SCOPES, autogenerate_code_verifier=True
    )
    creds = flow.run_local_server(
        host="127.0.0.1",
        port=port,
        open_browser=open_browser,
        access_type="offline",
        prompt="consent",
        login_hint=os.environ.get("RECRUITMENT_GMAIL_ADDRESS") or None,
        timeout_seconds=300,
    )
    if not creds.refresh_token or not creds.has_scopes(GMAIL_SCOPES):
        raise RuntimeError("Google did not grant all required scopes and offline access")
    gmail = build("gmail", "v1", credentials=creds, cache_discovery=False)
    profile = gmail.users().getProfile(userId="me").execute()
    expected_email = os.environ.get("RECRUITMENT_GMAIL_ADDRESS", "").strip().casefold()
    if expected_email and profile.get("emailAddress", "").casefold() != expected_email:
        raise RuntimeError("Select the recruitment Google account and try again")
    calendar = build("calendar", "v3", credentials=creds, cache_discovery=False)
    calendar.calendarList().list(maxResults=1).execute()
    token_payload = json.loads(creds.to_json())
    get_vault().write_json(TOKEN_VAULT_NAME, token_payload)
    return {
        "status": "connected_standalone_oauth",
        "has_refresh_token": bool(creds.refresh_token),
        "scopes": list(creds.scopes or GMAIL_SCOPES),
        "vault_key": TOKEN_VAULT_NAME,
    }


def send_email_via_standalone_oauth(
    to_email: str,
    subject: str,
    body_text: str,
    attachment_paths: list[Path] | None = None,
) -> dict[str, Any]:
    """Sends an authorized email (optionally with PDF attachments) via standalone Desktop OAuth Gmail API."""
    creds, reason = load_refreshed_credentials()
    if creds is None:
        return {"ok": False, "error": f"standalone_oauth_unavailable:{reason}"}

    msg = EmailMessage()
    msg["To"] = to_email
    msg["Subject"] = subject
    msg.set_content(body_text)

    for att in attachment_paths or []:
        p = Path(att)
        if not p.exists():
            return {"ok": False, "error": f"attachment_missing:{p.name}"}
        ctype, _ = mimetypes.guess_type(str(p))
        maintype, subtype = (ctype or "application/pdf").split("/", 1)
        msg.add_attachment(p.read_bytes(), maintype=maintype, subtype=subtype, filename=p.name)

    raw = base64.urlsafe_b64encode(msg.as_bytes()).decode("ascii")
    service = build("gmail", "v1", credentials=creds, cache_discovery=False)
    sent = service.users().messages().send(userId="me", body={"raw": raw}).execute()
    return {
        "ok": True,
        "gmail_message_id": sent.get("id"),
        "thread_id": sent.get("threadId"),
        "channel": "standalone_desktop_oauth_gmail_api",
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Standalone Google Desktop OAuth 2.0 manager for Recruitment Manager")
    parser.add_argument("action", choices=["status", "authorize", "test-refresh"], default="status", nargs="?")
    parser.add_argument("--port", type=int, default=8790)
    args = parser.parse_args()

    if args.action == "status":
        print(json.dumps(check_standalone_oauth_status(), indent=2))
    elif args.action == "authorize":
        res = run_interactive_oauth_authorization(port=args.port)
        print(json.dumps(res, indent=2))
    elif args.action == "test-refresh":
        creds, reason = load_refreshed_credentials()
        print(json.dumps({"valid": creds is not None, "reason": reason}, indent=2))


if __name__ == "__main__":
    main()
