"""SQLAlchemy 2.0 relational data model for Autonomous Recruitment Manager."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from sqlalchemy import (
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    JSON,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from recruitment_manager.db import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


EMPLOYEE_STATES = (
    "discovering",
    "verifying",
    "preparing",
    "reviewing",
    "correcting",
    "applying",
    "awaiting_confirmation",
    "monitoring",
    "recovering",
    "waiting_for_quota",
    "applicant_action_required",
)


class Company(Base):
    __tablename__ = "companies"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(200), unique=True, nullable=False, index=True)
    slug: Mapped[str] = mapped_column(String(200), unique=True, nullable=False, index=True)
    website: Mapped[str | None] = mapped_column(String(500))
    career_portal_url: Mapped[str | None] = mapped_column(String(500))
    ats_type: Mapped[str] = mapped_column(String(64), default="unknown")
    country: Mapped[str | None] = mapped_column(String(100))
    region: Mapped[str | None] = mapped_column(String(64))
    industry: Mapped[str | None] = mapped_column(String(128))
    legitimacy_status: Mapped[str] = mapped_column(String(32), default="verified")
    legitimacy_notes: Mapped[str | None] = mapped_column(Text)
    known_workflow_json: Mapped[dict[str, Any] | None] = mapped_column(JSON)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)

    opportunities: Mapped[list["Opportunity"]] = relationship(back_populates="company")
    accounts: Mapped[list["RecruitmentAccount"]] = relationship(back_populates="company")


class Opportunity(Base):
    __tablename__ = "opportunities"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    company_id: Mapped[int] = mapped_column(ForeignKey("companies.id"), nullable=False, index=True)
    dedup_fingerprint: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)
    external_requisition_id: Mapped[str | None] = mapped_column(String(128), index=True)
    title: Mapped[str] = mapped_column(String(300), nullable=False, index=True)
    job_category: Mapped[str] = mapped_column(String(100), default="Cloud & Cybersecurity", index=True)
    location: Mapped[str] = mapped_column(String(250), default="Remote")
    country: Mapped[str] = mapped_column(String(100), default="Remote", index=True)
    region: Mapped[str] = mapped_column(String(64), default="International", index=True)
    remote_type: Mapped[str] = mapped_column(String(32), default="remote")
    salary_text: Mapped[str | None] = mapped_column(String(150))
    salary_min: Mapped[int | None] = mapped_column(Integer)
    salary_max: Mapped[int | None] = mapped_column(Integer)
    salary_currency: Mapped[str | None] = mapped_column(String(16))
    visa_sponsorship: Mapped[str] = mapped_column(String(32), default="unknown")
    ats_type: Mapped[str] = mapped_column(String(64), default="unknown", index=True)
    official_apply_url: Mapped[str] = mapped_column(String(1000), nullable=False)
    source_url: Mapped[str] = mapped_column(String(1000), nullable=False)
    source_name: Mapped[str] = mapped_column(String(100), nullable=False)
    description_text: Mapped[str] = mapped_column(Text, default="")
    keywords_json: Mapped[list[str] | None] = mapped_column(JSON)
    posted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    deadline_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    freshness_status: Mapped[str] = mapped_column(String(32), default="active")
    eligibility_status: Mapped[str] = mapped_column(String(32), default="pending", index=True)
    eligibility_score: Mapped[float] = mapped_column(Float, default=0.0)
    ats_keyword_score: Mapped[float] = mapped_column(Float, default=0.0)
    eligibility_reasons_json: Mapped[dict[str, Any] | None] = mapped_column(JSON)
    cv_strategy: Mapped[str] = mapped_column(String(64), default="international_cloud_security")
    discovered_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    company: Mapped["Company"] = relationship(back_populates="opportunities")
    application: Mapped["Application | None"] = relationship(back_populates="opportunity", uselist=False)


class Application(Base):
    __tablename__ = "applications"
    __table_args__ = (UniqueConstraint("opportunity_id", name="uq_application_opportunity"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    opportunity_id: Mapped[int] = mapped_column(ForeignKey("opportunities.id"), nullable=False, index=True)
    company_id: Mapped[int] = mapped_column(ForeignKey("companies.id"), nullable=False, index=True)
    status: Mapped[str] = mapped_column(String(48), default="preparing", index=True)
    submission_channel: Mapped[str] = mapped_column(String(64), default="official_ats_portal")
    is_live_submission: Mapped[bool] = mapped_column(Boolean, default=False)
    official_confirmation_id: Mapped[str | None] = mapped_column(String(200))
    confirmation_evidence_json: Mapped[dict[str, Any] | None] = mapped_column(JSON)
    cv_document_id: Mapped[int | None] = mapped_column(ForeignKey("documents.id"))
    cover_letter_document_id: Mapped[int | None] = mapped_column(ForeignKey("documents.id"))
    checkpoint_stage: Mapped[str] = mapped_column(String(64), default="initialized")
    checkpoint_data_json: Mapped[dict[str, Any] | None] = mapped_column(JSON)
    preflight_passed: Mapped[bool] = mapped_column(Boolean, default=False)
    preflight_report_json: Mapped[dict[str, Any] | None] = mapped_column(JSON)
    retry_count: Mapped[int] = mapped_column(Integer, default=0)
    blocker_category: Mapped[str | None] = mapped_column(String(64))
    last_error: Mapped[str | None] = mapped_column(Text)
    applied_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)

    opportunity: Mapped["Opportunity"] = relationship(back_populates="application")
    company: Mapped["Company"] = relationship()
    events: Mapped[list["ApplicationEvent"]] = relationship(back_populates="application", cascade="all, delete-orphan")


class ApplicationEvent(Base):
    __tablename__ = "application_events"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    application_id: Mapped[int] = mapped_column(ForeignKey("applications.id"), nullable=False, index=True)
    stage: Mapped[str] = mapped_column(String(64), nullable=False)
    event_type: Mapped[str] = mapped_column(String(64), nullable=False)
    summary: Mapped[str] = mapped_column(String(500), nullable=False)
    evidence_json: Mapped[dict[str, Any] | None] = mapped_column(JSON)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    application: Mapped["Application"] = relationship(back_populates="events")


class RecruitmentAccount(Base):
    """Stores portal account metadata only. Secrets live strictly in encrypted vault."""

    __tablename__ = "recruitment_accounts"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    company_id: Mapped[int | None] = mapped_column(ForeignKey("companies.id"), index=True)
    portal_name: Mapped[str] = mapped_column(String(200), nullable=False)
    portal_domain: Mapped[str] = mapped_column(String(255), nullable=False, index=True)
    ats_type: Mapped[str] = mapped_column(String(64), default="unknown")
    account_email_masked: Mapped[str] = mapped_column(String(128), default="pending_applicant_email")
    vault_credential_ref: Mapped[str | None] = mapped_column(String(128))
    session_health: Mapped[str] = mapped_column(String(32), default="unregistered")
    associated_applications_count: Mapped[int] = mapped_column(Integer, default=0)
    last_verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    company: Mapped["Company | None"] = relationship(back_populates="accounts")


class DocumentRecord(Base):
    __tablename__ = "documents"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    opportunity_id: Mapped[int | None] = mapped_column(ForeignKey("opportunities.id"), index=True)
    doc_type: Mapped[str] = mapped_column(String(48), nullable=False, index=True)  # cv, cover_letter, package
    title: Mapped[str] = mapped_column(String(300), nullable=False)
    version: Mapped[int] = mapped_column(Integer, default=1)
    country_strategy: Mapped[str] = mapped_column(String(64), default="international_cloud_security")
    role_track: Mapped[str] = mapped_column(String(128), default="Cloud & Cybersecurity Engineer")
    filename: Mapped[str] = mapped_column(String(300), nullable=False)
    file_path: Mapped[str] = mapped_column(String(1000), nullable=False)
    sha256: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    page_count: Mapped[int] = mapped_column(Integer, default=1)
    byte_size: Mapped[int] = mapped_column(Integer, default=0)
    qa_score: Mapped[float] = mapped_column(Float, default=0.0)
    qa_passed: Mapped[bool] = mapped_column(Boolean, default=False)
    qa_report_json: Mapped[dict[str, Any] | None] = mapped_column(JSON)
    submitted_with_application_id: Mapped[int | None] = mapped_column(Integer)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class RecruiterMessage(Base):
    __tablename__ = "recruiter_messages"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    gmail_message_id: Mapped[str] = mapped_column(String(128), unique=True, nullable=False, index=True)
    thread_id: Mapped[str | None] = mapped_column(String(128), index=True)
    application_id: Mapped[int | None] = mapped_column(ForeignKey("applications.id"), index=True)
    company_id: Mapped[int | None] = mapped_column(ForeignKey("companies.id"), index=True)
    sender_email: Mapped[str] = mapped_column(String(255), nullable=False)
    subject: Mapped[str] = mapped_column(String(500), nullable=False)
    snippet: Mapped[str] = mapped_column(Text, default="")
    classification: Mapped[str] = mapped_column(String(48), default="other", index=True)
    follow_up_status: Mapped[str] = mapped_column(String(48), default="none")
    action_needed: Mapped[bool] = mapped_column(Boolean, default=False)
    received_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class EmployeeState(Base):
    __tablename__ = "employee_state"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, default=1)
    employee_name: Mapped[str] = mapped_column(String(128), default="Recruitment Manager")
    status: Mapped[str] = mapped_column(String(48), default="discovering")
    current_task: Mapped[str] = mapped_column(String(300), default="Initializing autonomous employee")
    current_employer: Mapped[str | None] = mapped_column(String(200))
    current_job_title: Mapped[str | None] = mapped_column(String(300))
    current_stage: Mapped[str | None] = mapped_column(String(64))
    last_successful_action: Mapped[str | None] = mapped_column(String(400))
    last_successful_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_verified_submission: Mapped[str | None] = mapped_column(String(400))
    last_verified_submission_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    daily_target: Mapped[int] = mapped_column(Integer, default=5)
    current_blocker: Mapped[str | None] = mapped_column(String(400))
    next_scheduled_action: Mapped[str | None] = mapped_column(String(300))
    next_scheduled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_heartbeat_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    worker_pid: Mapped[int | None] = mapped_column(Integer)
    timer_active: Mapped[bool] = mapped_column(Boolean, default=False)
    productive_work_active: Mapped[bool] = mapped_column(Boolean, default=False)
    ai_quota_status: Mapped[str] = mapped_column(String(64), default="available_account_2")
    ai_quota_remaining_pct: Mapped[int] = mapped_column(Integer, default=100)
    background_healthy: Mapped[bool] = mapped_column(Boolean, default=True)
    paused: Mapped[bool] = mapped_column(Boolean, default=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)


class EmployeeTask(Base):
    __tablename__ = "employee_tasks"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    task_type: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    title: Mapped[str] = mapped_column(String(300), nullable=False)
    priority: Mapped[int] = mapped_column(Integer, default=50, index=True)
    status: Mapped[str] = mapped_column(String(32), default="queued", index=True)
    opportunity_id: Mapped[int | None] = mapped_column(ForeignKey("opportunities.id"))
    application_id: Mapped[int | None] = mapped_column(ForeignKey("applications.id"))
    payload_json: Mapped[dict[str, Any] | None] = mapped_column(JSON)
    result_json: Mapped[dict[str, Any] | None] = mapped_column(JSON)
    retry_count: Mapped[int] = mapped_column(Integer, default=0)
    max_retries: Mapped[int] = mapped_column(Integer, default=3)
    error_category: Mapped[str | None] = mapped_column(String(64))
    last_error: Mapped[str | None] = mapped_column(Text)
    scheduled_for: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    leased_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class EmployeeActivityLog(Base):
    __tablename__ = "employee_activity_log"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    state: Mapped[str] = mapped_column(String(48), nullable=False)
    action: Mapped[str] = mapped_column(String(400), nullable=False)
    employer: Mapped[str | None] = mapped_column(String(200))
    job_title: Mapped[str | None] = mapped_column(String(300))
    outcome: Mapped[str] = mapped_column(String(32), default="success")
    productive_work: Mapped[bool] = mapped_column(Boolean, default=True)
    evidence_json: Mapped[dict[str, Any] | None] = mapped_column(JSON)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)


class AtsMapping(Base):
    __tablename__ = "ats_mappings"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    ats_type: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    portal_domain: Mapped[str] = mapped_column(String(255), nullable=False, unique=True)
    permitted_route_verified: Mapped[bool] = mapped_column(Boolean, default=False)
    field_mappings_json: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    document_requirements_json: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    confirmation_patterns_json: Mapped[list[str]] = mapped_column(JSON, default=list)
    verified_runs: Mapped[int] = mapped_column(Integer, default=0)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)


class RecoveryKnowledge(Base):
    __tablename__ = "recovery_knowledge"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    error_signature: Mapped[str] = mapped_column(String(200), unique=True, nullable=False)
    error_category: Mapped[str] = mapped_column(String(64), nullable=False)
    resolution_strategy: Mapped[str] = mapped_column(Text, nullable=False)
    success_count: Mapped[int] = mapped_column(Integer, default=0)
    failure_count: Mapped[int] = mapped_column(Integer, default=0)
    last_used_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class ActionRequiredItem(Base):
    """Strictly genuine applicant-only actions (never routine QA/retries/maintenance)."""

    __tablename__ = "action_required_items"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    item_key: Mapped[str] = mapped_column(String(128), unique=True, nullable=False)
    category: Mapped[str] = mapped_column(String(64), nullable=False)  # applicant_credentials, oauth_consent, portal_challenge, submission_authorization
    title: Mapped[str] = mapped_column(String(300), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    company_name: Mapped[str | None] = mapped_column(String(200))
    opportunity_id: Mapped[int | None] = mapped_column(ForeignKey("opportunities.id"))
    application_id: Mapped[int | None] = mapped_column(ForeignKey("applications.id"))
    priority: Mapped[str] = mapped_column(String(16), default="high")
    resolved: Mapped[bool] = mapped_column(Boolean, default=False, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class SystemHealthSnapshot(Base):
    __tablename__ = "system_health_snapshots"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    worker_status: Mapped[str] = mapped_column(String(32), default="healthy")
    timer_status: Mapped[str] = mapped_column(String(32), default="pending")
    database_status: Mapped[str] = mapped_column(String(32), default="healthy")
    browser_status: Mapped[str] = mapped_column(String(64), default="antigravity_cdp_ready")
    gmail_status: Mapped[str] = mapped_column(String(64), default="oauth_not_configured")
    ai_quota_status: Mapped[str] = mapped_column(String(64), default="account_2_active")
    backup_status: Mapped[str] = mapped_column(String(64), default="local_vault_ready")
    ram_used_mb: Mapped[float] = mapped_column(Float, default=0.0)
    ram_total_mb: Mapped[float] = mapped_column(Float, default=0.0)
    cpu_pct: Mapped[float] = mapped_column(Float, default=0.0)
    disk_free_gb: Mapped[float] = mapped_column(Float, default=0.0)
    recovery_events_24h: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)


class RecruitmentMemory(Base):
    """Persistent structured memory across routes, employer requirements, outcomes, blockers, and recovery."""

    __tablename__ = "recruitment_memory"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    memory_key: Mapped[str] = mapped_column(String(220), unique=True, index=True)
    category: Mapped[str] = mapped_column(String(48), index=True)
    # Categories: successful_route, employer_requirement, application_outcome, verified_qualification,
    # cv_variant_effectiveness, recruiter_response, interview_invitation, rejection_learning,
    # recovery_solution, sponsorship_evidence, encountered_blocker
    subject: Mapped[str] = mapped_column(String(240), index=True)
    summary: Mapped[str] = mapped_column(Text)
    evidence_json: Mapped[dict[str, Any] | None] = mapped_column(JSON)
    confidence: Mapped[float] = mapped_column(Float, default=1.0)
    times_observed: Mapped[int] = mapped_column(Integer, default=1)
    active: Mapped[bool] = mapped_column(Boolean, default=True, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)
