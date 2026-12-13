"""Permanent structured Recruitment Memory for continuous autonomous decision improvement."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from sqlalchemy.orm import Session

from recruitment_manager.models import RecruitmentMemory

MEMORY_CATEGORIES = (
    "successful_route",
    "employer_requirement",
    "application_outcome",
    "verified_qualification",
    "cv_variant_effectiveness",
    "recruiter_response",
    "interview_invitation",
    "rejection_learning",
    "recovery_solution",
    "sponsorship_evidence",
    "encountered_blocker",
)

VERIFIED_INITIAL_MEMORIES: list[dict[str, Any]] = [
    {
        "memory_key": "route:direct_email_gmail_api",
        "category": "successful_route",
        "subject": "Official Direct-Email Applications via Gmail API",
        "summary": "Verified zero-CAPTCHA live submission channel with exact Gmail Sent Message ID receipts across 7 live employers (Evenstamp, ThreatMark, Springshare, Albert, CVector, Balerion AI, Lucia). Pace >= 25s between sends to avoid 1-minute Gmail burst quota.",
        "evidence": {"verified_live_count": 7, "recommended_pacing_seconds": 25},
    },
    {
        "memory_key": "outcome:retrospective_2026_12_03_batch",
        "category": "application_outcome",
        "subject": "Relevance Audit of First 7 Live Applications (2026-12-03)",
        "summary": "Core Cloud/Security fits: Evenstamp (94/100) and ThreatMark (96/100). Secondary AI/Backend fits: Springshare (78/100), Balerion AI (76/100), CVector (74/100), Albert New Grad (72/100). Stretch learning: Lucia MLOps (68/100) required PyTorch/Ray/GCP rather than AWS Security — enforce stricter core-role prioritization going forward.",
        "evidence": {
            "core_roles": ["Evenstamp", "ThreatMark"],
            "secondary_roles": ["Springshare", "Balerion AI", "CVector", "Albert"],
            "stretch_learning": ["Lucia (PyTorch/Ray/GCP outside verified AWS Security core)"],
        },
    },
    {
        "memory_key": "qual:verified_core_profile_v1",
        "category": "verified_qualification",
        "subject": "Verified Applicant Core Qualifications (Zero Fabrication)",
        "summary": "MSc CS UPM (2026-09-10, CGPA 3.269/4.000, Thesis A); BSc CS UNITEN (2024-02-27, CGPA 3.13/4.00, Dean's List); 6 active AWS certs (Security Specialty, Solutions Architect Assoc, Developer Assoc, AI Practitioner, AI Business Strategist, Cloud Practitioner) + CompTIA Security+ ce + CEH + 2x AWS Academy Educator/Instructor accreditations; 362 learners trained across Cohort 1 & 2 (42 certified); GitHub flagship repos project-security (CloudSec AI) & ai-cloud-security-assistant.",
        "evidence": {"active_aws_certs": 6, "total_certs": 8, "learners_trained": 362},
    },
    {
        "memory_key": "cv:regional_variants_active",
        "category": "cv_variant_effectiveness",
        "subject": "Country-Specific CV Strategies",
        "summary": "Three verified ATS A4 strategies active: saudi_arabia_gcc (bilingual Arabic/English + NCA ECC/CCC + SAMA + AWS Security Specialty), germany_europe (MSc Blue Card + GDPR/ISO 27001/NIS2 + Terraform/Python rigor), international_remote (GuardDuty/EventBridge/Bedrock + async delivery).",
        "evidence": {"strategies": ["saudi_arabia_gcc", "germany_europe", "international_remote"]},
    },
    {
        "memory_key": "sponsorship:saudi_saudization_filter",
        "category": "sponsorship_evidence",
        "subject": "Saudi Arabia Nationality Restrictions vs Open Expats Roles",
        "summary": "Lucidya and Lean Technologies explicitly label Saudization-restricted vacancies ('Saudi Only', 'Saudi National', 'Tamheer'). Automatically classify these as ineligible_nationality_restriction while keeping open Riyadh/GCC roles (Foodics, Salla, Tamara, Devoteam, Lucidya open tracks) eligible with sponsorship tracking.",
        "evidence": {"observed_employers": ["Lucidya", "Lean Technologies", "Tamara", "Foodics", "Salla"]},
    },
    {
        "memory_key": "blocker:ats_captcha_and_antibot_gates",
        "category": "encountered_blocker",
        "subject": "Verified Hosted ATS CAPTCHA & Human-Only Gates (Never Bypassed)",
        "summary": "Observed live gates on IP 103.95.32.6: Supabase Ashby (reCAPTCHA), Quantum-Systems Recruitee (hCaptcha), Foodics/Salla Workable (CAPTCHA), SmartRecruiters OneClick (IP bot restriction), Canonical (human-only AI authorship declaration), Fluence International (LLM disclosure & take-home gate), CyberAtlas (Finder anti-bot check). Park or skip cleanly; offer verified workstation handoff for CAPTCHA-gated portals.",
        "evidence": {
            "captcha_portals": ["apply.workable.com", "jobs.ashbyhq.com", "career.quantum-systems.com"],
            "human_only_declarations": ["canonical.com", "fluencetraining.com", "cyberatlas.ai"],
        },
    },
    {
        "memory_key": "recovery:host_network_and_browser_constraints",
        "category": "recovery_solution",
        "subject": "Ubuntu Container Network, Browser & SQLite Recovery Solutions",
        "summary": "1) Monkeypatch socket.getaddrinfo to IPv4 to prevent IPv6 connect stalls. 2) Run Playwright chromium_headless_shell with --single-process --no-zygote + user-space extracted libs + FONTCONFIG_FILE + fcntl browser.lock due to pids.max=126. 3) Wrap SQLite Opportunity inserts in session.begin_nested() SAVEPOINT so duplicate IntegrityError never poisons batch sessions. 4) Pace Gmail sends >= 25s apart.",
        "evidence": {"pids_max": 126, "ipv4_forced": True, "savepoint_dedup": True},
    },
    {
        "memory_key": "employer:threatmark_stack",
        "category": "employer_requirement",
        "subject": "ThreatMark DevSecOps / AWS Infrastructure Requirements",
        "summary": "Requires Python, AWS, Terraform IaC, PostgreSQL, Redis, and cybersecurity mindset; remote worldwide or Brno; explicit subject line 'HN Who's Hiring' to career@threatmark.com.",
        "evidence": {"recipient": "career@threatmark.com", "remote": "worldwide"},
    },
]


def record_memory(
    session: Session,
    memory_key: str,
    category: str,
    subject: str,
    summary: str,
    evidence: dict[str, Any] | None = None,
    confidence: float = 1.0,
) -> RecruitmentMemory:
    """Upserts a structured evidence-backed memory record without inventing outcomes."""
    rec = session.query(RecruitmentMemory).filter_by(memory_key=memory_key).first()
    if rec:
        rec.category = category
        rec.subject = subject[:235]
        rec.summary = summary
        if evidence is not None:
            rec.evidence_json = evidence
        rec.confidence = confidence
        rec.times_observed = (rec.times_observed or 1) + 1
        rec.updated_at = datetime.now(timezone.utc)
    else:
        rec = RecruitmentMemory(
            memory_key=memory_key[:215],
            category=category,
            subject=subject[:235],
            summary=summary,
            evidence_json=evidence,
            confidence=confidence,
            times_observed=1,
            active=True,
        )
        session.add(rec)
    session.flush()
    return rec


def seed_verified_recruitment_memory(session: Session) -> int:
    """Seeds verified evidence-backed recruitment memory entries idempotently."""
    added = 0
    for item in VERIFIED_INITIAL_MEMORIES:
        exists = session.query(RecruitmentMemory).filter_by(memory_key=item["memory_key"]).first()
        if not exists:
            record_memory(
                session,
                memory_key=item["memory_key"],
                category=item["category"],
                subject=item["subject"],
                summary=item["summary"],
                evidence=item.get("evidence"),
            )
            added += 1
    return added


def get_memory_summary(session: Session) -> dict[str, Any]:
    rows = (
        session.query(RecruitmentMemory)
        .filter_by(active=True)
        .order_by(RecruitmentMemory.updated_at.desc())
        .all()
    )
    by_cat: dict[str, int] = {}
    for r in rows:
        by_cat[r.category] = by_cat.get(r.category, 0) + 1
    return {
        "total_records": len(rows),
        "by_category": by_cat,
        "records": [
            {
                "id": r.id,
                "memory_key": r.memory_key,
                "category": r.category,
                "subject": r.subject,
                "summary": r.summary,
                "evidence": r.evidence_json,
                "confidence": r.confidence,
                "times_observed": r.times_observed,
                "updated_at": r.updated_at.isoformat() if r.updated_at else None,
            }
            for r in rows
        ],
    }
