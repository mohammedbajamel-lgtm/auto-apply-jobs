"""Application preflight, duplicate prevention, checkpoint/resume, confirmation detection, and Action Required gating."""

from __future__ import annotations

import hashlib
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from sqlalchemy.orm import Session

from recruitment_manager.ats.registry import ATS_TEMPLATES, detect_ats_type
from recruitment_manager.models import (
    ActionRequiredItem,
    Application,
    ApplicationEvent,
    DocumentRecord,
    Opportunity,
)
from recruitment_manager.profile import load_or_seed_profile


def upsert_action_required(
    session: Session,
    item_key: str,
    category: str,
    title: str,
    description: str,
    company_name: str | None = None,
    opportunity_id: int | None = None,
    application_id: int | None = None,
    priority: str = "high",
) -> ActionRequiredItem:
    item = session.query(ActionRequiredItem).filter_by(item_key=item_key).first()
    if not item:
        item = ActionRequiredItem(
            item_key=item_key,
            category=category,
            title=title,
            description=description,
            company_name=company_name,
            opportunity_id=opportunity_id,
            application_id=application_id,
            priority=priority,
            resolved=False,
        )
        session.add(item)
    else:
        item.description = description
        item.priority = priority
    session.flush()
    return item


def log_application_event(
    session: Session,
    app: Application,
    stage: str,
    event_type: str,
    summary: str,
    evidence: dict[str, Any] | None = None,
) -> ApplicationEvent:
    ev = ApplicationEvent(
        application_id=app.id,
        stage=stage,
        event_type=event_type,
        summary=summary[:495],
        evidence_json=evidence,
    )
    session.add(ev)
    session.flush()
    return ev


def ensure_unique_application(session: Session, opp: Opportunity) -> tuple[Application, bool]:
    """Guarantees duplicate submission prevention via unique opportunity_id lookup."""
    existing = session.query(Application).filter_by(opportunity_id=opp.id).first()
    if existing:
        return existing, False
    app = Application(
        opportunity_id=opp.id,
        company_id=opp.company_id,
        status="preparing",
        submission_channel=f"ats:{opp.ats_type}",
        checkpoint_stage="initialized",
    )
    session.add(app)
    session.flush()
    log_application_event(
        session,
        app,
        stage="initialized",
        event_type="application_created",
        summary=f"Created application record for {opp.title} via {opp.ats_type}.",
        evidence={"official_apply_url": opp.official_apply_url, "requisition_id": opp.external_requisition_id},
    )
    return app, True


def run_preflight_validation(
    session: Session,
    app: Application,
    cv_doc: DocumentRecord | None,
    cl_doc: DocumentRecord | None,
) -> dict[str, Any]:
    """Validates documents, official route, duplicate safety, and verified applicant contact details."""
    profile = load_or_seed_profile()
    opp = app.opportunity
    missing_applicant_gates: list[str] = []
    technical_issues: list[str] = []

    # 1. Duplicate submission guard
    if app.status == "submitted" and app.official_confirmation_id:
        return {
            "passed": False,
            "duplicate_blocked": True,
            "technical_issues": ["already_submitted_duplicate_prevented"],
            "applicant_only_gates": [],
        }

    # 2. Official HTTPS or authorized direct-email (mailto:) route qualification
    is_valid_direct_email = (
        opp.ats_type == "direct_email"
        and opp.official_apply_url.startswith("mailto:")
        and "@" in opp.official_apply_url
    )
    if (
        not is_valid_direct_email
        and not opp.official_apply_url.startswith("https://")
        and not opp.official_apply_url.startswith("http://127.0.0.1")
    ):
        technical_issues.append("non_https_official_url")

    # 3. Document QA checks
    if not cv_doc or not cv_doc.qa_passed or not Path(cv_doc.file_path).exists():
        technical_issues.append("cv_missing_or_failed_qa")
    if not cl_doc or not cl_doc.qa_passed or not Path(cl_doc.file_path).exists():
        technical_issues.append("cover_letter_missing_or_failed_qa")

    # 4. Truthful applicant contact verification (never fabricate personal email/phone!)
    contact = profile.get("contact", {})
    if not contact.get("email") or not contact.get("email_verified"):
        missing_applicant_gates.append("verified_applicant_email_required")
    if not contact.get("phone") or not contact.get("phone_verified"):
        missing_applicant_gates.append("verified_applicant_phone_required")

    passed = not technical_issues and not missing_applicant_gates
    report = {
        "passed": passed,
        "duplicate_blocked": False,
        "ats_type": detect_ats_type(opp.official_apply_url),
        "cv_sha256": cv_doc.sha256 if cv_doc else None,
        "cover_letter_sha256": cl_doc.sha256 if cl_doc else None,
        "technical_issues": technical_issues,
        "applicant_only_gates": missing_applicant_gates,
        "checked_at": datetime.now(timezone.utc).isoformat(),
    }

    app.cv_document_id = cv_doc.id if cv_doc else app.cv_document_id
    app.cover_letter_document_id = cl_doc.id if cl_doc else app.cover_letter_document_id
    app.preflight_passed = passed
    app.preflight_report_json = report

    if technical_issues:
        app.status = "correcting"
        app.blocker_category = "technical_document"
    elif missing_applicant_gates:
        app.status = "action_required"
        app.checkpoint_stage = "parked_applicant_only_gate"
        app.blocker_category = "applicant_only_gate"
        upsert_action_required(
            session,
            item_key="global:applicant_contact_verification",
            category="applicant_credentials",
            title="Import verified applicant email & phone on Antigravity Account 2",
            description=(
                "Eligible job applications have QA-passed tailored CVs and cover letters staged and ready. "
                "To prevent fabricating contact details on employer ATS portals, provide your verified email "
                "and phone number in Professional Profile (encrypted locally in ~/.local/share/auto-apply-jobs/vault)."
            ),
            priority="critical",
        )
    else:
        app.status = "ready_to_submit"
        app.checkpoint_stage = "preflight_passed"
        app.blocker_category = None

    log_application_event(
        session,
        app,
        stage=app.checkpoint_stage,
        event_type="preflight_checked",
        summary=(
            "Preflight PASSED — ready for authorized submission."
            if passed
            else f"Preflight held: technical={technical_issues}, applicant_gates={missing_applicant_gates}"
        ),
        evidence=report,
    )
    session.flush()
    return report


def detect_official_confirmation(response_text: str, ats_type: str = "official_company_portal") -> tuple[bool, str | None]:
    """Detects verified ATS confirmation strings and extracts a reference ID if present."""
    lower = (response_text or "").lower()
    patterns = ATS_TEMPLATES.get(ats_type, ATS_TEMPLATES["official_company_portal"])["confirmation_patterns"]
    matched = any(p in lower for p in patterns)
    if not matched:
        return False, None
    import re
    m = re.search(
        r"(?i)(?:confirmation|reference|application)\s*(?:id|number|code|#)\s*[:#-]?\s*([A-Z0-9][A-Z0-9-]{4,31})",
        response_text,
    )
    if not m:
        m = re.search(r"(?i)(?:ref|id|#)\s*[:#-]?\s*([A-Z]{2,6}-\d{3,12})", response_text)
    ref_id = m.group(1) if m else f"CONF-{hashlib.sha256(response_text.encode('utf-8')).hexdigest()[:10].upper()}"
    return True, ref_id


def execute_loopback_ats_submission(
    session: Session,
    app: Application,
    response_body: str,
    http_status: int = 200,
) -> dict[str, Any]:
    """Checkpointed submission & reconciliation path strictly for verified loopback test fixtures.

    Marks `is_live_submission=False` so fixture verification NEVER inflates live production KPIs.
    """
    if app.status == "submitted" and app.official_confirmation_id:
        return {"status": "duplicate_prevented", "confirmation_id": app.official_confirmation_id}

    # Checkpoint BEFORE submit
    app.status = "applying"
    app.checkpoint_stage = "pre_submit_checkpoint"
    app.checkpoint_data_json = {
        "cv_document_id": app.cv_document_id,
        "cover_letter_document_id": app.cover_letter_document_id,
        "checkpointed_at": datetime.now(timezone.utc).isoformat(),
    }
    log_application_event(session, app, "pre_submit_checkpoint", "checkpoint_saved", "Saved pre-submit checkpoint.")

    if http_status >= 400:
        app.status = "awaiting_confirmation"
        app.checkpoint_stage = "uncertain_outcome_reconcile"
        log_application_event(session, app, "uncertain_outcome_reconcile", "reconciliation_needed", f"HTTP {http_status} during submit.")
        return {"status": "awaiting_confirmation", "confirmation_id": None}

    confirmed, ref_id = detect_official_confirmation(response_body, app.opportunity.ats_type)
    if confirmed and ref_id:
        app.status = "submitted"
        app.is_live_submission = False  # Fixture verification only
        app.official_confirmation_id = ref_id
        app.applied_at = datetime.now(timezone.utc)
        app.checkpoint_stage = "confirmed_receipt"
        app.confirmation_evidence_json = {
            "confirmation_id": ref_id,
            "http_status": http_status,
            "mode": "loopback_fixture_verified",
            "excerpt": response_body[:300],
        }
        log_application_event(
            session,
            app,
            "confirmed_receipt",
            "submission_confirmed",
            f"Fixture ATS receipt reconciled: {ref_id}",
            evidence=app.confirmation_evidence_json,
        )
        return {"status": "submitted_fixture", "confirmation_id": ref_id}

    app.status = "awaiting_confirmation"
    app.checkpoint_stage = "awaiting_receipt_reconciliation"
    return {"status": "awaiting_confirmation", "confirmation_id": None}
