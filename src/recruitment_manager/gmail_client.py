"""Gmail API & Antigravity Gmail Plugin CLI monitoring, thread correlation, reply classification, and daily digests."""

from __future__ import annotations

import json
import re
import shutil
import subprocess
from datetime import datetime, timezone
from typing import Any

from sqlalchemy.orm import Session

from recruitment_manager.config import settings
from recruitment_manager.gmail_oauth import (
    check_standalone_oauth_status,
    load_refreshed_credentials,
    send_email_via_standalone_oauth,
)
from recruitment_manager.models import ActionRequiredItem, Application, Company, Opportunity, RecruiterMessage
from recruitment_manager.vault import get_vault

CLASSIFICATION_PATTERNS: list[tuple[str, re.Pattern[str], bool]] = [
    ("delivery_failure", re.compile(r"(?i)(undeliverable:|delivery status notification|address not found|recipientnotfound|550\s+5\.1\.|mail delivery subsystem|postmaster@|mailer-daemon@)"), False),
    ("offer", re.compile(r"(?i)(job offer|formal offer|pleased to offer|offer letter|compensation package)"), True),
    ("interview", re.compile(r"(?i)(interview invitation|schedule an interview|phone screen|technical interview|meet with our team|calendly|availability for a call)"), True),
    ("assessment", re.compile(r"(?i)(coding challenge|technical assessment|hackerrank|codility|take-home|online assessment|skills test)"), True),
    ("screening_request", re.compile(r"(?i)(security code for your application|complete.*screening|additional questions for your application|verify your application)"), True),
    ("document_request", re.compile(r"(?i)(please send.*transcript|please provide.*passport|request.*additional documents|updated cv|supporting documents required)"), True),
    ("rejection", re.compile(r"(?i)(unfortunately|not moving forward|other candidates|regret to inform|decided not to proceed|position has been filled)"), False),
    ("confirmation", re.compile(r"(?i)(thank you for applying|application received|we have received your application|we just received your application|application confirmation|thanks for applying|your application was successfully submitted|your application was sent to)"), False),
    ("employer_acknowledgment", re.compile(r"(?i)(automatic reply:.*application|we'?ll take a look at your resume|reviewing your application)"), False),
    ("job_alert", re.compile(r"(?i)(jobalert\.indeed\.com|match\.indeed\.com|info@glassdoor\.com|job newsletter|jobs2web|more .* jobs|better-fit job matches)"), False),
    ("recruiter_reply", re.compile(r"(?i)(recruiter|talent acquisition|hiring manager|following up on your application|next steps|jobportal)"), True),
]


def classify_recruiter_email(subject: str, snippet: str, sender_email: str = "") -> tuple[str, bool]:
    sender_low = (sender_email or "").lower()
    subj_low = (subject or "").lower()
    combined = f"{sender_email}\n{subject}\n{snippet}"

    # 1. Delivery failures / NDR bounces first
    if CLASSIFICATION_PATTERNS[0][1].search(combined):
        return "delivery_failure", False

    # 2. Self-sent outbound correspondence (applications, daily reports, internal digests)
    import os as _os
    _self_email = (_os.environ.get("RECRUITMENT_GMAIL_ADDRESS") or "applicant@example.com").lower()
    if _self_email in sender_low:
        return "outbound_correspondence", False

    # 3. Known job alerts & automated marketing newsletters (never treat as recruiter replies)
    if re.search(r"(?i)(jobalerts-noreply@linkedin\.com|jobalert\.indeed\.com|match\.indeed\.com|info@glassdoor\.com|jobs2web|job newsletter|better-fit job matches|is hiring:)", combined):
        return "job_alert", False

    # 4. Known non-recruitment / unrelated emails (scholarship, subscriptions, LinkedIn security/invitations)
    if re.search(r"(?i)(scholarship|tryhackme|doctoral|phd funding|security-noreply@linkedin\.com|invitations@linkedin\.com|accepted your invitation|new device registration)", combined):
        return "unrelated", False

    for label, pattern, needs_action in CLASSIFICATION_PATTERNS[1:]:
        if pattern.search(combined):
            return label, needs_action
    return "unrelated", False


def _gmail_cli_available() -> bool:
    return shutil.which("gmail") is not None


def check_gmail_oauth_status() -> dict[str, Any]:
    """Reports honest Gmail connectivity for both standalone systemd workers and active Antigravity sessions."""
    standalone = check_standalone_oauth_status()
    if standalone["configured"]:
        return standalone

    if _gmail_cli_available():
        return {
            "status": "connected_session_plugin_only",
            "configured": True,
            "unattended_capable": False,
            "mode": "gmail_cli",
            "standalone_status": standalone["status"],
            "detail": (
                "Official Antigravity Gmail plugin is active in this session (applicant@example.com). "
                "Standalone systemd workers require one-time Google Desktop OAuth setup for unattended post-GUI Gmail."
            ),
        }

    return standalone


def ingest_recruiter_message(
    session: Session,
    gmail_message_id: str,
    sender_email: str,
    subject: str,
    snippet: str,
    thread_id: str | None = None,
    received_at: datetime | None = None,
) -> RecruiterMessage:
    existing = session.query(RecruiterMessage).filter_by(gmail_message_id=gmail_message_id).first()
    if existing:
        return existing

    classification, action_needed = classify_recruiter_email(subject, snippet, sender_email)
    sender_domain = sender_email.split("@")[-1].rstrip(">").lower() if "@" in sender_email else ""

    company = None
    subj_snip_low = f"{subject} {snippet}".lower()
    for c in session.query(Company).all():
        c_norm = c.slug.replace("-", "")
        c_name_low = (c.name or "").lower()
        if sender_domain and (
            (len(c_norm) >= 4 and c_norm in sender_domain.replace(".", ""))
            or (c.career_portal_url and sender_domain in c.career_portal_url.lower())
        ):
            company = c
            break
        if len(c_name_low) >= 4 and c_name_low in subj_snip_low:
            company = c
            break

    app = None
    if company:
        app = (
            session.query(Application)
            .filter_by(company_id=company.id)
            .order_by(Application.updated_at.desc())
            .first()
        )
        if app and classification in ("interview", "assessment", "offer", "rejection"):
            app.status = classification
        elif app and classification == "delivery_failure" and app.status == "submitted":
            app.status = "delivery_failed"
            app.is_live_submission = False
            app.blocker_category = "recipient_not_found_bounce"
            app.last_error = f"Bounce detected via Gmail ({gmail_message_id}): {subject[:180]}"
        elif app and classification in ("confirmation", "employer_acknowledgment") and app.status == "awaiting_confirmation":
            app.status = "submitted"
            app.is_live_submission = True
            app.official_confirmation_id = app.official_confirmation_id or f"GMAIL-{gmail_message_id[:12]}"

    msg = RecruiterMessage(
        gmail_message_id=gmail_message_id,
        thread_id=thread_id,
        application_id=app.id if app else None,
        company_id=company.id if company else None,
        sender_email=sender_email[:250],
        subject=subject[:495],
        snippet=snippet[:2000],
        classification=classification,
        follow_up_status="pending_reply" if action_needed else "tracked",
        action_needed=action_needed,
        received_at=received_at or datetime.now(timezone.utc),
    )
    session.add(msg)
    session.flush()
    return msg


def _poll_via_gmail_cli(session: Session) -> dict[str, Any]:
    query = "(application OR interview OR assessment OR offer OR recruiter OR careers OR greenhouse OR ashby OR lever) newer_than:14d -in:sent"
    try:
        res = subprocess.run(
            ["gmail", "readonly", "search", query, "--max", "20", "--json"],
            capture_output=True,
            text=True,
            timeout=25,
            check=False,
        )
        if res.returncode != 0:
            return {"status": "cli_error", "ingested": 0, "detail": (res.stderr or res.stdout)[:240]}
        payload = json.loads(res.stdout) if res.stdout.strip() else []
        items = payload if isinstance(payload, list) else payload.get("messages", [])
        ingested = 0
        for item in items:
            mid = str(item.get("id") or item.get("ID") or "").strip()
            if not mid:
                continue
            if session.query(RecruiterMessage).filter_by(gmail_message_id=mid).first():
                continue
            sender = str(item.get("from") or item.get("From") or "unknown")
            subject = str(item.get("subject") or item.get("Subject") or "(No subject)")
            snippet = str(item.get("snippet") or item.get("Snippet") or "")
            thread_id = item.get("threadId") or item.get("thread_id")
            ingest_recruiter_message(
                session,
                gmail_message_id=mid,
                thread_id=str(thread_id) if thread_id else None,
                sender_email=sender,
                subject=subject,
                snippet=snippet,
            )
            ingested += 1

        # Resolve Gmail setup Action Required item cleanly
        ar = session.query(ActionRequiredItem).filter_by(item_key="global:gmail_oauth_setup").first()
        if ar and not ar.resolved:
            ar.resolved = True
            ar.resolved_at = datetime.now(timezone.utc)

        return {
            "status": "connected_antigravity_gmail_plugin",
            "ingested": ingested,
            "total_matched": len(items),
            "detail": f"Synced Gmail via official plugin ({ingested} new messages correlated).",
        }
    except Exception as exc:
        return {"status": "cli_error", "ingested": 0, "detail": f"{type(exc).__name__}: {exc}"}


def poll_gmail_inbox(session: Session) -> dict[str, Any]:
    """Polls Gmail via Antigravity Gmail CLI or Desktop OAuth token."""
    oauth = check_gmail_oauth_status()
    if not oauth["configured"]:
        return {"status": oauth["status"], "ingested": 0, "detail": oauth["detail"]}

    if oauth["mode"] == "gmail_cli":
        return _poll_via_gmail_cli(session)

    from googleapiclient.discovery import build

    creds, reason = load_refreshed_credentials()
    if creds is None:
        return {"status": "oauth_refresh_required", "ingested": 0, "detail": f"Standalone OAuth unavailable ({reason})."}

    service = build("gmail", "v1", credentials=creds, cache_discovery=False)
    query = "(application OR interview OR assessment OR offer OR recruiter OR careers OR undeliverable) newer_than:14d -in:sent"
    res = service.users().messages().list(userId="me", q=query, maxResults=25).execute()
    messages = res.get("messages", [])
    ingested = 0
    for m in messages:
        mid = m["id"]
        if session.query(RecruiterMessage).filter_by(gmail_message_id=mid).first():
            continue
        detail = service.users().messages().get(userId="me", id=mid, format="metadata", metadataHeaders=["From", "Subject"]).execute()
        headers = {h["name"].lower(): h["value"] for h in detail.get("payload", {}).get("headers", [])}
        ingest_recruiter_message(
            session,
            gmail_message_id=mid,
            thread_id=detail.get("threadId"),
            sender_email=headers.get("from", "unknown@unknown"),
            subject=headers.get("subject", "(No subject)"),
            snippet=detail.get("snippet", ""),
        )
        ingested += 1

    ar = session.query(ActionRequiredItem).filter_by(item_key="global:gmail_oauth_setup").first()
    if ar and not ar.resolved:
        ar.resolved = True
        ar.resolved_at = datetime.now(timezone.utc)

    return {"status": "connected_standalone_oauth", "ingested": ingested, "detail": f"Polled Gmail API via standalone Desktop OAuth ({ingested} new messages)."}


def build_daily_executive_digest(session: Session) -> dict[str, Any]:
    from datetime import timedelta as _td
    now = datetime.now(timezone.utc)
    myt_now = now + _td(hours=8)
    myt_today_start_utc = (myt_now.replace(hour=0, minute=0, second=0, microsecond=0) - _td(hours=8)).replace(tzinfo=None)
    utc_today_start = now.replace(hour=0, minute=0, second=0, microsecond=0).replace(tzinfo=None)

    total_opps = session.query(Opportunity).count()
    eligible_opps = (
        session.query(Opportunity)
        .filter(Opportunity.eligibility_status.in_(["eligible", "verified_eligible"]))
        .count()
    )
    live_apps = (
        session.query(Application)
        .filter(Application.status == "submitted", Application.is_live_submission.is_(True))
        .all()
    )
    def _naive_utc(dt: datetime | None) -> datetime | None:
        if dt is None:
            return None
        return dt.astimezone(timezone.utc).replace(tzinfo=None) if dt.tzinfo else dt

    live_submitted_today_myt = sum(1 for a in live_apps if a.applied_at and _naive_utc(a.applied_at) >= myt_today_start_utc)
    live_submitted_today_utc = sum(1 for a in live_apps if a.applied_at and _naive_utc(a.applied_at) >= utc_today_start)
    live_submitted_total = len(live_apps)

    advertised_total = 0
    eoi_total = 0
    unattended_total = 0
    unattended_advertised_total = 0
    interactive_confirmed_total = 0
    unlabeled_origin_total = 0
    portal_confirmed_total = 0
    linkedin_total = 0
    jobstreet_total = 0
    other_portal_total = 0
    email_dispatched_no_bounce_total = 0
    rolling_24h_cutoff = now.replace(tzinfo=None) - _td(hours=24)
    rolling_24h_count = 0
    for a in live_apps:
        ev = a.confirmation_evidence_json if isinstance(a.confirmation_evidence_json, dict) else {}
        app_type = ev.get("application_type", "advertised_vacancy")
        origin = str(ev.get("execution_origin", "")).lower().strip()
        is_unattended = origin in ("scheduled_unattended_worker", "scheduled_unattended_agent")
        is_explicit_interactive = origin in ("interactive_agent_submission", "manual_prompt_interactive") or (
            not origin and a.applied_at is not None and a.applied_at < datetime(2026, 12, 4, 0, 0, 0)
        )
        is_eoi = app_type == "authorized_expression_of_interest"
        if a.applied_at and a.applied_at >= rolling_24h_cutoff:
            rolling_24h_count += 1
        if is_eoi:
            eoi_total += 1
        else:
            advertised_total += 1
        if is_unattended:
            unattended_total += 1
            if not is_eoi:
                unattended_advertised_total += 1
        elif is_explicit_interactive:
            interactive_confirmed_total += 1
        else:
            unlabeled_origin_total += 1
        ch = (a.submission_channel or "").lower()
        if ch.startswith("portal:"):
            portal_confirmed_total += 1
            if "linkedin" in ch:
                linkedin_total += 1
            elif "jobstreet" in ch:
                jobstreet_total += 1
            else:
                other_portal_total += 1
        else:
            email_dispatched_no_bounce_total += 1

    ready_apps = (
        session.query(Application)
        .join(Opportunity)
        .filter(Application.status == "ready_to_submit", Application.blocker_category.is_(None))
        .all()
    )
    ready_to_submit = len(ready_apps)
    email_ready_queue = sum(1 for a in ready_apps if (a.opportunity and a.opportunity.ats_type == "direct_email") or not (a.submission_channel or "").startswith("portal:"))
    portal_ready_queue = ready_to_submit - email_ready_queue
    delivery_failures = session.query(Application).filter_by(status="delivery_failed").count()
    interviews = session.query(Application).filter_by(status="interview").count()
    offers = session.query(Application).filter_by(status="offer").count()
    rejections = session.query(Application).filter_by(status="rejection").count()
    employer_acks = (
        session.query(RecruiterMessage)
        .filter(RecruiterMessage.classification.in_(["confirmation", "employer_acknowledgment"]))
        .count()
    )
    genuine_recruiter_replies = (
        session.query(RecruiterMessage)
        .filter(RecruiterMessage.classification.in_(["recruiter_reply", "interview", "assessment", "offer", "document_request"]))
        .count()
    )

    return {
        "generated_at": now.isoformat(),
        "date_utc": now.strftime("%Y-%m-%d"),
        "date_myt": myt_now.strftime("%Y-%m-%d"),
        "daily_target": settings.daily_application_target,
        "live_submitted_today": live_submitted_today_myt,
        "live_submitted_today_myt": live_submitted_today_myt,
        "live_submitted_today_utc": live_submitted_today_utc,
        "live_submitted_total": live_submitted_total,
        "advertised_vacancy_submissions": advertised_total,
        "expression_of_interest_submissions": eoi_total,
        "unattended_submissions": unattended_total,
        "unattended_advertised_submissions": unattended_advertised_total,
        "interactive_submissions": interactive_confirmed_total,
        "unlabeled_origin_submissions": unlabeled_origin_total,
        "portal_confirmed_submissions": portal_confirmed_total,
        "linkedin_submissions": linkedin_total,
        "jobstreet_submissions": jobstreet_total,
        "other_portal_submissions": other_portal_total,
        "email_dispatched_no_bounce": email_dispatched_no_bounce_total,
        "email_share_pct": round((email_dispatched_no_bounce_total / live_submitted_total) * 100.0, 1) if live_submitted_total else 0.0,
        "rolling_24h_submissions": rolling_24h_count,
        "apps_per_hour_24h": round(rolling_24h_count / 24.0, 2),
        "delivery_failures": delivery_failures,
        "ready_to_submit_packages": ready_to_submit,
        "email_ready_queue": email_ready_queue,
        "portal_ready_queue": portal_ready_queue,
        "total_opportunities": total_opps,
        "eligible_opportunities": eligible_opps,
        "interviews": interviews,
        "offers": offers,
        "rejections": rejections,
        "employer_acknowledgments": employer_acks,
        "genuine_recruiter_responses": genuine_recruiter_replies,
        "recruiter_messages": genuine_recruiter_replies,
        "gmail_status": check_gmail_oauth_status()["status"],
    }
