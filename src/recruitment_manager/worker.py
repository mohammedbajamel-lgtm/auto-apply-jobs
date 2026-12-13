"""Persistent Autonomous Recruitment Employee (`Recruitment Manager`) runtime.

Operational Resource Allocation Policy:
- 60%: Application preparation, live Playwright ATS form inspection, and authorized submission
- 20%: Actionable Tier 1-3 job discovery (Saudi Arabia, Germany, UAE, Malaysia, Singapore, EU, Remote)
- 15%: Substantive hash-bound document QA, auto-correction, and blocker resolution
- 5%:  Maintenance, backups, health telemetry, and 20:00 MYT executive reporting
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import sqlite3
import tarfile
import subprocess
import time
from contextlib import closing
from datetime import datetime, timedelta, timezone
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any

import psutil
from sqlalchemy.orm import Session

from recruitment_manager.ats.registry import seed_ats_mappings
from recruitment_manager.browser_engine import (
    ensure_browser_env,
    execute_live_ats_application,
    inspect_live_application_form,
)
from recruitment_manager.config import settings
from recruitment_manager.cv_library import sync_cv_collection_if_changed
from recruitment_manager.db import Base, engine, get_session
from recruitment_manager.discovery import discover_live_jobs, seed_saudi_priority_employers
from recruitment_manager.documents import generate_application_documents
from recruitment_manager.eligibility import evaluate_pending_opportunities
from recruitment_manager.executor import (
    ensure_unique_application,
    log_application_event,
    run_preflight_validation,
    upsert_action_required,
)
from recruitment_manager.gmail_client import (
    build_daily_executive_digest,
    check_gmail_oauth_status,
    poll_gmail_inbox,
)
from recruitment_manager.gmail_oauth import (
    check_standalone_oauth_status,
    send_email_via_standalone_oauth,
)
from recruitment_manager.memory import seed_verified_recruitment_memory
from recruitment_manager.models import (
    ActionRequiredItem,
    Application,
    DocumentRecord,
    EmployeeActivityLog,
    EmployeeState,
    EmployeeTask,
    Opportunity,
    RecoveryKnowledge,
    SystemHealthSnapshot,
)
from recruitment_manager.profile import load_or_seed_profile
from recruitment_manager.qa import qa_and_autocorrect_document
from recruitment_manager.recovery import (
    classify_failure,
    get_quota_cooldown_status,
    record_quota_cooldown,
    record_recovery_outcome,
)


def ensure_employee_state(session: Session) -> EmployeeState:
    state = session.query(EmployeeState).filter_by(id=1).first()
    if not state:
        state = EmployeeState(
            id=1,
            employee_name=settings.employee_name,
            status="discovering",
            current_task="Initializing Recruitment Manager",
            daily_target=settings.daily_application_target,
            ai_quota_status="available_account_2",
            ai_quota_remaining_pct=100,
            background_healthy=True,
        )
        session.add(state)
        session.flush()
    else:
        state.daily_target = settings.daily_application_target
    return state


def update_employee_telemetry(
    session: Session,
    status: str,
    current_task: str,
    employer: str | None = None,
    job_title: str | None = None,
    stage: str | None = None,
    last_successful_action: str | None = None,
    last_verified_submission: str | None = None,
    blocker: str | None = None,
    next_action: str | None = None,
    productive_work: bool = True,
) -> EmployeeState:
    now = datetime.now(timezone.utc)
    st = ensure_employee_state(session)
    st.status = status
    st.current_task = current_task[:295]
    st.current_employer = employer[:195] if employer else None
    st.current_job_title = job_title[:295] if job_title else None
    st.current_stage = stage
    st.current_blocker = blocker[:395] if blocker else None
    if last_successful_action:
        st.last_successful_action = last_successful_action[:395]
        st.last_successful_at = now
    if last_verified_submission:
        st.last_verified_submission = last_verified_submission[:395]
        st.last_verified_submission_at = now
    if next_action:
        st.next_scheduled_action = next_action[:295]
        st.next_scheduled_at = now + timedelta(seconds=settings.worker_poll_interval_seconds)
    st.last_heartbeat_at = now
    st.worker_pid = os.getpid()
    st.productive_work_active = productive_work
    st.background_healthy = True
    session.flush()
    return st


def log_employee_activity(
    session: Session,
    state: str,
    action: str,
    employer: str | None = None,
    job_title: str | None = None,
    outcome: str = "success",
    productive_work: bool = True,
    evidence: dict[str, Any] | None = None,
) -> EmployeeActivityLog:
    row = EmployeeActivityLog(
        state=state,
        action=action[:395],
        employer=employer[:195] if employer else None,
        job_title=job_title[:295] if job_title else None,
        outcome=outcome,
        productive_work=productive_work,
        evidence_json=evidence,
    )
    session.add(row)
    session.flush()
    return row


def recover_crashed_tasks(session: Session) -> int:
    cutoff = datetime.now(timezone.utc) - timedelta(minutes=10)
    stale = (
        session.query(EmployeeTask)
        .filter(EmployeeTask.status == "in_progress", EmployeeTask.leased_at < cutoff)
        .all()
    )
    recovered = 0
    for task in stale:
        task.retry_count += 1
        if task.retry_count <= task.max_retries:
            task.status = "queued"
            task.leased_at = None
            task.last_error = "Recovered stale lease after worker interruption"
            record_recovery_outcome(session, "worker_crash_stale_lease", succeeded=True)
            recovered += 1
        else:
            task.status = "failed"
            task.error_category = "technical_permanent"
            record_recovery_outcome(session, "worker_crash_max_retries", succeeded=False)
    if recovered:
        log_employee_activity(
            session,
            state="recovering",
            action=f"Recovered {recovered} interrupted task(s) from stale worker lease",
            outcome="recovered",
            productive_work=False,
            evidence={"recovered_tasks": recovered},
        )
    return recovered


def _systemd_timer_active() -> tuple[bool, str]:
    try:
        res = subprocess.run(
            ["systemctl", "--user", "is-active", "recruitment-worker.timer"],
            capture_output=True,
            text=True,
            timeout=3,
            check=False,
        )
        out = res.stdout.strip() or res.stderr.strip() or "inactive"
        return (out == "active"), out
    except Exception:
        return False, "unavailable"


def _browser_runtime_status() -> str:
    ensure_browser_env()
    pw_cache = Path.home() / ".cache" / "ms-playwright"
    if list(pw_cache.glob("chromium-*/chrome-linux64/chrome")):
        return "playwright_chromium_headless_ready"
    return "playwright_not_installed"


def record_health_snapshot(session: Session) -> SystemHealthSnapshot:
    vm = psutil.virtual_memory()
    disk = shutil.disk_usage(settings.data_dir)
    cpu = psutil.cpu_percent(interval=0.1)
    timer_ok, timer_state = _systemd_timer_active()
    gmail = check_gmail_oauth_status()
    cutoff_24h = datetime.now(timezone.utc) - timedelta(hours=24)
    rec_events = (
        session.query(RecoveryKnowledge)
        .filter(RecoveryKnowledge.last_used_at >= cutoff_24h)
        .count()
    )
    backups = sorted(settings.backups_dir.glob("*.tar.gz"))
    backup_status = f"latest:{backups[-1].name}" if backups else "ready_pending_first_backup"

    st = ensure_employee_state(session)
    st.timer_active = timer_ok

    snap = SystemHealthSnapshot(
        worker_status="paused" if st.paused else "healthy",
        timer_status=timer_state,
        database_status="healthy",
        browser_status=_browser_runtime_status(),
        gmail_status=gmail["status"],
        ai_quota_status=f"{st.ai_quota_status} ({st.ai_quota_remaining_pct}%)",
        backup_status=backup_status,
        ram_used_mb=round(vm.used / (1024 * 1024), 1),
        ram_total_mb=round(vm.total / (1024 * 1024), 1),
        cpu_pct=round(cpu, 1),
        disk_free_gb=round(disk.free / (1024 ** 3), 1),
        recovery_events_24h=rec_events,
    )
    session.add(snap)
    session.flush()
    return snap


def create_local_backup() -> Path:
    settings.ensure_directories()
    if engine.url.get_backend_name() != "sqlite" or not engine.url.database:
        raise RuntimeError("This backup command requires a file-backed SQLite database")
    source_uri = Path(engine.url.database).resolve().as_uri() + "?mode=ro"
    ts = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S_%f")
    archive = settings.backups_dir / f"recruitment_state_{ts}.tar.gz"
    with TemporaryDirectory(dir=settings.backups_dir) as staging:
        database = Path(staging) / "recruitment.db"
        with closing(sqlite3.connect(source_uri, uri=True, timeout=20)) as source:
            with closing(sqlite3.connect(database)) as destination:
                source.backup(destination)
                if destination.execute("PRAGMA quick_check").fetchone() != ("ok",):
                    raise RuntimeError("SQLite backup failed integrity verification")
        temporary_archive = Path(staging) / archive.name
        with tarfile.open(temporary_archive, "w:gz") as bundle:
            bundle.add(database, arcname=database.name)
        temporary_archive.chmod(0o600)
        os.replace(temporary_archive, archive)
    return archive


def run_worker_tick(
    max_prepare: int = 10,
    max_submit: int = 10,
    run_discovery: bool = True,
    include_jobspy: bool = False,
) -> dict[str, Any]:
    """Executes one autonomous Recruitment Manager cycle aligned with 60/20/15/5 allocation."""
    Base.metadata.create_all(bind=engine)
    ensure_browser_env()
    result: dict[str, Any] = {
        "started_at": datetime.now(timezone.utc).isoformat(),
        "allocation_policy": settings.allocation_policy,
    }

    with get_session() as session:
        profile = load_or_seed_profile()
        contact = profile.get("contact", {})
        contact_ready = bool(
            contact.get("email") and contact.get("email_verified") and contact.get("phone") and contact.get("phone_verified")
        )
        seed_ats_mappings(session)
        seed_saudi_priority_employers(session)
        seed_verified_recruitment_memory(session)
        st = ensure_employee_state(session)
        if st.paused:
            update_employee_telemetry(
                session,
                status="monitoring",
                current_task="Worker paused by applicant control",
                productive_work=False,
                next_action="Awaiting resume command",
            )
            record_health_snapshot(session)
            result["status"] = "paused"
            return result

        # 1. Crash recovery & automatic incremental CV collection change detection
        scheduled_execution_id = f"sched-{datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')}-{os.getpid()}"
        result["scheduled_execution_id"] = scheduled_execution_id
        result["recovered_tasks"] = recover_crashed_tasks(session)
        result["cv_collection_sync"] = sync_cv_collection_if_changed()

        # 2. PRIORITY 1 (60% lane): Direct-Email Fast Lane FIRST, then bounded Playwright ATS execution
        submitted_live: list[dict[str, Any]] = []
        inspected_routes: list[dict[str, Any]] = []
        if contact_ready and max_submit > 0:
            from sqlalchemy import case as _sql_case
            fast_lane_order = _sql_case((Opportunity.ats_type == "direct_email", 0), else_=1)
            ready_apps = (
                session.query(Application)
                .join(Opportunity)
                .filter(
                    Application.status == "ready_to_submit",
                    Application.is_live_submission.is_(False),
                    Application.blocker_category.is_(None),
                    Application.retry_count < 3,
                    Opportunity.eligibility_status.in_(["eligible", "verified_eligible"]),
                    Opportunity.freshness_status == "active",
                    Opportunity.ats_type.notin_(["linkedin", "jobstreet"]),
                )
                .order_by(fast_lane_order.asc(), Application.retry_count.asc(), Opportunity.eligibility_score.desc())
                .limit(max_submit)
                .all()
            )
            browser_attempts = 0
            for app in ready_apps:
                opp = app.opportunity
                comp = app.company.name if app.company else "Employer"
                if opp.ats_type != "direct_email":
                    if browser_attempts >= 3:
                        continue
                    browser_attempts += 1
                # Re-run preflight so verified contact marks preflight_passed=True
                cv_doc = session.query(DocumentRecord).filter_by(id=app.cv_document_id).first() if app.cv_document_id else None
                cl_doc = session.query(DocumentRecord).filter_by(id=app.cover_letter_document_id).first() if app.cover_letter_document_id else None
                pf = run_preflight_validation(session, app, cv_doc, cl_doc)
                if not pf["passed"]:
                    continue

                update_employee_telemetry(
                    session,
                    status="applying",
                    current_task=f"Executing permitted Playwright ATS submission at {comp}",
                    employer=comp,
                    job_title=opp.title,
                    stage="live_ats_submission",
                    productive_work=True,
                )
                session.commit()

                if opp.ats_type == "direct_email" and (opp.official_apply_url or "").startswith("mailto:"):
                    from recruitment_manager.gmail_oauth import send_email_via_standalone_oauth
                    from recruitment_manager.executor import log_application_event
                    from pathlib import Path as _Path

                    to_email = opp.official_apply_url.replace("mailto:", "", 1).strip()
                    attachments = [_Path(cv_doc.file_path)]
                    if cl_doc and cl_doc.file_path and _Path(cl_doc.file_path).exists():
                        attachments.append(_Path(cl_doc.file_path))
                    subject = f"Application: {opp.title} — Alex Rivera"
                    body = (
                        f"Dear {comp} Hiring Team,\n\n"
                        f"I am applying for the {opp.title} role. I hold an MSc in Information Security from "
                        f"Example State University (Grade A thesis in AWS serverless threat detection and "
                        f"incident-response automation) and a BSc in Computer Science (Cybersecurity) from UNITEN, "
                        f"alongside AWS Certified Security – Specialty, AWS Solutions Architect – Associate, "
                        f"AWS Developer – Associate, AWS AI Practitioner, CompTIA Security+ ce, CEH, and AWS re/Start "
                        f"Accredited Instructor credentials.\n\n"
                        f"I am available to start immediately (subject to visa/relocation arrangements where applicable), "
                        f"open to international relocation or remote work, and flexible on compensation.\n\n"
                        f"Please find my tailored CV and cover letter attached.\n\n"
                        f"Best regards,\nAlex Rivera\n"
                        f"LinkedIn: https://www.linkedin.com/in/your-profile/\n"
                        f"GitHub: https://github.com/your-username\n"
                    )
                    # Semantic vacancy deduplication & 7-day recruiter-contact cooldown guard
                    import re as _re
                    from datetime import timedelta as _td
                    def _norm_title(t: str) -> str:
                        s = _re.sub(r"\[[^\]]*\]|\([^\)]*\)|\b\d{4,}\b", " ", (t or "").lower())
                        return " ".join(_re.sub(r"[^a-z]+", " ", s).split()[:5])
                    _cur_norm = _norm_title(opp.title)
                    _cur_reqs = set(_re.findall(r"\b\d{4,}\b", opp.title or ""))
                    _cool_cutoff = (datetime.now(timezone.utc) - _td(days=7)).replace(tzinfo=None)
                    _prior_subs = (
                        session.query(Application, Opportunity)
                        .join(Opportunity, Application.opportunity_id == Opportunity.id)
                        .filter(Application.status == "submitted", Application.is_live_submission.is_(True))
                        .all()
                    )
                    _dup_reason = None
                    for _pa, _po in _prior_subs:
                        _pev = _pa.confirmation_evidence_json if isinstance(_pa.confirmation_evidence_json, dict) else {}
                        _pto = str(_pev.get("to_email", "")).lower().strip()
                        _pat = _pa.applied_at.replace(tzinfo=None) if (_pa.applied_at and _pa.applied_at.tzinfo) else _pa.applied_at
                        if _pa.company_id == app.company_id and _norm_title(_po.title) == _cur_norm:
                            _dup_reason = f"semantic_duplicate_title_with_app_{_pa.id}"
                            break
                        if _pa.company_id == app.company_id and _cur_reqs and (_cur_reqs & set(_re.findall(r"\b\d{4,}\b", _po.title or ""))):
                            _dup_reason = f"duplicate_requisition_ref_with_app_{_pa.id}"
                            break
                        if _pto and _pto == to_email.lower().strip() and _pat and _pat >= _cool_cutoff:
                            _dup_reason = f"recruiter_email_7d_cooldown_with_app_{_pa.id}"
                            break
                    if _dup_reason:
                        app.status = "blocked"
                        app.blocker_category = _dup_reason
                        session.commit()
                        continue

                    send_res = send_email_via_standalone_oauth(to_email, subject, body, attachment_paths=attachments)
                    msg_id = send_res.get("gmail_message_id") or send_res.get("message_id")
                    if (send_res.get("ok") or send_res.get("sent")) and msg_id:
                        conf_id = f"GMAIL-SENT-{msg_id}"
                        app.status = "submitted"
                        app.is_live_submission = True
                        app.submission_channel = "direct_email_gmail_api"
                        app.official_confirmation_id = conf_id
                        app.applied_at = datetime.now(timezone.utc)
                        app.checkpoint_stage = "confirmed_receipt"
                        app.confirmation_evidence_json = {
                            "confirmation_id": conf_id,
                            "gmail_message_id": msg_id,
                            "gmail_thread_id": send_res.get("thread_id"),
                            "to_email": to_email,
                            "subject": subject,
                            "attachments": [p.name for p in attachments],
                            "cv_sha256": cv_doc.sha256,
                            "cl_sha256": cl_doc.sha256 if cl_doc else None,
                            "execution_origin": "scheduled_unattended_worker",
                            "scheduled_execution_id": scheduled_execution_id,
                            "submitted_at": app.applied_at.isoformat(),
                        }
                        cv_doc.submitted_with_application_id = app.id
                        if cl_doc:
                            cl_doc.submitted_with_application_id = app.id
                        log_application_event(
                            session,
                            app,
                            "confirmed_receipt",
                            "live_direct_email_confirmed",
                            f"Unattended worker sent authorized direct-email application to {to_email}: {conf_id}",
                            evidence=app.confirmation_evidence_json,
                        )
                        exec_res = {
                            "status": "submitted_live",
                            "confirmation_id": conf_id,
                            "execution_origin": "scheduled_unattended_worker",
                            "evidence": app.confirmation_evidence_json,
                        }
                    else:
                        app.retry_count = (app.retry_count or 0) + 1
                        app.last_error = f"gmail_send_failed:{send_res.get('detail')}"
                        exec_res = {"status": "error", "error": app.last_error}
                else:
                    exec_res = execute_live_ats_application(
                        session,
                        app,
                        authorize_live_submit=True,
                        execution_origin="scheduled_unattended_worker",
                    )
                submitted_live.append({"application_id": app.id, "company": comp, "title": opp.title, **exec_res})
                if exec_res.get("status") == "submitted_live":
                    update_employee_telemetry(
                        session,
                        status="monitoring",
                        current_task=f"Verified live submission at {comp}",
                        employer=comp,
                        job_title=opp.title,
                        stage="confirmed_receipt",
                        last_successful_action=f"Submitted live application to {comp} ({exec_res.get('confirmation_id')})",
                        last_verified_submission=f"{comp} — {opp.title} ({exec_res.get('confirmation_id')})",
                        productive_work=True,
                    )
                    log_employee_activity(
                        session,
                        state="applying",
                        action=f"LIVE application submitted & confirmed at {comp}: {exec_res.get('confirmation_id')}",
                        employer=comp,
                        job_title=opp.title,
                        outcome="submitted_live",
                        productive_work=True,
                        evidence=exec_res.get("evidence"),
                    )
                session.commit()
        else:
            # Even while verified applicant email/phone is awaited, inspect top uninspected direct ATS routes
            uninspected = (
                session.query(Application)
                .join(Opportunity)
                .filter(
                    Application.status == "ready_to_submit",
                    Opportunity.eligibility_status == "eligible",
                    Opportunity.ats_type.in_(["greenhouse", "lever", "ashby", "smartrecruiters"]),
                )
                .order_by(Opportunity.eligibility_score.desc())
                .limit(2)
                .all()
            )
            for app in uninspected:
                if app.checkpoint_data_json and app.checkpoint_data_json.get("live_form_inspected"):
                    continue
                opp = app.opportunity
                comp = app.company.name if app.company else "Employer"
                ins = inspect_live_application_form(session, opp.official_apply_url, opp.ats_type)
                app.checkpoint_data_json = {
                    **(app.checkpoint_data_json or {}),
                    "live_form_inspected": True,
                    "route_classification": ins["route_classification"],
                    "has_captcha": ins["has_captcha"],
                    "has_direct_form": ins["has_direct_form"],
                    "has_file_upload": ins["has_file_upload"],
                    "field_count": len(ins["fields"]),
                    "inspected_at": ins["inspected_at"],
                }
                if ins["route_classification"] == "expired":
                    opp.freshness_status = "expired"
                    opp.eligibility_status = "ineligible"
                    app.status = "blocked"
                inspected_routes.append({"application_id": app.id, "company": comp, "route": ins["route_classification"], "fields": len(ins["fields"])})
                session.commit()

        result["live_submissions"] = submitted_live
        result["live_routes_inspected"] = inspected_routes

        # 3. PRIORITY 2 (20% lane): Self-replenishing direct-email career registry + Tier 1-3 ATS discovery
        if run_discovery:
            try:
                from recruitment_manager.career_registry import discover_career_page_direct_emails
                reg_disc = discover_career_page_direct_emails(session, batch_size=8)
                result["career_registry_discovery"] = reg_disc
                session.commit()
            except Exception as reg_exc:
                result["career_registry_discovery"] = {"error": str(reg_exc)[:200]}

        buffer_target = max(100, settings.actionable_queue_buffer)
        eligible_unprepared = (
            session.query(Opportunity)
            .outerjoin(Application, Application.opportunity_id == Opportunity.id)
            .filter(
                Opportunity.eligibility_status.in_(["eligible", "verified_eligible"]),
                Application.id.is_(None),
            )
            .count()
        )
        if run_discovery and eligible_unprepared < buffer_target:
            update_employee_telemetry(
                session,
                status="discovering",
                current_task="Querying official Tier 1–3 worldwide ATS APIs (Saudi/GCC, Germany/EU, MY/SG/AU, Remote, HN Direct-Email)",
                stage="discovery",
                productive_work=True,
            )
            session.commit()
            disc = discover_live_jobs(session, max_per_source=15, include_jobspy=include_jobspy)
            result["discovery"] = disc
            log_employee_activity(
                session,
                state="discovering",
                action=f"Discovered {disc['new_opportunities']} new verified vacancies across {disc['sources_checked']} sources ({disc['deduplicated']} deduplicated).",
                outcome="success",
                productive_work=True,
                evidence=disc,
            )
            session.commit()

        # 4. Evaluate newly discovered opportunities
        elig = evaluate_pending_opportunities(session)
        result["eligibility"] = elig

        # 5. PRIORITY 3 (60% prep + 15% substantive QA): Prepare & hash-bound review top eligible unprepared jobs
        top_opps = (
            session.query(Opportunity)
            .outerjoin(Application, Application.opportunity_id == Opportunity.id)
            .filter(
                Opportunity.eligibility_status.in_(["eligible", "verified_eligible"]),
                Application.id.is_(None),
            )
            .order_by(Opportunity.eligibility_score.desc(), Opportunity.discovered_at.desc())
            .limit(max_prepare)
            .all()
        )

        prepared_list: list[dict[str, Any]] = []
        applicant_gates_seen = not contact_ready

        for opp in top_opps:
            company_name = opp.company.name if opp.company else "Employer"
            try:
                update_employee_telemetry(
                    session,
                    status="preparing",
                    current_task=f"Generating tailored CV & Cover Letter ({opp.cv_strategy})",
                    employer=company_name,
                    job_title=opp.title,
                    stage="document_generation",
                    productive_work=True,
                )
                session.commit()

                app, _ = ensure_unique_application(session, opp)
                cv_doc, cl_doc = generate_application_documents(session, opp)

                update_employee_telemetry(
                    session,
                    status="reviewing",
                    current_task=f"Running substantive hash-bound PDF review for {company_name}",
                    employer=company_name,
                    job_title=opp.title,
                    stage="substantive_qa",
                    productive_work=True,
                )
                session.commit()

                cv_doc, cv_qa, cv_corr = qa_and_autocorrect_document(session, cv_doc, opp)
                cl_doc, cl_qa, cl_corr = qa_and_autocorrect_document(session, cl_doc, opp)
                if cv_corr or cl_corr:
                    log_employee_activity(
                        session,
                        state="correcting",
                        action=f"Auto-corrected PDF layout & re-verified hash-bound QA ({cv_qa['qa_score']}/{cl_qa['qa_score']})",
                        employer=company_name,
                        job_title=opp.title,
                        outcome="corrected",
                        productive_work=True,
                        evidence={"cv_sha256": cv_doc.sha256, "cl_sha256": cl_doc.sha256},
                    )

                preflight = run_preflight_validation(session, app, cv_doc, cl_doc)
                if preflight.get("applicant_only_gates"):
                    applicant_gates_seen = True

                log_application_event(
                    session,
                    app,
                    stage="substantive_qa_completed",
                    event_type="documents_qa_verified",
                    summary=f"Hash-bound substantive QA: CV {cv_qa['qa_score']}/100, CL {cl_qa['qa_score']}/100.",
                    evidence={"cv_sha256": cv_doc.sha256, "cl_sha256": cl_doc.sha256},
                )
                prepared_list.append({
                    "application_id": app.id,
                    "company": company_name,
                    "title": opp.title,
                    "cv_qa": cv_qa["qa_score"],
                    "cl_qa": cl_qa["qa_score"],
                    "preflight_passed": preflight["passed"],
                })
                session.commit()
            except Exception as exc:
                sig, cat, strat = classify_failure(str(exc))
                if cat == "quota_limit":
                    record_quota_cooldown("worker_execution", 300, str(exc))
                record_recovery_outcome(session, str(exc), succeeded=False)
                log_employee_activity(
                    session,
                    state="recovering",
                    action=f"Handled error ({cat}) on {company_name}: {exc}",
                    employer=company_name,
                    job_title=opp.title,
                    outcome="recovered_skip",
                    productive_work=False,
                    evidence={"signature": sig, "strategy": strat},
                )
                session.commit()

        result["prepared_applications"] = prepared_list

        # 6. Gmail monitoring check (respect provider quota cooldown before polling)
        gmail_cd = get_quota_cooldown_status("gmail_api")
        if gmail_cd.get("cooling_down"):
            gmail_res = {"status": "quota_cooling_down", "ingested": 0, "cooldown": gmail_cd}
        else:
            gmail_res = poll_gmail_inbox(session)
            if "429" in str(gmail_res.get("detail", "")) or "quota" in str(gmail_res.get("detail", "")).lower():
                record_quota_cooldown("gmail_api", 120, str(gmail_res.get("detail", "")))
        standalone_oauth = check_standalone_oauth_status()
        result["gmail"] = {**gmail_res, "standalone_oauth": standalone_oauth}
        if not standalone_oauth["configured"]:
            upsert_action_required(
                session,
                item_key="global:gmail_oauth_setup",
                category="oauth_consent",
                title="Authorize Account 2 Gmail and Calendar",
                description=(
                    "Open Account 2 Recruitment Google Consent from the Ubuntu app menu. "
                    "Select the Google Desktop OAuth client JSON if prompted, then grant consent "
                    "in the workstation browser with the recruitment Google account. "
                    "Use Account 2 Recruitment Browser for the portal logins and CAPTCHA handoffs."
                ),
                priority="high",
            )
        else:
            oauth_item = session.query(ActionRequiredItem).filter_by(
                item_key="global:gmail_oauth_setup", resolved=False
            ).first()
            if oauth_item:
                oauth_item.resolved = True
                oauth_item.resolved_at = datetime.now(timezone.utc)

        # 7. Maintenance (5% lane): Daily backup & health snapshot
        today_prefix = datetime.now(timezone.utc).strftime("recruitment_state_%Y%m%d")
        if not list(settings.backups_dir.glob(f"{today_prefix}*.tar.gz")):
            result["backup"] = str(create_local_backup())

        final_status = "applicant_action_required" if applicant_gates_seen else "monitoring"
        final_blocker = (
            "Playwright Chromium ready & ATS forms inspected; awaiting verified applicant email/phone in Profile Vault to release live submissions"
            if not contact_ready
            else None
        )
        update_employee_telemetry(
            session,
            status=final_status,
            current_task=(
                f"Submitted {len([x for x in submitted_live if x.get('status') == 'submitted_live'])} live; "
                f"prepared {len(prepared_list)}; inspected {len(inspected_routes)} live ATS route(s)"
            ),
            stage="autonomous_5min_loop",
            last_successful_action=(
                f"Inspected {len(inspected_routes)} live ATS form(s) & prepared {len(prepared_list)} package(s)"
                if (inspected_routes or prepared_list)
                else "Completed 5-minute autonomous execution & health cycle"
            ),
            blocker=final_blocker,
            next_action="Next 5-minute cycle: submit ready ATS applications, check Gmail, replenish Tier 1–3 queue",
            productive_work=False,
        )
        snap = record_health_snapshot(session)
        result["health"] = {
            "ram_used_mb": snap.ram_used_mb,
            "ram_total_mb": snap.ram_total_mb,
            "disk_free_gb": snap.disk_free_gb,
            "timer_status": snap.timer_status,
            "browser_status": snap.browser_status,
            "gmail_status": snap.gmail_status,
        }
        # Active 60-minute production stall watchdog & safe lease recovery
        last_sub = (
            session.query(Application.applied_at)
            .filter(Application.status == "submitted", Application.is_live_submission.is_(True))
            .order_by(Application.applied_at.desc())
            .first()
        )
        ready_apps_wd = session.query(Application).join(Opportunity).filter(
            Application.status == "ready_to_submit", Application.blocker_category.is_(None)
        ).all()
        ready_cnt = len(ready_apps_wd)
        email_ready_cnt = sum(1 for a in ready_apps_wd if (a.opportunity and a.opportunity.ats_type == "direct_email") or not (a.submission_channel or "").startswith("portal:"))
        portal_ready_cnt = ready_cnt - email_ready_cnt
        now_naive = datetime.now(timezone.utc).replace(tzinfo=None)
        mins_since_sub = None
        if last_sub and last_sub[0]:
            lt = last_sub[0].replace(tzinfo=None) if last_sub[0].tzinfo else last_sub[0]
            mins_since_sub = round((now_naive - lt).total_seconds() / 60.0, 1)
        watchdog_alert = bool(ready_cnt > 0 and (mins_since_sub is None or mins_since_sub >= 60.0))
        recovery_actions: list[str] = []
        if watchdog_alert or email_ready_cnt == 0:
            # Safe recovery: release stale 'correcting' leases older than 30 min with no permanent blocker
            stale_cutoff = now_naive - timedelta(minutes=30)
            stale_apps = session.query(Application).filter(
                Application.status == "correcting",
                Application.blocker_category.is_(None),
                Application.updated_at < stale_cutoff,
            ).limit(10).all()
            if stale_apps:
                for sa in stale_apps:
                    sa.status = "ready_to_submit"
                session.commit()
                recovery_actions.append(f"released_{len(stale_apps)}_stale_correcting_leases")
        result["watchdog"] = {
            "minutes_since_last_submission": mins_since_sub,
            "ready_to_submit": ready_cnt,
            "email_ready": email_ready_cnt,
            "portal_ready": portal_ready_cnt,
            "stall_detected": watchdog_alert,
            "recovery_actions": recovery_actions,
        }
        if watchdog_alert:
            wd_path = settings.logs_dir / "watchdog_alerts.jsonl"
            with wd_path.open("a", encoding="utf-8") as wf:
                wf.write(json.dumps({
                    "timestamp": datetime.now(timezone.utc).isoformat(),
                    "minutes_since_last_submission": mins_since_sub,
                    "ready_to_submit": ready_cnt,
                    "email_ready": email_ready_cnt,
                    "portal_ready": portal_ready_cnt,
                    "gmail_status": snap.gmail_status,
                    "browser_status": snap.browser_status,
                    "recovery_actions": recovery_actions,
                }) + "\n")
        result["completed_at"] = datetime.now(timezone.utc).isoformat()
    return result


def run_daily_report() -> dict[str, Any]:
    """Generates the 20:00 MYT daily executive report and sends via standalone OAuth with all separated metrics."""
    from datetime import timedelta as _td
    with get_session() as session:
        digest = build_daily_executive_digest(session)
        myt_now = datetime.now(timezone.utc) + _td(hours=8)
        myt_date = myt_now.strftime("%Y-%m-%d")
        live_apps = (
            session.query(Application)
            .filter(Application.status == "submitted", Application.is_live_submission.is_(True))
            .order_by(Application.applied_at.desc())
            .all()
        )
        digest["date_myt"] = myt_date
        digest["submitted_applications"] = [
            {
                "app_id": a.id,
                "company": a.company.name if a.company else "",
                "title": a.opportunity.title if a.opportunity else "",
                "country": a.opportunity.country if a.opportunity else "",
                "channel": a.submission_channel,
                "application_type": (a.confirmation_evidence_json or {}).get("application_type", "advertised_vacancy") if isinstance(a.confirmation_evidence_json, dict) else "advertised_vacancy",
                "execution_origin": (a.confirmation_evidence_json or {}).get("execution_origin", "interactive") if isinstance(a.confirmation_evidence_json, dict) else "interactive",
                "confirmation_id": a.official_confirmation_id,
                "applied_at_myt": (a.applied_at + _td(hours=8)).strftime("%Y-%m-%d %H:%M MYT") if a.applied_at else None,
            }
            for a in live_apps
        ]
        out_path = settings.logs_dir / f"daily_executive_report_{myt_date}.json"
        out_path.write_text(json.dumps(digest, indent=2) + "\n")

        # Prepare Markdown report for Gmail delivery with complete separated metrics in Malaysia Time (MYT)
        md_lines = [
            f"# Daily Executive Recruitment Report ({myt_date} · 20:00 MYT)",
            "",
            "## Production Metrics (Auditable Breakdown — Malaysia Time MYT)",
            f"- **Verified Live Submissions Today (MYT {myt_date}) / Rolling 24h / Cumulative:** {digest['live_submitted_today_myt']} / {digest.get('rolling_24h_submissions', 0)} ({digest.get('apps_per_hour_24h', 0.0)} apps/hr) / {digest['live_submitted_total']}",
            f"- **Advertised-Vacancy Applications:** {digest['advertised_vacancy_submissions']} | **Expressions of Interest (EOI):** {digest['expression_of_interest_submissions']}",
            f"- **Autonomous (Verified Unattended):** {digest['unattended_submissions']} ({digest['unattended_advertised_submissions']} advertised) | **Confirmed Interactive:** {digest['interactive_submissions']} | **Unlabeled-Origin Portal Runs:** {digest.get('unlabeled_origin_submissions', 0)}",
            f"- **Confirmed Portal Submissions:** {digest['portal_confirmed_submissions']} (LinkedIn: {digest.get('linkedin_submissions', 0)} | JobStreet: {digest.get('jobstreet_submissions', 0)} | Other: {digest.get('other_portal_submissions', 0)})",
            f"- **Direct-Email Dispatches (No Known Bounce — Not Employer Receipt Proof):** {digest['email_dispatched_no_bounce']} ({digest.get('email_share_pct', 0.0)}% email-first share)",
            f"- **Failed Deliveries (Bounced/NDR):** {digest['delivery_failures']}",
            f"- **Employer Acknowledgments / Portal Confirmations:** {digest['employer_acknowledgments']}",
            f"- **Genuine Recruiter Responses / Interviews / Offers / Rejections:** {digest['genuine_recruiter_responses']} / {digest['interviews']} / {digest['offers']} / {digest['rejections']}",
            f"- **Verified Executable Queue (`ready_to_submit`, 0 blockers):** {digest['ready_to_submit_packages']} (Email-Ready: {digest.get('email_ready_queue', 0)} | Portal-Ready: {digest.get('portal_ready_queue', 0)})",
            f"- **Eligible Vacancies Tracked:** {digest['eligible_opportunities']} (of {digest['total_opportunities']} total)",
            f"- **Gmail Status:** `{digest['gmail_status']}`",
            "",
            f"## All Verified Live Submissions ({len(digest['submitted_applications'])} Total)",
        ]
        if digest["submitted_applications"]:
            for sa in digest["submitted_applications"]:
                md_lines.append(
                    f"- `#{sa['app_id']}` **{sa['company']}** — {sa['title']} ({sa['country']}) | `{sa['channel']}` | `{sa['application_type']}` | `{sa['execution_origin']}` | {sa['applied_at_myt']} | Receipt: `{sa['confirmation_id']}`"
                )
        else:
            md_lines.append("- None yet.")
        md_path = settings.logs_dir / f"daily_executive_report_{myt_date}.md"
        md_path.write_text("\n".join(md_lines) + "\n")

        sent_marker = settings.logs_dir / f"daily_executive_report_{myt_date}.sent.json"
        if sent_marker.exists():
            return {"report_path": str(out_path), "gmail_dispatch": "already_sent_today_duplicate_prevented", **digest}

        gmail_dispatch = "archived_locally_standalone_oauth_not_configured"
        profile = load_or_seed_profile()
        to_email = (profile.get("contact") or {}).get("email")
        sub = f"Recruitment Manager Daily Executive Report · {myt_date} (20:00 MYT)"
        if to_email and check_standalone_oauth_status()["configured"]:
            oauth_res = send_email_via_standalone_oauth(to_email, sub, "\n".join(md_lines) + "\n")
            if oauth_res.get("ok"):
                gmail_dispatch = f"sent_via_standalone_oauth:{oauth_res.get('gmail_message_id')}"
                sent_marker.write_text(json.dumps({"sent_at": datetime.now(timezone.utc).isoformat(), "dispatch": gmail_dispatch}, indent=2))
            else:
                gmail_dispatch = f"standalone_oauth_error:{oauth_res.get('error')}"
        elif to_email and shutil.which("gmail"):
            cmd = ["gmail", "mutate", "send", "--to", to_email, "--subject", sub, "--md", "--body-file", str(md_path)]
            res = subprocess.run(cmd, capture_output=True, text=True, timeout=20, check=False)
            if res.returncode == 0:
                gmail_dispatch = "sent_via_session_gmail_plugin"
                sent_marker.write_text(json.dumps({"sent_at": datetime.now(timezone.utc).isoformat(), "dispatch": gmail_dispatch}, indent=2))
            else:
                dr = subprocess.run(
                    ["gmail", "mutate", "create-draft", "--to", to_email, "--subject", sub, "--md", "--body-file", str(md_path)],
                    capture_output=True, text=True, timeout=20, check=False,
                )
                gmail_dispatch = "drafted_via_session_gmail_plugin" if dr.returncode == 0 else f"gmail_skipped:{(res.stderr or res.stdout)[:120]}"

        return {"report_path": str(out_path), "gmail_dispatch": gmail_dispatch, **digest}


def main() -> None:
    parser = argparse.ArgumentParser(description="Recruitment Manager Autonomous Worker")
    parser.add_argument("command", choices=["tick", "daemon", "status", "backup", "daily-report"], default="tick", nargs="?")
    parser.add_argument("--max-prepare", type=int, default=4)
    parser.add_argument("--max-submit", type=int, default=3)
    parser.add_argument("--interval", type=int, default=settings.worker_poll_interval_seconds)
    parser.add_argument("--no-discovery", action="store_true")
    parser.add_argument("--jobspy", action="store_true")
    args = parser.parse_args()

    if args.command == "tick":
        out = run_worker_tick(
            max_prepare=args.max_prepare,
            max_submit=args.max_submit,
            run_discovery=not args.no_discovery,
            include_jobspy=args.jobspy,
        )
        print(json.dumps(out, indent=2, default=str))
    elif args.command == "daily-report":
        print(json.dumps(run_daily_report(), indent=2, default=str))
    elif args.command == "backup":
        path = create_local_backup()
        print(f"Backup created: {path}")
    elif args.command == "status":
        with get_session() as session:
            st = ensure_employee_state(session)
            print(json.dumps({
                "employee_name": st.employee_name,
                "status": st.status,
                "current_task": st.current_task,
                "daily_target": st.daily_target,
                "last_heartbeat_at": st.last_heartbeat_at.isoformat() if st.last_heartbeat_at else None,
                "timer_active": st.timer_active,
                "background_healthy": st.background_healthy,
            }, indent=2))
    elif args.command == "daemon":
        while True:
            try:
                run_worker_tick(max_prepare=args.max_prepare, max_submit=args.max_submit, run_discovery=True)
            except Exception as exc:
                print(f"[worker] unhandled error: {exc}", flush=True)
            time.sleep(max(60, args.interval))


if __name__ == "__main__":
    main()
