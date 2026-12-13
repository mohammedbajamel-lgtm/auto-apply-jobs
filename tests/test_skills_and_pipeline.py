"""Comprehensive acceptance tests covering all critical Recruitment Manager execution skills."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from recruitment_manager.ats.registry import ATS_TEMPLATES, detect_ats_type, seed_ats_mappings
from recruitment_manager.db import Base
from recruitment_manager.discovery import _save_raw_job, canonicalize_url, compute_dedup_fingerprint
from recruitment_manager.documents import generate_application_documents
from recruitment_manager.eligibility import evaluate_opportunity
from recruitment_manager.executor import (
    detect_official_confirmation,
    ensure_unique_application,
    execute_loopback_ats_submission,
    run_preflight_validation,
)
from recruitment_manager.gmail_client import build_daily_executive_digest, classify_recruiter_email, ingest_recruiter_message
from recruitment_manager.models import EmployeeTask
from recruitment_manager.profile import get_public_safe_profile, load_or_seed_profile, update_applicant_contact
from recruitment_manager.qa import qa_and_autocorrect_document, validate_png_media
from recruitment_manager.recovery import classify_failure, record_recovery_outcome
from recruitment_manager.vault import LocalVault
from recruitment_manager.worker import recover_crashed_tasks


@pytest.fixture()
def db_session(tmp_path: Path):
    eng = create_engine(f"sqlite:///{tmp_path / 'test.db'}", future=True)
    Base.metadata.create_all(bind=eng)
    Session = sessionmaker(bind=eng, autoflush=False, autocommit=False, expire_on_commit=False)
    s = Session()
    try:
        yield s
        s.commit()
    finally:
        s.close()


def test_skill_library_structure_and_65_capabilities():
    root = Path(__file__).resolve().parent.parent
    skills_dir = root / ".agents" / "skills"
    skill_files = list(skills_dir.glob("*/SKILL.md"))
    assert len(skill_files) >= 12
    required_sections = [
        "## Purpose",
        "## Input Requirements",
        "## Execution Instructions",
        "## Available Tools",
        "## Expected Output",
        "## Security Boundaries",
        "## Failure Handling",
        "## Recovery Procedures",
        "## Acceptance Tests",
        "## Production Evidence Requirements",
    ]
    for sf in skill_files:
        text = sf.read_text()
        assert text.startswith("---\nname:")
        for sec in required_sections:
            assert sec in text, f"{sf} missing {sec}"
    matrix = (root / "SKILL_CAPABILITY_MATRIX.md").read_text()
    for i in range(1, 66):
        assert f"| {i} |" in matrix, f"Capability #{i} missing from SKILL_CAPABILITY_MATRIX.md"


def test_discovery_and_deduplication(db_session):
    clean = canonicalize_url("https://boards.greenhouse.io/cloudflare/jobs/12345?utm_source=linkedin&gh_src=abc")
    assert clean == "https://boards.greenhouse.io/cloudflare/jobs/12345"

    raw = {
        "company_name": "Cloudflare",
        "title": "Cloud Security Engineer",
        "requisition_id": "CF-991",
        "location": "Berlin, Germany",
        "ats_type": "greenhouse",
        "official_apply_url": "https://boards.greenhouse.io/cloudflare/jobs/991?utm_medium=social",
        "source_name": "greenhouse:cloudflare",
        "description_text": "AWS IAM, GuardDuty, Terraform, Python, visa sponsorship provided, EUR 75,000 - 95,000.",
    }
    created1, opp1 = _save_raw_job(db_session, raw)
    created2, opp2 = _save_raw_job(db_session, raw)
    assert created1 is True
    assert created2 is False
    assert opp1.id == opp2.id
    assert compute_dedup_fingerprint("cloudflare", "CF-991", "Cloud Security Engineer", "Germany") == opp1.dedup_fingerprint


def test_eligibility_and_sponsorship(db_session):
    _, opp_good = _save_raw_job(
        db_session,
        {
            "company_name": "Saudi Cloud Corp",
            "title": "AWS Cloud Security Engineer",
            "requisition_id": "KSA-101",
            "location": "Riyadh, Saudi Arabia",
            "official_apply_url": "https://jobs.smartrecruiters.com/SaudiCloud/KSA-101",
            "source_name": "smartrecruiters:saudicloud",
            "description_text": "AWS Security Specialty, GuardDuty, KMS, IAM, Terraform, Python, NCA ECC compliance, visa sponsorship included. SAR 240,000 - 300,000.",
        },
    )
    res_good = evaluate_opportunity(opp_good)
    assert res_good["status"] == "eligible"
    assert res_good["eligibility_score"] >= 75.0
    assert res_good["visa_sponsorship"] == "sponsored"
    assert res_good["cv_strategy"] == "saudi_arabia_gcc"

    _, opp_bad = _save_raw_job(
        db_session,
        {
            "company_name": "Defense US Corp",
            "title": "Cloud Security Engineer",
            "requisition_id": "US-999",
            "location": "Virginia, United States",
            "official_apply_url": "https://boards.greenhouse.io/defense/jobs/999",
            "source_name": "greenhouse:defense",
            "description_text": "Must be a U.S. citizen with active Top Secret clearance. Unable to sponsor visas.",
        },
    )
    res_bad = evaluate_opportunity(opp_bad)
    assert res_bad["status"] == "ineligible"


def test_profile_vault_and_credential_masking(tmp_path: Path):
    vault = LocalVault(vault_dir=tmp_path / "vault")
    profile = load_or_seed_profile(vault)
    assert profile["full_name"] == "Alex Rivera"
    assert len(profile["active_certifications"]) == 8

    update_applicant_contact(email="applicant@example.com", phone="+60123456789", vault=vault)
    safe = get_public_safe_profile(vault)
    assert safe["contact"]["email"] == "applicant@example.com"
    assert "phone" not in safe["contact"]
    assert safe["contact"]["phone_masked"].startswith("+601")

    ref = vault.store_account_credential("workday:test", "myworkdayjobs.com", "applicant@example.com", "SuperSecret!123")
    assert vault.has_account_credential(ref)
    raw_bytes = (tmp_path / "vault" / "recruitment_credentials.enc").read_bytes()
    assert b"SuperSecret!123" not in raw_bytes


def test_document_generation_and_auto_qa(db_session):
    _, opp = _save_raw_job(
        db_session,
        {
            "company_name": "Elastic",
            "title": "Cloud Detection & Security Engineer",
            "requisition_id": "EL-2026",
            "location": "Frankfurt, Germany",
            "official_apply_url": "https://boards.greenhouse.io/elastic/jobs/2026",
            "source_name": "greenhouse:elastic",
            "description_text": "AWS, GuardDuty, EventBridge, Lambda, Python, Terraform, SIEM, Threat Modeling, GDPR.",
        },
    )
    evaluate_opportunity(opp)
    cv_doc, cl_doc = generate_application_documents(db_session, opp)
    cv_doc, cv_qa, _ = qa_and_autocorrect_document(db_session, cv_doc, opp)
    cl_doc, cl_qa, _ = qa_and_autocorrect_document(db_session, cl_doc, opp)
    assert cv_qa["qa_passed"] is True
    assert cv_qa["qa_score"] >= 85.0
    assert cl_qa["qa_passed"] is True
    assert cl_qa["qa_score"] >= 85.0
    assert cv_doc.page_count <= 2
    assert cl_doc.page_count == 1


def test_media_guard_detects_truncated_png(tmp_path: Path):
    bad_png = tmp_path / "truncated.png"
    bad_png.write_bytes(b"\x89PNG\r\n\x1a\n" + b"0" * 100)
    ok, reason = validate_png_media(bad_png)
    assert ok is False
    assert reason == "truncated_missing_iend"


def test_ats_registry_and_route_qualification(db_session):
    created = seed_ats_mappings(db_session)
    assert created == len(ATS_TEMPLATES)
    assert detect_ats_type("https://boards.greenhouse.io/datadog/jobs/123") == "greenhouse"
    assert detect_ats_type("https://wd3.myworkdayjobs.com/en-US/Company/job/123") == "workday"
    assert detect_ats_type("https://jobs.ashbyhq.com/vanta/abc") == "ashby"
    assert detect_ats_type("https://jobs.smartrecruiters.com/Visa/123") == "smartrecruiters"
    assert detect_ats_type("https://jobs.lever.co/company/abc") == "lever"


def test_preflight_duplicate_guard_and_checkpoint_loopback(db_session):
    _, opp = _save_raw_job(
        db_session,
        {
            "company_name": "Loopback ATS Demo",
            "title": "AWS Security Automation Engineer",
            "requisition_id": "LB-001",
            "location": "Remote",
            "remote": True,
            "official_apply_url": "https://boards.greenhouse.io/loopback/jobs/1",
            "source_name": "loopback:fixture",
            "description_text": "AWS, GuardDuty, Lambda, Terraform, Python, Cloud Security.",
        },
    )
    evaluate_opportunity(opp)
    cv_doc, cl_doc = generate_application_documents(db_session, opp)
    qa_and_autocorrect_document(db_session, cv_doc, opp)
    qa_and_autocorrect_document(db_session, cl_doc, opp)

    app1, created1 = ensure_unique_application(db_session, opp)
    app2, created2 = ensure_unique_application(db_session, opp)
    assert created1 is True
    assert created2 is False
    assert app1.id == app2.id

    run_preflight_validation(db_session, app1, cv_doc, cl_doc)
    res1 = execute_loopback_ats_submission(
        db_session,
        app1,
        "Thank you for applying! Your application confirmation ID: GH-882910.",
        http_status=200,
    )
    assert res1["status"] == "submitted_fixture"
    assert res1["confirmation_id"] == "GH-882910"
    assert app1.is_live_submission is False  # Never inflates live KPI

    # Duplicate submit blocked
    res2 = execute_loopback_ats_submission(db_session, app1, "Thank you for applying!", http_status=200)
    assert res2["status"] == "duplicate_prevented"

    ok_conf, ref_id = detect_official_confirmation("We have received your application. Reference #REF-554433", "greenhouse")
    assert ok_conf is True
    assert ref_id == "REF-554433"


def test_worker_crash_recovery_and_blocker_classification(db_session):
    stale = EmployeeTask(
        task_type="prepare",
        title="Interrupted CV generation",
        status="in_progress",
        leased_at=datetime.now(timezone.utc) - timedelta(minutes=30),
    )
    db_session.add(stale)
    db_session.flush()
    recovered = recover_crashed_tasks(db_session)
    assert recovered == 1
    assert stale.status == "queued"

    sig, cat, _ = classify_failure("Cloudflare Turnstile CAPTCHA detected")
    assert cat == "applicant_only_gate"
    rec = record_recovery_outcome(db_session, "HTTP 429 rate limit exceeded", succeeded=True)
    assert rec.error_category == "quota_limit"
    assert rec.success_count == 1


def test_gmail_classification_and_executive_digest(db_session):
    cls1, act1 = classify_recruiter_email("Interview Invitation — Cloud Security Engineer", "Please pick a slot via Calendly")
    assert cls1 == "interview" and act1 is True
    cls2, act2 = classify_recruiter_email("Online Technical Assessment", "Complete your HackerRank coding challenge")
    assert cls2 == "assessment" and act2 is True
    cls3, act3 = classify_recruiter_email("Formal Job Offer — Cloud Security", "We are pleased to offer you the position")
    assert cls3 == "offer" and act3 is True
    cls4, act4 = classify_recruiter_email("Update on your application", "Unfortunately we are not moving forward")
    assert cls4 == "rejection" and act4 is False

    msg = ingest_recruiter_message(
        db_session,
        gmail_message_id="msg-test-001",
        sender_email="recruiting@cloudflare.com",
        subject="Interview Invitation",
        snippet="We would like to schedule an interview.",
    )
    assert msg.classification == "interview"
    digest = build_daily_executive_digest(db_session)
    assert "daily_target" in digest and "live_submitted_today" in digest


def test_playwright_encrypted_session_persistence(tmp_path: Path):
    from recruitment_manager.browser_engine import (
        ensure_browser_env,
        load_encrypted_storage_state,
        save_encrypted_storage_state,
    )

    ensure_browser_env()
    vault = LocalVault(vault_dir=tmp_path / "vault")
    sample_state = {"cookies": [{"name": "session_id", "value": "secret-cookie-xyz"}], "origins": []}
    save_encrypted_storage_state("boards.greenhouse.io", sample_state, vault=vault)
    raw = (tmp_path / "vault" / "pw_session_boards_greenhouse_io.enc").read_bytes()
    assert b"secret-cookie-xyz" not in raw
    loaded = load_encrypted_storage_state("boards.greenhouse.io", vault=vault)
    assert loaded == sample_state


def test_saudi_priority_employers_and_nationality_restrictions(db_session):
    from recruitment_manager.discovery import SAUDI_PRIORITY_EMPLOYERS, seed_saudi_priority_employers
    from recruitment_manager.models import Company

    added = seed_saudi_priority_employers(db_session)
    assert added == len(SAUDI_PRIORITY_EMPLOYERS)
    assert added >= 16
    names = {c.name for c in db_session.query(Company).filter(Company.country == "Saudi Arabia").all()}
    for required in ("Saudi Aramco", "stc", "solutions by stc", "sirar by stc", "SITE (Saudi Information Technology Company)", "Elm", "HUMAIN", "Mozn", "SDAIA", "NEOM", "Foodics", "Tamara"):
        assert required in names

    _, opp_saudi_only = _save_raw_job(
        db_session,
        {
            "company_name": "Lucidya",
            "title": "DevOps Engineer (Saudi Only)",
            "requisition_id": "LUC-SA-1",
            "location": "Riyadh, Saudi Arabia",
            "ats_type": "workable",
            "official_apply_url": "https://apply.workable.com/j/FAE968EB43/apply",
            "source_name": "workable:lucidya",
            "description_text": "DevOps Engineer (Saudi Only) working on AWS and Kubernetes in Riyadh.",
        },
    )
    res_sa = evaluate_opportunity(opp_saudi_only)
    assert res_sa["status"] == "ineligible"
    assert res_sa["operational_classification"] == "ineligible_nationality_restriction"


def test_standalone_gmail_oauth_honesty_and_profile_states(tmp_path: Path):
    from recruitment_manager.gmail_oauth import check_standalone_oauth_status

    st = check_standalone_oauth_status()
    assert "status" in st
    assert "unattended_capable" in st

    vault = LocalVault(vault_dir=tmp_path / "vault_opt")
    prof = load_or_seed_profile(vault)
    statuses = {p["platform"]: p["status"] for p in prof.get("platform_optimization_status", [])}
    assert statuses["LinkedIn"] == "improvements_prepared"
    assert statuses["GitHub Portfolio"] == "improvements_prepared"
    assert statuses["Account 2 Encrypted Profile Vault"] == "changes_verified"


def test_calibrated_qa_v3_and_permanent_recruitment_memory(db_session):
    from recruitment_manager.memory import get_memory_summary, seed_verified_recruitment_memory

    added = seed_verified_recruitment_memory(db_session)
    assert added >= 8
    mem = get_memory_summary(db_session)
    assert mem["total_records"] >= 8
    assert "successful_route" in mem["by_category"]
    assert "encountered_blocker" in mem["by_category"]

    _, opp = _save_raw_job(
        db_session,
        {
            "company_name": "Saudi Cloud Shield",
            "title": "AWS Cloud Security Engineer",
            "requisition_id": "SCS-QA-1",
            "location": "Riyadh, Saudi Arabia",
            "official_apply_url": "https://apply.workable.com/j/SCSQA1/apply",
            "source_name": "workable:scs",
            "description_text": "AWS Certified Security Specialty, GuardDuty, IAM, KMS, Terraform, Python, NCA ECC, visa sponsorship.",
        },
    )
    evaluate_opportunity(opp)
    cv_doc, cl_doc = generate_application_documents(db_session, opp)
    cv_doc, cv_qa, _ = qa_and_autocorrect_document(db_session, cv_doc, opp)
    assert cv_qa["review_pass"] == "independent_substantive_calibrated_v3"
    assert cv_qa["qa_passed"] is True
    # Calibrated score must be realistic (never blindly rubber-stamped 100.0)
    assert 80.0 <= cv_qa["qa_score"] <= 97.5
    assert "rubric_breakdown" in cv_qa


def test_v3_throughput_cv_library_salary_and_followups(tmp_path: Path, db_session, monkeypatch):
    from recruitment_manager.config import settings
    from recruitment_manager import cv_library
    from recruitment_manager.cv_library import CANONICAL_CV_VARIANTS, import_cv_collection
    from recruitment_manager.followup_interview import classify_document_request
    from recruitment_manager.salary_intel import get_salary_guidance, list_all_salary_benchmarks

    # Isolate CV intelligence index from production ~/.local/share/auto-apply-jobs/state/
    monkeypatch.setattr(cv_library, "CV_LIBRARY_FILE", tmp_path / "cv_intelligence_library.json")

    # 1. No artificial 10-app daily cap
    assert settings.daily_application_target >= 100
    assert settings.enforce_hard_daily_cap is False
    assert len(CANONICAL_CV_VARIANTS) == 18

    # 2. Read-only recursive CV Intelligence Library import & contradiction detection
    cv_dir = tmp_path / "sample_cvs"
    cv_dir.mkdir()
    sample_cv = cv_dir / "Alex_Cloud_Security_Engineer.md"
    sample_cv.write_text(
        "# Alex Rivera — Cloud Security Engineer\n"
        "AWS Certified Security – Specialty, Terraform, Python, GuardDuty, IAM, KMS, CloudSec AI.\n"
        "MSc Computer Science UPM (3.80/4.00). Trained 362 learners across Cohort 1 & 2.\n"
        "Email: applicant@example.com | Phone: +60 123456789\n" * 4,
        encoding="utf-8",
    )
    res = import_cv_collection(cv_dir)
    assert res["ok"] is True
    assert res["total_files_analyzed"] == 1
    assert res["records"][0]["target_category"] == "Cloud Security Engineer"

    # 3. Country-specific salary intelligence (never binding)
    assert len(list_all_salary_benchmarks()) >= 10
    ksa = get_salary_guidance("Saudi Arabia", level="mid_level", optional_field=False)
    assert ksa["currency"] == "SAR"
    assert ksa["binding_commitment"] is False

    # 4. Document Request Guard (ordinary vs sensitive)
    assert classify_document_request("AWS Certifications")["auto_send_allowed"] is True
    assert classify_document_request("Passport Scan")["auto_send_allowed"] is False
