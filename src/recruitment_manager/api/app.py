"""FastAPI backend for the Commercial SaaS Recruitment Management Dashboard."""

from __future__ import annotations

from collections import Counter
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from fastapi import FastAPI, File, HTTPException, Query, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from sqlalchemy import func

from recruitment_manager.config import settings
from recruitment_manager.cv_library import CANONICAL_CV_VARIANTS, import_cv_collection, load_cv_intelligence_library
from recruitment_manager.db import Base, engine, get_session
from recruitment_manager.followup_interview import (
    GLOBAL_RECRUITMENT_PLATFORMS,
    compute_followup_queue,
    list_interview_pipeline,
)
from recruitment_manager.gmail_client import build_daily_executive_digest, check_gmail_oauth_status
from recruitment_manager.memory import get_memory_summary, record_memory
from recruitment_manager.salary_intel import get_salary_guidance, list_all_salary_benchmarks
from recruitment_manager.vault import get_vault
from recruitment_manager.models import (
    ActionRequiredItem,
    Application,
    ApplicationEvent,
    AtsMapping,
    Company,
    DocumentRecord,
    EmployeeActivityLog,
    EmployeeState,
    EmployeeTask,
    Opportunity,
    RecruiterMessage,
    RecruitmentAccount,
    RecoveryKnowledge,
    SystemHealthSnapshot,
)
from recruitment_manager.memory import get_memory_summary, record_memory
from recruitment_manager.profile import get_public_safe_profile, load_or_seed_profile, update_applicant_contact
from recruitment_manager.worker import ensure_employee_state, record_health_snapshot, run_worker_tick

app = FastAPI(
    title="Auto_apply_jobs — Recruitment Manager API",
    version="1.0.0",
    docs_url="/api/docs",
    openapi_url="/api/openapi.json",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://127.0.0.1:8780", "http://localhost:8780", "http://127.0.0.1:5173", "http://localhost:5173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


class ContactUpdatePayload(BaseModel):
    email: str | None = Field(default=None, pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
    phone: str | None = None
    location: str | None = None


class WorkerControlPayload(BaseModel):
    action: str  # pause, resume, tick


class ManualConfirmPayload(BaseModel):
    confirmation_id: str = Field(min_length=2, max_length=120)
    notes: str | None = Field(default=None, max_length=500)


class CvImportPayload(BaseModel):
    folder_path: str = Field(min_length=2, max_length=500)


class OnboardingPreferencesPayload(BaseModel):
    credly_url: str | None = None
    portfolio_url: str | None = None
    notice_period: str | None = None
    earliest_start_date: str | None = None
    interview_availability: str | None = None
    interview_timezone: str | None = "Asia/Kuala_Lumpur"
    salary_approvals_note: str | None = None
    relocation_notes: str | None = None


@app.on_event("startup")
def _startup() -> None:
    Base.metadata.create_all(bind=engine)


def _iso(dt: datetime | None) -> str | None:
    return dt.isoformat() if dt else None


@app.get("/api/health")
def api_health() -> dict[str, Any]:
    with get_session() as session:
        snap = session.query(SystemHealthSnapshot).order_by(SystemHealthSnapshot.created_at.desc()).first()
        if not snap:
            snap = record_health_snapshot(session)
        st = ensure_employee_state(session)
        recovery_rows = session.query(RecoveryKnowledge).order_by(RecoveryKnowledge.last_used_at.desc()).limit(15).all()
        return {
            "account_isolation": {
                "active_account": settings.antigravity_account,
                "host_identity": settings.host_identity,
                "zero_paid_external_apis": settings.zero_paid_external_apis,
                "database_backend": "postgresql" if settings.effective_database_url.startswith("postgres") else "sqlite_wal",
            },
            "snapshot": {
                "worker_status": snap.worker_status,
                "timer_status": snap.timer_status,
                "database_status": snap.database_status,
                "browser_status": snap.browser_status,
                "gmail_status": snap.gmail_status,
                "ai_quota_status": snap.ai_quota_status,
                "backup_status": snap.backup_status,
                "ram_used_mb": snap.ram_used_mb,
                "ram_total_mb": snap.ram_total_mb,
                "cpu_pct": snap.cpu_pct,
                "disk_free_gb": snap.disk_free_gb,
                "recovery_events_24h": snap.recovery_events_24h,
                "recorded_at": _iso(snap.created_at),
            },
            "employee_paused": st.paused,
            "recovery_knowledge": [
                {
                    "id": r.id,
                    "error_signature": r.error_signature,
                    "error_category": r.error_category,
                    "resolution_strategy": r.resolution_strategy,
                    "success_count": r.success_count,
                    "failure_count": r.failure_count,
                    "last_used_at": _iso(r.last_used_at),
                }
                for r in recovery_rows
            ],
        }


@app.get("/api/employee/live")
def api_employee_live() -> dict[str, Any]:
    """Real database-backed telemetry for the Autonomous Employee Widget."""
    with get_session() as session:
        st = ensure_employee_state(session)
        now = datetime.now(timezone.utc)
        today_start = now.replace(hour=0, minute=0, second=0, microsecond=0)

        live_today = (
            session.query(Application)
            .filter(Application.is_live_submission.is_(True), Application.applied_at >= today_start)
            .count()
        )
        ready_queue = (
            session.query(Opportunity)
            .outerjoin(Application, Application.opportunity_id == Opportunity.id)
            .filter(
                Opportunity.eligibility_status.in_(["eligible", "verified_eligible"]),
                Application.id.is_(None),
            )
            .count()
        )
        staged_ready = session.query(Application).filter_by(status="ready_to_submit").count()
        activities = (
            session.query(EmployeeActivityLog)
            .order_by(EmployeeActivityLog.created_at.desc())
            .limit(30)
            .all()
        )
        tasks = (
            session.query(EmployeeTask)
            .order_by(EmployeeTask.priority.desc(), EmployeeTask.created_at.desc())
            .limit(20)
            .all()
        )

        return {
            "employee_name": st.employee_name,
            "status": st.status,
            "current_task": st.current_task,
            "current_employer": st.current_employer,
            "current_job_title": st.current_job_title,
            "current_stage": st.current_stage,
            "last_successful_action": st.last_successful_action,
            "last_successful_at": _iso(st.last_successful_at),
            "last_verified_submission": st.last_verified_submission,
            "last_verified_submission_at": _iso(st.last_verified_submission_at),
            "todays_completed_applications": live_today,
            "staged_ready_applications": staged_ready,
            "daily_target": st.daily_target,
            "queue_size": ready_queue + staged_ready,
            "current_blocker": st.current_blocker,
            "next_scheduled_action": st.next_scheduled_action,
            "next_scheduled_at": _iso(st.next_scheduled_at),
            "last_heartbeat_at": _iso(st.last_heartbeat_at),
            "worker_pid": st.worker_pid,
            "timer_active": st.timer_active,
            "productive_work_active": st.productive_work_active,
            "ai_quota_status": st.ai_quota_status,
            "ai_quota_remaining_pct": st.ai_quota_remaining_pct,
            "background_healthy": st.background_healthy,
            "paused": st.paused,
            "activity_history": [
                {
                    "id": a.id,
                    "state": a.state,
                    "action": a.action,
                    "employer": a.employer,
                    "job_title": a.job_title,
                    "outcome": a.outcome,
                    "productive_work": a.productive_work,
                    "evidence": a.evidence_json,
                    "timestamp": _iso(a.created_at),
                }
                for a in activities
            ],
            "tasks": [
                {
                    "id": t.id,
                    "task_type": t.task_type,
                    "title": t.title,
                    "priority": t.priority,
                    "status": t.status,
                    "retry_count": t.retry_count,
                    "error_category": t.error_category,
                    "created_at": _iso(t.created_at),
                }
                for t in tasks
            ],
        }


@app.post("/api/employee/control")
def api_employee_control(payload: WorkerControlPayload) -> dict[str, Any]:
    if payload.action == "tick":
        return {"ok": True, "result": run_worker_tick(max_prepare=3, run_discovery=False)}
    with get_session() as session:
        st = ensure_employee_state(session)
        if payload.action == "pause":
            st.paused = True
            st.status = "monitoring"
            st.productive_work_active = False
        elif payload.action == "resume":
            st.paused = False
            st.status = "discovering"
        else:
            raise HTTPException(status_code=400, detail="Unsupported action")
        return {"ok": True, "paused": st.paused, "status": st.status}


@app.get("/api/overview")
def api_overview() -> dict[str, Any]:
    with get_session() as session:
        digest = build_daily_executive_digest(session)
        action_required_count = session.query(ActionRequiredItem).filter_by(resolved=False).count()
        total_companies = session.query(Company).count()
        saudi_employers_tracked = session.query(Company).filter(Company.country == "Saudi Arabia").count()
        total_docs = session.query(DocumentRecord).count()
        qa_passed_docs = session.query(DocumentRecord).filter_by(qa_passed=True).count()
        eligible_rows = (
            session.query(Opportunity)
            .filter(Opportunity.eligibility_status.in_(["eligible", "verified_eligible"]))
            .all()
        )
        verified_eligible_count = sum(
            1
            for o in eligible_rows
            if o.eligibility_status == "verified_eligible"
            or (o.eligibility_reasons_json or {}).get("operational_classification") == "verified_eligible"
        )
        sponsorship_unresolved_count = sum(
            1
            for o in eligible_rows
            if (o.eligibility_reasons_json or {}).get("operational_classification") == "sponsorship_unresolved"
        )
        top_priorities = (
            session.query(Opportunity)
            .filter(Opportunity.eligibility_status.in_(["eligible", "verified_eligible"]))
            .order_by(Opportunity.eligibility_score.desc())
            .limit(6)
            .all()
        )
        return {
            "kpis": {
                **digest,
                "action_required_count": action_required_count,
                "companies_tracked": total_companies,
                "saudi_employers_tracked": saudi_employers_tracked,
                "verified_eligible_count": verified_eligible_count,
                "sponsorship_unresolved_count": sponsorship_unresolved_count,
                "documents_generated": total_docs,
                "documents_qa_passed": qa_passed_docs,
            },
            "top_priorities": [
                {
                    "id": o.id,
                    "title": o.title,
                    "company": o.company.name if o.company else "",
                    "country": o.country,
                    "region": o.region,
                    "eligibility_score": o.eligibility_score,
                    "operational_classification": (o.eligibility_reasons_json or {}).get("operational_classification") or o.eligibility_status,
                    "ats_type": o.ats_type,
                    "visa_sponsorship": o.visa_sponsorship,
                    "official_apply_url": o.official_apply_url,
                    "application_status": o.application.status if o.application else "queued",
                }
                for o in top_priorities
            ],
        }


@app.get("/api/applications")
def api_applications(
    search: str = Query(default=""),
    status: str = Query(default=""),
    country: str = Query(default=""),
) -> list[dict[str, Any]]:
    with get_session() as session:
        q = session.query(Application).join(Opportunity).join(Company)
        if status:
            q = q.filter(Application.status == status)
        if country:
            q = q.filter(Opportunity.country == country)
        rows = q.order_by(Application.updated_at.desc()).all()
        out = []
        s_l = search.strip().lower()
        for a in rows:
            o = a.opportunity
            c = a.company
            if s_l and s_l not in f"{c.name} {o.title} {o.location} {a.status}".lower():
                continue
            out.append({
                "id": a.id,
                "opportunity_id": o.id,
                "company": c.name,
                "job_title": o.title,
                "location": o.location,
                "country": o.country,
                "region": o.region,
                "salary": o.salary_text or "Not disclosed",
                "sponsorship": o.visa_sponsorship,
                "submission_channel": a.submission_channel,
                "status": a.status,
                "is_live_submission": a.is_live_submission,
                "preflight_passed": a.preflight_passed,
                "official_confirmation_id": a.official_confirmation_id,
                "official_apply_url": o.official_apply_url,
                "cv_document_id": a.cv_document_id,
                "cover_letter_document_id": a.cover_letter_document_id,
                "blocker_category": a.blocker_category,
                "checkpoint_stage": a.checkpoint_stage,
                "evidence": a.confirmation_evidence_json or a.preflight_report_json,
                "events": [
                    {
                        "stage": e.stage,
                        "event_type": e.event_type,
                        "summary": e.summary,
                        "timestamp": _iso(e.created_at),
                    }
                    for e in a.events[-5:]
                ],
                "applied_at": _iso(a.applied_at),
                "updated_at": _iso(a.updated_at),
            })
        return out


@app.get("/api/opportunities")
def api_opportunities(
    eligibility: str = Query(default=""),
    region: str = Query(default=""),
    search: str = Query(default=""),
) -> list[dict[str, Any]]:
    with get_session() as session:
        q = session.query(Opportunity).join(Company)
        if eligibility:
            q = q.filter(Opportunity.eligibility_status == eligibility)
        if region:
            q = q.filter(Opportunity.region == region)
        rows = q.order_by(Opportunity.eligibility_score.desc(), Opportunity.discovered_at.desc()).limit(250).all()
        s_l = search.strip().lower()
        out = []
        for o in rows:
            c_name = o.company.name if o.company else ""
            if s_l and s_l not in f"{c_name} {o.title} {o.location} {o.country} {o.job_category}".lower():
                continue
            out.append({
                "id": o.id,
                "company": c_name,
                "title": o.title,
                "job_category": o.job_category,
                "location": o.location,
                "country": o.country,
                "region": o.region,
                "remote_type": o.remote_type,
                "salary_text": o.salary_text or "Not disclosed",
                "visa_sponsorship": o.visa_sponsorship,
                "ats_type": o.ats_type,
                "official_apply_url": o.official_apply_url,
                "source_name": o.source_name,
                "freshness_status": o.freshness_status,
                "eligibility_status": o.eligibility_status,
                "eligibility_score": o.eligibility_score,
                "ats_keyword_score": o.ats_keyword_score,
                "cv_strategy": o.cv_strategy,
                "matched_keywords": (o.eligibility_reasons_json or {}).get("matched_keywords", []),
                "missing_keywords": (o.eligibility_reasons_json or {}).get("missing_keywords", []),
                "has_application": o.application is not None,
                "discovered_at": _iso(o.discovered_at),
            })
        return out


@app.get("/api/companies")
def api_companies() -> list[dict[str, Any]]:
    with get_session() as session:
        companies = session.query(Company).order_by(Company.name.asc()).all()
        out = []
        for c in companies:
            app_count = session.query(Application).filter_by(company_id=c.id).count()
            out.append({
                "id": c.id,
                "name": c.name,
                "slug": c.slug,
                "career_portal_url": c.career_portal_url,
                "ats_type": c.ats_type,
                "country": c.country,
                "region": c.region,
                "industry": c.industry,
                "legitimacy_status": c.legitimacy_status,
                "opportunities_count": len(c.opportunities),
                "applications_count": app_count,
                "updated_at": _iso(c.updated_at),
            })
        return out


@app.get("/api/accounts")
def api_accounts() -> dict[str, Any]:
    """Never exposes passwords — returns only metadata & session health."""
    with get_session() as session:
        accounts = session.query(RecruitmentAccount).order_by(RecruitmentAccount.created_at.desc()).all()
        ats_maps = session.query(AtsMapping).order_by(AtsMapping.ats_type.asc()).all()
        return {
            "accounts": [
                {
                    "id": a.id,
                    "portal_name": a.portal_name,
                    "portal_domain": a.portal_domain,
                    "ats_type": a.ats_type,
                    "account_email_masked": a.account_email_masked,
                    "session_health": a.session_health,
                    "associated_applications_count": a.associated_applications_count,
                    "created_at": _iso(a.created_at),
                    "last_verified_at": _iso(a.last_verified_at),
                }
                for a in accounts
            ],
            "supported_ats_workflows": [
                {
                    "ats_type": m.ats_type,
                    "portal_domain": m.portal_domain,
                    "permitted_route_verified": m.permitted_route_verified,
                    "verified_runs": m.verified_runs,
                    "capabilities": {
                        "public_discovery": m.ats_type in ("greenhouse", "lever", "ashby", "smartrecruiters", "official_company_portal"),
                        "form_inspection": True,
                        "account_registration": m.ats_type in ("workday", "sap_successfactors", "oracle_recruiting", "taleo", "smartrecruiters"),
                        "session_reuse": True,
                        "form_completion": m.ats_type in ("greenhouse", "lever", "ashby", "smartrecruiters", "teamtailor", "recruitee", "official_company_portal"),
                        "document_upload": m.ats_type in ("greenhouse", "lever", "ashby", "smartrecruiters", "teamtailor", "recruitee", "official_company_portal"),
                        "authorized_submission": m.permitted_route_verified,
                        "receipt_verification": True,
                    },
                }
                for m in ats_maps
            ],
        }


@app.get("/api/profile")
def api_profile() -> dict[str, Any]:
    return get_public_safe_profile()


@app.post("/api/profile/contact")
def api_update_contact(payload: ContactUpdatePayload) -> dict[str, Any]:
    updated = update_applicant_contact(
        email=str(payload.email) if payload.email else None,
        phone=payload.phone,
        location=payload.location,
    )
    if updated.get("contact", {}).get("email_verified") and updated.get("contact", {}).get("phone_verified"):
        with get_session() as session:
            item = session.query(ActionRequiredItem).filter_by(item_key="global:applicant_contact_verification").first()
            if item:
                item.resolved = True
                item.resolved_at = datetime.now(timezone.utc)
    return get_public_safe_profile()


@app.get("/api/documents")
def api_documents() -> list[dict[str, Any]]:
    with get_session() as session:
        docs = session.query(DocumentRecord).order_by(DocumentRecord.created_at.desc()).all()
        return [
            {
                "id": d.id,
                "opportunity_id": d.opportunity_id,
                "doc_type": d.doc_type,
                "title": d.title,
                "version": d.version,
                "country_strategy": d.country_strategy,
                "role_track": d.role_track,
                "filename": d.filename,
                "sha256": d.sha256,
                "page_count": d.page_count,
                "byte_size": d.byte_size,
                "qa_score": d.qa_score,
                "qa_passed": d.qa_passed,
                "qa_issues": (d.qa_report_json or {}).get("issues", []),
                "submitted_with_application_id": d.submitted_with_application_id,
                "download_url": f"/api/documents/{d.id}/download",
                "created_at": _iso(d.created_at),
            }
            for d in docs
        ]


@app.get("/api/documents/{doc_id}/download")
def api_download_document(doc_id: int) -> FileResponse:
    """Secure document access by integer ID only (prevents path traversal)."""
    with get_session() as session:
        doc = session.query(DocumentRecord).filter_by(id=doc_id).first()
        if not doc:
            raise HTTPException(status_code=404, detail="Document not found")
        path = Path(doc.file_path).resolve()
        docs_root = settings.documents_dir.resolve()
        if not str(path).startswith(str(docs_root)) or not path.exists():
            raise HTTPException(status_code=404, detail="Document file unavailable")
        return FileResponse(path=str(path), filename=doc.filename, media_type="application/pdf")


@app.get("/api/inbox")
def api_inbox() -> dict[str, Any]:
    with get_session() as session:
        msgs = session.query(RecruiterMessage).order_by(RecruiterMessage.received_at.desc()).limit(100).all()
        return {
            "gmail_oauth": check_gmail_oauth_status(),
            "messages": [
                {
                    "id": m.id,
                    "sender_email": m.sender_email,
                    "subject": m.subject,
                    "snippet": m.snippet,
                    "classification": m.classification,
                    "follow_up_status": m.follow_up_status,
                    "action_needed": m.action_needed,
                    "application_id": m.application_id,
                    "received_at": _iso(m.received_at),
                }
                for m in msgs
            ],
        }


@app.get("/api/action-required")
def api_action_required() -> list[dict[str, Any]]:
    """Strictly genuine applicant-only actions."""
    with get_session() as session:
        items = (
            session.query(ActionRequiredItem)
            .filter_by(resolved=False)
            .order_by(ActionRequiredItem.created_at.desc())
            .all()
        )
        return [
            {
                "id": i.id,
                "item_key": i.item_key,
                "category": i.category,
                "title": i.title,
                "description": i.description,
                "company_name": i.company_name,
                "opportunity_id": i.opportunity_id,
                "application_id": i.application_id,
                "priority": i.priority,
                "created_at": _iso(i.created_at),
            }
            for i in items
        ]


@app.get("/api/action-required/{item_id}/handoff")
def api_action_required_handoff(item_id: int) -> dict[str, Any]:
    """Verified Workstation Interactive Handoff bundle for applicant-only CAPTCHA / portal verification."""
    with get_session() as session:
        item = session.query(ActionRequiredItem).filter_by(id=item_id).first()
        if not item:
            raise HTTPException(status_code=404, detail="Action Required item not found")

        app_row = session.query(Application).filter_by(id=item.application_id).first() if item.application_id else None
        opp = session.query(Opportunity).filter_by(id=item.opportunity_id).first() if item.opportunity_id else (app_row.opportunity if app_row else None)
        cv_doc = session.query(DocumentRecord).filter_by(id=app_row.cv_document_id).first() if (app_row and app_row.cv_document_id) else None
        cl_doc = session.query(DocumentRecord).filter_by(id=app_row.cover_letter_document_id).first() if (app_row and app_row.cover_letter_document_id) else None
        prof = get_public_safe_profile()

        return {
            "item_id": item.id,
            "item_key": item.item_key,
            "category": item.category,
            "title": item.title,
            "description": item.description,
            "resolved": item.resolved,
            "official_apply_url": opp.official_apply_url if opp else None,
            "company": item.company_name or (opp.company.name if (opp and opp.company) else None),
            "job_title": opp.title if opp else None,
            "ats_type": opp.ats_type if opp else None,
            "already_submitted_guard": bool(app_row and app_row.is_live_submission),
            "checkpoint_stage": app_row.checkpoint_stage if app_row else None,
            "documents": {
                "cv": {
                    "id": cv_doc.id,
                    "filename": cv_doc.filename,
                    "qa_score": cv_doc.qa_score,
                    "sha256": cv_doc.sha256,
                    "download_url": f"/api/documents/{cv_doc.id}/download",
                } if cv_doc else None,
                "cover_letter": {
                    "id": cl_doc.id,
                    "filename": cl_doc.filename,
                    "qa_score": cl_doc.qa_score,
                    "sha256": cl_doc.sha256,
                    "download_url": f"/api/documents/{cl_doc.id}/download",
                } if cl_doc else None,
            },
            "copy_ready_applicant_fields": {
                "full_name": prof.get("full_name"),
                "email": (prof.get("contact") or {}).get("email"),
                "current_location": prof.get("current_location"),
                "nationality": prof.get("nationality"),
                "linkedin_url": (prof.get("contact") or {}).get("linkedin_url"),
                "github_url": (prof.get("contact") or {}).get("github_url"),
                "msc_degree": "MSc Computer Science, Example State University (Conferred 2026-09-10, CGPA 3.80/4.00, Thesis Grade A)",
                "bsc_degree": "BSc Computer Science (Hons), UNITEN (Conferred 2024-02-27, CGPA 3.13/4.00, Dean's List)",
                "flagship_certifications": "AWS Certified Security – Specialty (6 active AWS certs) | CompTIA Security+ ce | CEH",
            },
            "workstation_instructions": [
                "1. Download the QA-verified CV (and Cover Letter if requested) directly to your workstation using the download URLs above.",
                "2. Open the official_apply_url in your workstation browser and paste the copy-ready verified applicant fields.",
                "3. Complete the human-only CAPTCHA/declaration and submit.",
                "4. POST the employer's confirmation reference to /api/action-required/{item_id}/confirm-submitted to reconcile the live submission.",
            ],
        }


@app.post("/api/action-required/{item_id}/confirm-submitted")
def api_action_required_confirm_submitted(item_id: int, payload: ManualConfirmPayload) -> dict[str, Any]:
    """Reconciles a human-completed workstation CAPTCHA submission into the database & Recruitment Memory."""
    now = datetime.now(timezone.utc)
    with get_session() as session:
        item = session.query(ActionRequiredItem).filter_by(id=item_id).first()
        if not item:
            raise HTTPException(status_code=404, detail="Action Required item not found")
        app_row = session.query(Application).filter_by(id=item.application_id).first() if item.application_id else None
        if not app_row:
            raise HTTPException(status_code=400, detail="Action Required item is not linked to an application")
        if app_row.is_live_submission:
            raise HTTPException(status_code=409, detail="Application already confirmed as submitted (duplicate prevented)")

        app_row.status = "submitted"
        app_row.is_live_submission = True
        app_row.official_confirmation_id = payload.confirmation_id.strip()
        app_row.checkpoint_stage = "submitted_confirmed_workstation_handoff"
        app_row.applied_at = now
        app_row.confirmation_evidence_json = {
            **(app_row.confirmation_evidence_json or {}),
            "channel": "workstation_interactive_captcha_handoff",
            "confirmation_id": payload.confirmation_id.strip(),
            "notes": payload.notes,
            "confirmed_at": now.isoformat(),
        }
        item.resolved = True
        item.resolved_at = now

        session.add(
            ApplicationEvent(
                application_id=app_row.id,
                stage="submitted_confirmed_workstation_handoff",
                event_type="live_submission_confirmed",
                summary=f"Confirmed via workstation CAPTCHA handoff: {payload.confirmation_id.strip()}",
                evidence_json={"confirmation_id": payload.confirmation_id.strip(), "notes": payload.notes},
            )
        )
        comp_name = item.company_name or (app_row.company.name if app_row.company else "Employer")
        record_memory(
            session,
            memory_key=f"outcome:workstation_handoff:app{app_row.id}",
            category="application_outcome",
            subject=f"{comp_name} — Workstation CAPTCHA Handoff Confirmed",
            summary=f"Completed via verified workstation handoff with official confirmation {payload.confirmation_id.strip()}.",
            evidence={"application_id": app_row.id, "confirmation_id": payload.confirmation_id.strip()},
        )
        return {"ok": True, "application_id": app_row.id, "official_confirmation_id": app_row.official_confirmation_id, "resolved": True}


@app.get("/api/memory")
def api_memory() -> dict[str, Any]:
    """Returns persistent structured Recruitment Memory records."""
    with get_session() as session:
        return get_memory_summary(session)


@app.get("/api/v3/onboarding")
def api_v3_onboarding() -> dict[str, Any]:
    """Consolidated V3 Onboarding Center status: verified facts, genuinely missing fields, CV library & accounts."""
    prof = get_public_safe_profile()
    prefs = get_vault().read_json("onboarding_preferences") or {}
    cv_lib = load_cv_intelligence_library()

    genuinely_missing: list[dict[str, str]] = []
    if cv_lib["total_files_analyzed"] == 0:
        genuinely_missing.append({
            "field": "existing_cv_collection_path",
            "label": "Folder path to your 50+ existing CVs (read-only import)",
            "suggested": "/home/agy/workspaces/ChatGPT-Root/Projects/Auto_apply_jobs/Applicant_Import/CVs/",
        })
    if not prefs.get("credly_url"):
        genuinely_missing.append({"field": "credly_url", "label": "Official Credly public badge profile URL (for verifiable AWS certification links)"})
    if not prefs.get("notice_period"):
        genuinely_missing.append({"field": "notice_period", "label": "Current notice period / earliest start date (e.g., Immediate / 30 days)"})
    if not prefs.get("interview_availability"):
        genuinely_missing.append({"field": "interview_availability", "label": "Standing interview availability windows (days & hours in MYT / UTC+8)"})

    return {
        "policy_version": "V3_GLOBAL_AUTONOMOUS_RECRUITMENT_MANAGER",
        "throughput_objectives": {
            "daily_application_target": settings.daily_application_target,
            "stretch_daily_target": settings.stretch_daily_target,
            "enforce_hard_daily_cap": settings.enforce_hard_daily_cap,
            "daily_discovery_target": settings.daily_discovery_target,
            "daily_evaluation_target": settings.daily_evaluation_target,
        },
        "verified_profile_summary": {
            "full_name": prof.get("full_name"),
            "email": (prof.get("contact") or {}).get("email"),
            "phone_masked": (prof.get("contact") or {}).get("phone_masked"),
            "current_location": prof.get("current_location"),
            "nationality": prof.get("nationality"),
            "linkedin_url": (prof.get("contact") or {}).get("linkedin_url"),
            "github_url": (prof.get("contact") or {}).get("github_url"),
            "active_certifications_count": len(prof.get("active_certifications") or []),
            "education_count": len(prof.get("education") or []),
        },
        "standing_preferences": prefs,
        "genuinely_missing_fields": genuinely_missing,
        "cv_intelligence_summary": {
            "total_files_analyzed": cv_lib["total_files_analyzed"],
            "unique_content_files": cv_lib["unique_content_files"],
            "source_folder": cv_lib.get("source_folder"),
            "canonical_variants_count": len(CANONICAL_CV_VARIANTS),
        },
        "recruitment_platforms": GLOBAL_RECRUITMENT_PLATFORMS,
        "gmail_status": check_gmail_oauth_status(),
    }


@app.post("/api/v3/onboarding/import-cvs")
def api_v3_import_cvs(payload: CvImportPayload) -> dict[str, Any]:
    """Recursively imports and analyzes the applicant's existing CV folder in strict read-only mode."""
    res = import_cv_collection(payload.folder_path)
    if not res.get("ok"):
        raise HTTPException(status_code=400, detail=res.get("error", "Import failed"))
    return res


@app.post("/api/v3/onboarding/upload-cv-zip")
async def api_v3_upload_cv_zip(file: UploadFile = File(...)) -> dict[str, Any]:
    """Safely extracts an uploaded .zip of existing CVs into private_dir (0700) and analyzes read-only."""
    import io
    import os
    import zipfile

    if not (file.filename or "").lower().endswith(".zip"):
        raise HTTPException(status_code=400, detail="Please upload a .zip archive containing your CV folder.")
    raw = await file.read()
    if len(raw) > 100 * 1024 * 1024:
        raise HTTPException(status_code=400, detail="Archive exceeds 100 MB safety limit.")

    target_dir = settings.private_dir / "cv_collection_imported"
    target_dir.mkdir(parents=True, exist_ok=True)
    os.chmod(target_dir, 0o700)

    extracted = 0
    with zipfile.ZipFile(io.BytesIO(raw)) as zf:
        for info in zf.infolist():
            if info.is_dir():
                continue
            dest = (target_dir / info.filename).resolve()
            if not str(dest).startswith(str(target_dir.resolve())):
                continue  # zip-slip protection
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(zf.read(info))
            extracted += 1

    res = import_cv_collection(target_dir)
    if not res.get("ok"):
        raise HTTPException(status_code=400, detail=res.get("error", "Import failed"))
    return {"extracted_files": extracted, **res}


@app.post("/api/v3/onboarding/preferences")
def api_v3_save_preferences(payload: OnboardingPreferencesPayload) -> dict[str, Any]:
    """Saves standing interview availability, notice period, Credly URL & relocation notes in encrypted vault."""
    vault = get_vault()
    current = vault.read_json("onboarding_preferences") or {}
    updates = {k: v for k, v in payload.model_dump().items() if v is not None}
    current.update(updates)
    current["updated_at"] = datetime.now(timezone.utc).isoformat()
    vault.write_json("onboarding_preferences", current)
    return {"ok": True, "preferences": current}


@app.get("/api/v3/cv-variants")
def api_v3_cv_variants() -> dict[str, Any]:
    return load_cv_intelligence_library()


@app.get("/api/v3/salary-intelligence")
def api_v3_salary_intelligence(country: str = Query(default=""), level: str = Query(default="mid_level")) -> dict[str, Any]:
    if country:
        return {"guidance": get_salary_guidance(country, level=level)}
    return {"benchmarks": list_all_salary_benchmarks()}


@app.get("/api/v3/followups")
def api_v3_followups() -> list[dict[str, Any]]:
    with get_session() as session:
        return compute_followup_queue(session)


@app.get("/api/v3/interviews")
def api_v3_interviews() -> dict[str, Any]:
    with get_session() as session:
        return list_interview_pipeline(session)


@app.get("/api/analytics")
def api_analytics() -> dict[str, Any]:
    with get_session() as session:
        opps = session.query(Opportunity).all()
        apps = session.query(Application).all()

        by_country = Counter(o.country for o in opps)
        by_category = Counter(o.job_category for o in opps)
        by_channel = Counter(o.ats_type for o in opps)
        by_eligibility = Counter(o.eligibility_status for o in opps)
        by_app_status = Counter(a.status for a in apps)

        # 7-day trend from real created_at timestamps
        today = datetime.now(timezone.utc).date()
        trend = []
        for delta in range(6, -1, -1):
            day = today - timedelta(days=delta)
            d_str = day.isoformat()
            disc_cnt = sum(1 for o in opps if o.discovered_at and o.discovered_at.date() == day)
            prep_cnt = sum(1 for a in apps if a.created_at and a.created_at.date() == day)
            sub_cnt = sum(1 for a in apps if a.is_live_submission and a.applied_at and a.applied_at.date() == day)
            trend.append({"date": d_str, "discovered": disc_cnt, "prepared": prep_cnt, "submitted": sub_cnt})

        live_sub = sum(1 for a in apps if a.is_live_submission)
        interviews = sum(1 for a in apps if a.status == "interview")
        replies = session.query(RecruiterMessage).count()

        return {
            "trend_7d": trend,
            "by_country": [{"name": k, "value": v} for k, v in by_country.most_common(10)],
            "by_category": [{"name": k, "value": v} for k, v in by_category.most_common(8)],
            "by_channel": [{"name": k, "value": v} for k, v in by_channel.most_common(8)],
            "by_eligibility": [{"name": k, "value": v} for k, v in by_eligibility.items()],
            "by_application_status": [{"name": k, "value": v} for k, v in by_app_status.items()],
            "conversion": {
                "discovered": len(opps),
                "eligible": by_eligibility.get("eligible", 0) + by_eligibility.get("verified_eligible", 0),
                "prepared": len(apps),
                "live_submitted": live_sub,
                "recruiter_replies": replies,
                "interviews": interviews,
                "response_rate_pct": round((replies / live_sub) * 100.0, 1) if live_sub else 0.0,
                "interview_rate_pct": round((interviews / live_sub) * 100.0, 1) if live_sub else 0.0,
            },
        }


# Serve production React SPA build if present
FRONTEND_DIST = settings.project_root / "frontend" / "dist"
if FRONTEND_DIST.exists():
    assets_dir = FRONTEND_DIST / "assets"
    if assets_dir.exists():
        app.mount("/assets", StaticFiles(directory=str(assets_dir)), name="assets")

    @app.get("/{full_path:path}")
    def serve_spa(full_path: str) -> FileResponse:
        if full_path.startswith("api/"):
            raise HTTPException(status_code=404, detail="API route not found")
        candidate = FRONTEND_DIST / full_path
        if full_path and candidate.exists() and candidate.is_file():
            return FileResponse(str(candidate))
        return FileResponse(str(FRONTEND_DIST / "index.html"))
