"""Self-healing failure classification and persistent recovery knowledge memory."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from sqlalchemy.orm import Session

from recruitment_manager.models import RecoveryKnowledge

CLASSIFICATION_RULES: list[tuple[tuple[str, ...], str, str]] = [
    (
        ("captcha", "turnstile", "hcaptcha", "recaptcha", "cloudflare challenge", "verify you are human"),
        "applicant_only_gate",
        "Never bypass anti-bot challenge. Escalate to Action Required and move immediately to next eligible job.",
    ),
    (
        ("mfa", "2fa", "verification code", "email verification", "consent required", "missing_applicant_contact", "oauth_not_configured"),
        "applicant_only_gate",
        "Escalate genuine applicant-only identity/consent requirement to Action Required without blocking other vacancies.",
    ),
    (
        ("429", "rate limit", "quota", "too many requests"),
        "quota_limit",
        "Enter bounded backoff / waiting_for_quota state and reschedule task with exponential delay.",
    ),
    (
        ("timeout", "timed out", "connection reset", "temporary failure", "502", "503", "504", "network"),
        "technical_transient",
        "Apply IPv4 preference and bounded exponential retry via tenacity (max 3 attempts).",
    ),
    (
        ("session expired", "401", "unauthorized", "login required"),
        "session_expired",
        "Mark recruitment account session expired, clear stale storage state, and re-authenticate via permitted workflow.",
    ),
    (
        ("selector", "element not found", "detached", "strict mode violation"),
        "selector_drift",
        "Re-inspect ATS form via semantic aria-label/label associations and update reusable ats_mappings.",
    ),
    (
        ("pdf", "invalid_media", "truncated_png", "exceeds_5mb", "orphaned_trailing_page"),
        "technical_document",
        "Trigger automatic compact PDF regeneration and atomic PyMuPDF/media_guard verification.",
    ),
]


def classify_failure(error_text: str) -> tuple[str, str, str]:
    """Returns (error_signature, error_category, recommended_strategy)."""
    lower = (error_text or "").lower()
    for tokens, category, strategy in CLASSIFICATION_RULES:
        for tok in tokens:
            if tok in lower:
                sig = f"{category}:{tok.replace(' ', '_')}"
                return sig, category, strategy
    return "technical_unknown:unclassified", "technical_transient", "Inspect error log, retry once with clean state, or isolate job."


def record_recovery_outcome(
    session: Session,
    error_text: str,
    succeeded: bool,
    custom_strategy: str | None = None,
) -> RecoveryKnowledge:
    sig, category, default_strategy = classify_failure(error_text)
    rec = session.query(RecoveryKnowledge).filter_by(error_signature=sig).first()
    if not rec:
        rec = RecoveryKnowledge(
            error_signature=sig,
            error_category=category,
            resolution_strategy=custom_strategy or default_strategy,
            success_count=1 if succeeded else 0,
            failure_count=0 if succeeded else 1,
            last_used_at=datetime.now(timezone.utc),
        )
        session.add(rec)
    else:
        if custom_strategy:
            rec.resolution_strategy = custom_strategy
        if succeeded:
            rec.success_count += 1
        else:
            rec.failure_count += 1
        rec.last_used_at = datetime.now(timezone.utc)
    session.flush()
    return rec


def lookup_recovery_strategy(session: Session, error_text: str) -> dict[str, Any]:
    sig, category, default_strategy = classify_failure(error_text)
    existing = session.query(RecoveryKnowledge).filter_by(error_signature=sig).first()
    return {
        "error_signature": sig,
        "error_category": category,
        "resolution_strategy": existing.resolution_strategy if existing else default_strategy,
        "historical_successes": existing.success_count if existing else 0,
    }


def record_quota_cooldown(service: str, reset_in_seconds: int, reason: str) -> dict[str, Any]:
    """Records provider-reported quota/429/503 reset window so workers do not hammer exhausted quotas."""
    import json
    from datetime import timedelta
    from recruitment_manager.config import settings

    now = datetime.now(timezone.utc)
    resume_at = now + timedelta(seconds=max(30, min(reset_in_seconds, 21600)))
    path = settings.state_dir / "quota_cooldown.json"
    data = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    data[service] = {
        "service": service,
        "reason": reason[:240],
        "recorded_at": now.isoformat(),
        "resume_at": resume_at.isoformat(),
        "reset_in_seconds": reset_in_seconds,
    }
    path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
    return data[service]


def get_quota_cooldown_status(service: str) -> dict[str, Any]:
    """Checks whether a service is currently in provider-reported cooldown before retrying."""
    import json
    from recruitment_manager.config import settings

    path = settings.state_dir / "quota_cooldown.json"
    if not path.exists():
        return {"cooling_down": False, "service": service}
    data = json.loads(path.read_text(encoding="utf-8"))
    entry = data.get(service)
    if not entry:
        return {"cooling_down": False, "service": service}
    resume_at = datetime.fromisoformat(entry["resume_at"])
    now = datetime.now(timezone.utc)
    if now < resume_at:
        return {
            "cooling_down": True,
            "service": service,
            "seconds_remaining": int((resume_at - now).total_seconds()),
            "resume_at": entry["resume_at"],
            "reason": entry.get("reason"),
        }
    return {"cooling_down": False, "service": service, "last_reset_at": entry["resume_at"]}
