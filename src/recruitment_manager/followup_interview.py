"""Follow-up Scheduler, Document Request Guard, Interview Coordinator, and Global Recruitment Accounts Registry."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any

from sqlalchemy.orm import Session

from recruitment_manager.models import Application, RecruiterMessage

# Ordinary authorized recruitment documents vs sensitive documents requiring explicit approval
ORDINARY_AUTHORIZED_DOCS = {
    "cv", "resume", "cover_letter", "aws_certifications", "cybersecurity_certifications",
    "instructor_credentials", "academic_degree", "academic_transcript", "portfolio_links",
}
SENSITIVE_APPROVAL_REQUIRED_DOCS = {
    "passport", "national_id", "iqama", "visa_stamp", "banking_details",
    "medical_records", "background_check", "salary_slips", "tax_records",
}

GLOBAL_RECRUITMENT_PLATFORMS: list[dict[str, Any]] = [
    {"slug": "linkedin", "name": "LinkedIn Jobs & Profile", "region": "Global", "access_policy": "Authorized discovery & manual/supported profile editing (no prohibited mass-apply bots)", "expected_profile": "https://www.linkedin.com/in/your-profile/", "onboarding_status": "improvements_prepared"},
    {"slug": "indeed", "name": "Indeed (Global / KSA / DE / MY / SG / AU)", "region": "Global", "access_policy": "Permitted discovery & official employer redirect; account login via secure browser session", "onboarding_status": "audited"},
    {"slug": "jobstreet", "name": "JobStreet Malaysia & Singapore", "region": "Malaysia / Singapore", "access_policy": "Account onboarding & profile sync via authorized workstation session", "onboarding_status": "audited"},
    {"slug": "bayt", "name": "Bayt.com", "region": "Saudi Arabia / GCC", "access_policy": "Account onboarding & CV upload via authorized workstation session", "onboarding_status": "audited"},
    {"slug": "gulftalent", "name": "GulfTalent", "region": "Saudi Arabia / GCC", "access_policy": "Account onboarding & profile optimization via authorized session", "onboarding_status": "audited"},
    {"slug": "naukrigulf", "name": "Naukrigulf", "region": "Saudi Arabia / GCC", "access_policy": "Account onboarding & KSA/UAE recruiter visibility", "onboarding_status": "audited"},
    {"slug": "seek", "name": "SEEK Australia & New Zealand", "region": "Australia / NZ", "access_policy": "Account onboarding for Subclass 482 sponsorship roles", "onboarding_status": "audited"},
    {"slug": "stepstone", "name": "StepStone / EURES / Make it in Germany", "region": "Germany / Europe", "access_policy": "EU Blue Card & English-speaking Cloud Security discovery", "onboarding_status": "audited"},
    {"slug": "arbeitnow_remotive", "name": "Arbeitnow / Remotive / RemoteOK / Jobicy / Himalayas", "region": "Europe / Worldwide Remote", "access_policy": "Live public JSON APIs integrated in 5-minute worker", "onboarding_status": "connected_live_api"},
    {"slug": "official_ats_apis", "name": "Official Employer ATS APIs (Greenhouse, Ashby, Workable, SmartRecruiters, Lever)", "region": "Worldwide (44 live feeds)", "access_policy": "Direct official JSON APIs + Playwright form inspection", "onboarding_status": "connected_live_api"},
    {"slug": "gmail", "name": "Gmail (applicant@example.com)", "region": "Communication", "access_policy": "Session plugin active; standalone Desktop OAuth ready for 1-time consent", "onboarding_status": "session_plugin_active"},
    {"slug": "google_calendar", "name": "Google Calendar (Interview Coordination)", "region": "Scheduling", "access_policy": "Official Antigravity Google Calendar plugin (connected as calendar@example.com)", "onboarding_status": "connected_session_plugin"},
]


def _add_business_days(start: datetime, days: int) -> datetime:
    cur = start
    added = 0
    while added < days:
        cur += timedelta(days=1)
        if cur.weekday() < 5:
            added += 1
    return cur


def compute_followup_queue(session: Session) -> list[dict[str, Any]]:
    """Computes ethical follow-up schedule (5-7 business days first, 7-10 business days second; stops on definitive outcomes)."""
    now = datetime.now(timezone.utc)
    apps = (
        session.query(Application)
        .filter(Application.is_live_submission.is_(True))
        .order_by(Application.applied_at.desc())
        .all()
    )
    queue: list[dict[str, Any]] = []
    for a in apps:
        if a.status in ("rejected", "withdrawn", "offer", "interview"):
            continue
        applied_at = a.applied_at or a.created_at
        if applied_at.tzinfo is None:
            applied_at = applied_at.replace(tzinfo=timezone.utc)
        first_due = _add_business_days(applied_at, 6)
        second_due = _add_business_days(first_due, 8)
        ev = a.confirmation_evidence_json or {}
        followups_sent = int(ev.get("followups_sent", 0))
        if followups_sent >= 2:
            state = "completed_max_followups"
            next_due = None
        elif followups_sent == 0:
            state = "due_now" if now >= first_due else "scheduled"
            next_due = first_due.isoformat()
        else:
            state = "due_now" if now >= second_due else "scheduled"
            next_due = second_due.isoformat()

        queue.append({
            "application_id": a.id,
            "company": a.company.name if a.company else "Employer",
            "title": a.opportunity.title if a.opportunity else "",
            "channel": a.submission_channel,
            "recipient": ev.get("recipient"),
            "confirmation_id": a.official_confirmation_id,
            "applied_at": applied_at.isoformat(),
            "followups_sent": followups_sent,
            "followup_state": state,
            "next_followup_due_at": next_due,
        })
    return queue


def classify_document_request(requested_doc: str) -> dict[str, Any]:
    """Separates ordinary authorized recruitment docs from sensitive documents needing explicit approval."""
    norm = requested_doc.strip().lower().replace(" ", "_")
    if any(s in norm for s in SENSITIVE_APPROVAL_REQUIRED_DOCS):
        return {
            "requested": requested_doc,
            "authorization_tier": "explicit_applicant_approval_required",
            "auto_send_allowed": False,
            "reason": "Sensitive identity, immigration, banking, medical, or background-check document.",
        }
    return {
        "requested": requested_doc,
        "authorization_tier": "ordinary_authorized_recruitment_document",
        "auto_send_allowed": True,
        "reason": "Covered under standing V3 recruitment document authority after employer verification.",
    }


def list_interview_pipeline(session: Session) -> dict[str, Any]:
    """Returns detected interview/assessment messages and generates prep brief templates."""
    msgs = (
        session.query(RecruiterMessage)
        .filter(RecruiterMessage.classification.in_(["interview", "assessment", "offer"]))
        .order_by(RecruiterMessage.received_at.desc())
        .all()
    )
    items = [
        {
            "message_id": m.id,
            "application_id": m.application_id,
            "sender_email": m.sender_email,
            "subject": m.subject,
            "classification": m.classification,
            "received_at": m.received_at.isoformat() if m.received_at else None,
            "prep_focus": [
                "AWS Security Architecture (IAM, KMS, GuardDuty, EventBridge, Step Functions, Bedrock)",
                "CloudSec AI & AI Cloud Security Assistant deep-dive walkthrough",
                "Incident Response, Threat Modeling & NCA/GDPR/ISO 27001 controls",
                "AWS Technical Instruction impact (362 learners, 42 AWS certified)",
            ],
        }
        for m in msgs
    ]
    return {
        "upcoming_count": len(items),
        "calendar_plugin_status": "connected_antigravity_gcalendar_plugin (calendar@example.com)",
        "interviews": items,
    }
