#!/usr/bin/env python3
"""Generates the consolidated Antigravity-native skill library covering all 65 required capabilities."""

from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SKILLS_DIR = ROOT / ".agents" / "skills"

SKILLS: list[dict] = [
    {
        "slug": "global-job-discovery-and-ats-feeds",
        "name": "global-job-discovery-and-ats-feeds",
        "capabilities": [1, 2, 3],
        "capability_names": [
            "1. Global job discovery",
            "2. Official company career discovery",
            "3. Recruitment platform integration",
        ],
        "description": "Discover current global, Saudi/GCC, German/European, and remote vacancies directly from official ATS JSON APIs (Greenhouse, Lever, Ashby, SmartRecruiters, Arbeitnow, Remotive) and bounded JobSpy searches.",
        "purpose": "Continuously replenish the Recruitment Manager queue with live, legitimate Cloud, Cybersecurity, DevSecOps, and AI Security roles from official company career boards.",
        "inputs": "- Target role keywords & regions from encrypted `applicant_profile.enc`\n- Official ATS company board slugs and public JSON endpoints\n- Deduplication index in `opportunities` table",
        "instructions": "1. Query official ATS board APIs (`boards-api.greenhouse.io`, `api.lever.co`, `api.ashbyhq.com`, `api.smartrecruiters.com`, `arbeitnow.com/api`, `remotive.com/api`) over IPv4 using `httpx` with strict timeouts.\n2. Optionally run bounded `python-jobspy` queries respecting rate limits.\n3. Extract official company name, canonical apply URL, requisition ID, location, salary text, and full job description.\n4. Persist normalized companies and new vacancies into SQLAlchemy without duplicating existing fingerprints.",
        "tools": "`recruitment_manager.discovery`, `httpx`, `beautifulsoup4`, `python-jobspy`, `tenacity`, SQLAlchemy DB",
        "expected_output": "Structured count of newly discovered, verified, and deduplicated `Opportunity` records written to DB with official apply URLs.",
        "security": "Respect robots.txt and rate limits; never scrape authenticated portals aggressively or bypass anti-bot protections.",
        "failure_handling": "Isolate failures per source adapter; log HTTP 429/5xx with bounded exponential backoff via `tenacity` and proceed to remaining sources.",
        "recovery": "Record transient source failures in `recovery_knowledge` and schedule next retry on the subsequent worker tick.",
        "acceptance_tests": "`pytest tests/test_skills_and_pipeline.py -k test_discovery_and_deduplication` verifies official URL canonicalization, requisition ID parsing, and duplicate prevention.",
        "production_evidence": "Real live vacancies stored in `opportunities` with non-empty official apply URLs, source timestamps, and `employee_activity_log` telemetry.",
    },
    {
        "slug": "vacancy-verification-and-deduplication",
        "name": "vacancy-verification-and-deduplication",
        "capabilities": [4, 5, 9, 10],
        "capability_names": [
            "4. Vacancy freshness verification",
            "5. Job description extraction",
            "9. Employer legitimacy verification",
            "10. Duplicate vacancy detection",
        ],
        "description": "Verify vacancy freshness, extract clean structured job descriptions, audit employer legitimacy, and eliminate cross-source duplicate listings.",
        "purpose": "Guarantee the autonomous employee never wastes preparation or submission effort on expired, spoofed, or duplicate job postings.",
        "inputs": "- Candidate `Opportunity` records\n- Official apply URL & company domain",
        "instructions": "1. Canonicalize URLs by stripping UTM/tracking query parameters.\n2. Compute deterministic SHA-256 fingerprint across normalized `(company_slug, requisition_id or normalized_title, country)`.\n3. Strip HTML cleanly via BeautifulSoup to extract structured requirements, skills, and deadline clues.\n4. Verify official HTTPS domain match against known ATS hostnames or verified corporate domain; mark closed/404/elapsed listings `expired`.",
        "tools": "`recruitment_manager.discovery`, `httpx`, `beautifulsoup4`, SQLAlchemy unique constraints",
        "expected_output": "Updated `freshness_status`, clean `description_text`, extracted `keywords_json`, `legitimacy_status`, and zero duplicate opportunity rows.",
        "security": "Reject unencrypted HTTP application forms, suspicious lookalike domains, or fee-charging recruitment scams.",
        "failure_handling": "On network timeout, retain `needs_recheck` rather than falsely deleting a live vacancy.",
        "recovery": "Re-verify `needs_recheck` URLs on the next tick with bounded retry count.",
        "acceptance_tests": "`pytest tests/test_skills_and_pipeline.py -k test_discovery_and_deduplication` confirms duplicate URLs with tracking params collapse to one record.",
        "production_evidence": "Verified `dedup_fingerprint` uniqueness constraint and freshness timestamps in `opportunities`.",
    },
    {
        "slug": "eligibility-sponsorship-and-compensation",
        "name": "eligibility-sponsorship-and-compensation",
        "capabilities": [6, 7, 8],
        "capability_names": [
            "6. Job eligibility matching",
            "7. Visa sponsorship assessment",
            "8. Salary and compensation research",
        ],
        "description": "Score vacancy eligibility against the verified applicant profile, assess visa/relocation sponsorship cues, and extract structured salary/compensation bands.",
        "purpose": "Prioritize highest-fit roles across Saudi Arabia, Germany, Europe, GCC, and Remote markets based strictly on verified skills, education, certifications, and sponsorship compatibility.",
        "inputs": "- Verified `applicant_profile.enc`\n- Clean `Opportunity` record (title, location, description, keywords)",
        "instructions": "1. Compute deterministic ATS keyword overlap between job requirements and verified applicant skills/certifications/projects.\n2. Detect hard disqualifiers (e.g., active US Secret/TS clearance required, explicit 'no visa sponsorship' for onsite EU/US roles).\n3. Classify visa sponsorship (`sponsored`, `remote_no_visa_needed`, `not_sponsored`, `unknown`).\n4. Extract published salary min/max/currency from text and assign `eligibility_status` (`eligible`, `stretch`, `ineligible`) + regional CV strategy.",
        "tools": "`recruitment_manager.eligibility`, `recruitment_manager.profile`",
        "expected_output": "`eligibility_status`, `eligibility_score` (0-100), `ats_keyword_score`, `visa_sponsorship`, `salary_text`, and itemized `eligibility_reasons_json`.",
        "security": "Never inflate applicant qualifications or ignore explicit citizenship/clearance restrictions.",
        "failure_handling": "When salary or sponsorship is unspecified, record `unknown` instead of guessing.",
        "recovery": "Re-score opportunities automatically whenever the encrypted applicant profile is updated.",
        "acceptance_tests": "`pytest tests/test_skills_and_pipeline.py -k test_eligibility_and_sponsorship` verifies clearance rejection, AWS/Cloud Security high scoring, and salary parsing.",
        "production_evidence": "Scored opportunities in DB with explicit reason breakdowns visible in Job Discovery and Overview.",
    },
    {
        "slug": "career-profile-and-portfolio-optimization",
        "name": "career-profile-and-portfolio-optimization",
        "capabilities": [11, 12, 13, 14, 19, 20],
        "capability_names": [
            "11. LinkedIn profile audit",
            "12. LinkedIn professional optimization",
            "13. Recruitment account optimization",
            "14. Professional portfolio optimization",
            "19. Professional certification verification",
            "20. Employment evidence verification",
        ],
        "description": "Audit and optimize LinkedIn, GitHub portfolio, recruitment accounts, active certifications, and employment evidence with strict provenance verification.",
        "purpose": "Keep applicant positioning sharp for Saudi, German, European, GCC, and Remote cloud/cybersecurity recruiters without ever fabricating claims.",
        "inputs": "- Encrypted `applicant_profile.enc`\n- Live public GitHub API metadata\n- Verified certification and academic provenance records",
        "instructions": "1. Inspect live public GitHub repos and verify architecture/README claims before citing them.\n2. Maintain separate classifications for active certifications, instructor accreditations, and training badges.\n3. Generate region-specific positioning recommendations in `PROFILE_OPTIMIZATION.md`.\n4. For platforms prohibiting automated edits (e.g., LinkedIn), output exact copy ready for manual update.",
        "tools": "`recruitment_manager.profile`, GitHub REST API (`curl -4` / `httpx`), `PROFILE_OPTIMIZATION.md`",
        "expected_output": "Audited encrypted profile with provenance tags and actionable recommendations in `PROFILE_OPTIMIZATION.md` and the Profile dashboard view.",
        "security": "Zero fabricated metrics, fake endorsements, or prohibited LinkedIn automation.",
        "failure_handling": "Mark unverified fields explicitly (`email_verified: false`, `phone_verified: false`) and surface only genuine missing inputs.",
        "recovery": "Fallback to last verified encrypted profile snapshot if external GitHub API is rate-limited.",
        "acceptance_tests": "`pytest tests/test_skills_and_pipeline.py -k test_profile_vault_and_masking` verifies encryption, provenance preservation, and phone masking.",
        "production_evidence": "Encrypted `applicant_profile.enc`, verified GitHub repo metadata, and `PROFILE_OPTIMIZATION.md`.",
    },
    {
        "slug": "ats-cv-and-cover-letter-generation",
        "name": "ats-cv-and-cover-letter-generation",
        "capabilities": [15, 16, 17, 18],
        "capability_names": [
            "15. ATS resume generation",
            "16. Job-specific resume tailoring",
            "17. Professional cover letter writing",
            "18. ATS keyword optimization",
        ],
        "description": "Generate job-specific, region-tailored, searchable ATS-compliant PDF resumes and executive cover letters using a unified commercial design system.",
        "purpose": "Produce bespoke, truthful, visually crisp PDF application documents tailored to each target employer, country strategy, and JD keyword profile.",
        "inputs": "- Verified `applicant_profile.enc`\n- Target `Opportunity` record (title, company, country, JD keywords, cv_strategy)",
        "instructions": "1. Select regional strategy (`saudi_arabia_gcc`, `germany_europe`, `international_remote`).\n2. Reorder and emphasize verified projects, certifications, and bullet points matching JD keywords without fabricating skills.\n3. Render vector-sharp, searchable A4 PDF CV (target 2 pages) and 1-page Cover Letter using ReportLab with unified typography and spacing tokens.\n4. Compute SHA-256 hash, page count, byte size, and persist versioned `DocumentRecord` outside the Git repo under `~/.local/share/auto-apply-jobs/documents/`.",
        "tools": "`recruitment_manager.documents`, `reportlab`, `pypdf`, `pymupdf`",
        "expected_output": "Searchable PDF files on disk + versioned `DocumentRecord` rows linked to the target opportunity.",
        "security": "Never send private applicant data or CVs to external third-party resume builder services.",
        "failure_handling": "Abort write via atomic temp-file swap if PDF rendering raises an exception.",
        "recovery": "Automatically trigger document regeneration with adjusted spacing/content if QA detects overflow or low keyword score.",
        "acceptance_tests": "`pytest tests/test_skills_and_pipeline.py -k test_document_generation_and_auto_qa` verifies searchable text extraction, valid PDF structure, SHA-256, and >=85 QA score.",
        "production_evidence": "Real job-specific PDFs generated for live discovered vacancies with verified `pypdf`/`pymupdf` checksums and QA scores.",
    },
    {
        "slug": "automatic-document-qa-and-correction",
        "name": "automatic-document-qa-and-correction",
        "capabilities": [38, 39, 46],
        "capability_names": [
            "38. Automatic quality assurance",
            "39. Automatic document correction",
            "46. Invalid media prevention",
        ],
        "description": "Run substantive automated PDF quality assurance, visual page rendering with atomic media-guard validation, and automatic defect correction loops.",
        "purpose": "Ensure zero broken PDFs, zero orphaned closing pages, zero fabricated claims, and zero corrupted/truncated PNG media enter model context or employer portals.",
        "inputs": "- Generated PDF `DocumentRecord` + target `Opportunity` + `applicant_profile.enc`",
        "instructions": "1. Validate `%PDF-` signature, `pypdf` readability, selectable character count, page count limits (CV <= 2 pages, Cover Letter == 1 page), and byte size (< 5 MB).\n2. Check ATS keyword alignment, absence of placeholder text (`TBD`, `Lorem`, `N/A`), and absence of orphaned trailing pages (< 120 chars on final page).\n3. Render preview PNGs atomically via `pymupdf` (`fitz`) to temp files, verify PNG signature + `IEND` chunk + dimensions before rename.\n4. If score < 85 or layout fails, automatically apply corrective typography/condensation pass and increment document version.",
        "tools": "`recruitment_manager.qa`, `pypdf`, `pymupdf`",
        "expected_output": "Structured QA report (`qa_score`, `qa_passed`, checks breakdown) and corrected PDF version if defects were detected.",
        "security": "Quarantine malformed media immediately; never pass unvalidated images to AI tools.",
        "failure_handling": "Cap auto-correction at 2 iterations; if still failing, log exact defect and flag technical recovery task.",
        "recovery": "Keep previous valid document version intact until corrected file passes full QA.",
        "acceptance_tests": "`pytest tests/test_skills_and_pipeline.py -k test_media_guard_and_qa_correction` validates valid vs truncated PNG detection and PDF QA gating.",
        "production_evidence": "Persisted `qa_score`, `qa_passed=True`, and `qa_report_json` on every generated `DocumentRecord`.",
    },
    {
        "slug": "official-route-qualification-and-ats-mapping",
        "name": "official-route-qualification-and-ats-mapping",
        "capabilities": [21, 26, 27],
        "capability_names": [
            "21. Official application route qualification",
            "26. Dynamic application form interpretation",
            "27. ATS-specific field mapping",
        ],
        "description": "Qualify official employer submission routes and inspect/store reusable ATS field mappings for Workday, Greenhouse, Lever, SmartRecruiters, SAP SuccessFactors, Oracle Recruiting, Taleo, iCIMS, Ashby, Teamtailor, Recruitee, and company portals.",
        "purpose": "Standardize permitted form-handling logic across major ATS ecosystems while enforcing per-employer route verification.",
        "inputs": "- `Opportunity.official_apply_url`, `ats_type`, and existing `ats_mappings` table",
        "instructions": "1. Identify ATS platform from official URL host and HTML/API metadata.\n2. Verify the route is permitted (official ATS form or documented employer email; no CAPTCHA/anti-bot bypass).\n3. Inspect form field names, required flags, document upload inputs, and confirmation signals.\n4. Save reusable structural mappings in `ats_mappings` while requiring independent permission verification per new employer.",
        "tools": "`recruitment_manager.ats.registry`, `recruitment_manager.executor`, Antigravity `browser` subagent",
        "expected_output": "Qualified route specification + stored `AtsMapping` entry.",
        "security": "Never treat permission on Employer A as automatic permission on Employer B; reject unofficial aggregator redirects.",
        "failure_handling": "If route presents CAPTCHA/Turnstile or login-wall requiring human verification, classify as `applicant_only_gate` and proceed to next eligible job.",
        "recovery": "Refresh field mappings when selector drift is detected on a previously working ATS.",
        "acceptance_tests": "`pytest tests/test_skills_and_pipeline.py -k test_ats_registry_and_route_qualification` verifies classification across all 12+ ATS types.",
        "production_evidence": "Populated `ats_mappings` table with verified ATS schemas and route qualification logs.",
    },
    {
        "slug": "browser-navigation-and-session-reuse",
        "name": "browser-navigation-and-session-reuse",
        "capabilities": [22, 23, 24, 25, 41, 45],
        "capability_names": [
            "22. Browser navigation",
            "23. Authorized session reuse",
            "24. Recruitment account registration",
            "25. Secure credential management",
            "41. Self-healing browser workflows",
            "45. Session expiration recovery",
        ],
        "description": "Execute permitted browser navigation, authorized session reuse, account registration, encrypted credential storage, and self-healing recovery on session expiration or selector drift.",
        "purpose": "Enable reliable, secure interaction with official employer career portals without exposing credentials or bypassing access controls.",
        "inputs": "- Qualified portal URL, encrypted credential vault (`recruitment_credentials.enc`), and `RecruitmentAccount` records",
        "instructions": "1. Check `recruitment_accounts` for an existing verified account on the target `portal_domain`.\n2. Store any created account password strictly inside Fernet-encrypted `vault/recruitment_credentials.enc` (never in DB or UI).\n3. Use Antigravity's Chrome DevTools `browser` subagent for live interactive portal steps, verifying origin match before every fill.\n4. On expired session, detect login redirect cleanly, mark `session_health='expired'`, re-authenticate via permitted flow or escalate MFA/CAPTCHA to Action Required.",
        "tools": "`recruitment_manager.vault`, `RecruitmentAccount` model, Antigravity `browser` subagent",
        "expected_output": "Active verified portal session, zero plaintext credentials in DB/logs/UI, and logged `ApplicationEvent`.",
        "security": "Passwords never leave local encrypted vault; never appear in API responses, dashboard UI, Git commits, or prompts.",
        "failure_handling": "On MFA/CAPTCHA/email-verification challenge, pause that specific application in `applicant_action_required` and immediately continue other jobs.",
        "recovery": "Detect DOM selector drift, re-inspect semantic labels (`aria-label`, `<label for>`), log working mapping to `recovery_knowledge`.",
        "acceptance_tests": "`pytest tests/test_skills_and_pipeline.py -k test_credential_vault_never_exposes_passwords` verifies encrypted storage and API redaction.",
        "production_evidence": "`recruitment_accounts` table with masked emails, session health timestamps, and zero secret leakage.",
    },
    {
        "slug": "application-preflight-submission-and-reconciliation",
        "name": "application-preflight-submission-and-reconciliation",
        "capabilities": [28, 29, 30, 31, 32, 33, 34, 35],
        "capability_names": [
            "28. Truthful screening question completion",
            "29. Document upload",
            "30. Application preflight validation",
            "31. Authorized final submission",
            "32. Official confirmation detection",
            "33. Application receipt reconciliation",
            "34. Duplicate submission prevention",
            "35. Application checkpoint and resume",
        ],
        "description": "Complete truthful screening questions, upload verified PDFs, enforce preflight and duplicate guards, checkpoint before submit, detect official confirmations, and reconcile receipts.",
        "purpose": "Deliver verified, non-duplicated, evidence-backed job applications with crash-safe checkpoint/resume.",
        "inputs": "- `Application` record, QA-passed CV & Cover Letter `DocumentRecord`s, verified `applicant_profile.enc`",
        "instructions": "1. Enforce unique DB constraint on `opportunity_id` and check `applications` history to guarantee zero duplicate submissions.\n2. Run preflight gate: verified contact email & phone present, CV & Cover Letter `qa_passed=True`, valid official route, truthful screening answers grounded in vault.\n3. Persist `checkpoint_stage='pre_submit'` BEFORE clicking final submit or sending email.\n4. Capture official confirmation ID, confirmation text/URL, timestamp, and exact submitted file SHA-256 hashes.\n5. If interrupted mid-submit, enter `awaiting_confirmation` and reconcile via portal/Gmail before ever retrying.",
        "tools": "`recruitment_manager.executor`, `Application` & `ApplicationEvent` models, Antigravity `browser` subagent, `gmail_client`",
        "expected_output": "Verified `submitted` application with `official_confirmation_id`, `confirmation_evidence_json`, and immutable `ApplicationEvent` trail — OR exact `action_required_items` gate if applicant contact/consent is missing.",
        "security": "Never submit fabricated personal details; never retry an uncertain post-submit state without receipt reconciliation.",
        "failure_handling": "Checkpoint every stage so process crash resumes cleanly from last verified step.",
        "recovery": "Cross-check Gmail inbox and portal status for `awaiting_confirmation` records on startup.",
        "acceptance_tests": "`pytest tests/test_skills_and_pipeline.py -k test_preflight_duplicate_guard_and_checkpoint_loopback` verifies end-to-end loopback ATS submission, duplicate rejection, and checkpoint resume.",
        "production_evidence": "Real preflight reports, loopback fixture verification evidence, and live confirmation IDs once applicant contact credentials are imported.",
    },
    {
        "slug": "autonomous-employee-orchestration-and-recovery",
        "name": "autonomous-employee-orchestration-and-recovery",
        "capabilities": [36, 37, 40, 42, 43, 44, 47, 48],
        "capability_names": [
            "36. Persistent task planning",
            "37. Priority-based scheduling",
            "40. Intelligent blocker classification",
            "42. Provider quota management",
            "43. Context and token optimization",
            "44. Crash recovery",
            "47. Autonomous background execution",
            "48. Operational performance auditing",
        ],
        "description": "Operate the persistent Recruitment Manager daemon with priority queues, quota-aware scheduling, structured local memory, crash recovery, blocker classification, and systemd unattended execution.",
        "purpose": "Keep genuine recruitment work moving continuously across desktop closures and restarts while minimizing token/RAM usage and escalating only true applicant-only blockers.",
        "inputs": "- `employee_tasks`, `employee_state`, `recovery_knowledge`, systemd user timer/service",
        "instructions": "1. On startup, recover any stale `in_progress` tasks from crashed PIDs back to `queued` and record a crash-recovery event.\n2. Allocate top priority to ready applications, followed by document preparation/QA, Gmail monitoring, and new job discovery when queue < target.\n3. Update `employee_state` heartbeat, real state, employer, job title, and `productive_work_active` flag from actual DB transactions.\n4. Classify every error into `technical_transient`, `technical_permanent`, `quota_limit`, or `applicant_only_gate`; auto-heal technical errors and isolate blocked jobs.\n5. Use structured SQLAlchemy queries rather than reloading raw chat histories.",
        "tools": "`recruitment_manager.worker`, `recruitment_manager.recovery`, `systemd --user`, `psutil`",
        "expected_output": "Continuous healthy worker heartbeats, completed priority tasks, real `employee_activity_log` entries, and `system_health_snapshots`.",
        "security": "Operate exclusively on Antigravity Account 2; zero unauthorized external API spend.",
        "failure_handling": "Bounded retry limit (`max_retries=3`) with exponential backoff; never loop infinitely on a broken task.",
        "recovery": "Systemd `Restart=on-failure` + startup lease recovery + `recovery_knowledge` lookup.",
        "acceptance_tests": "`pytest tests/test_skills_and_pipeline.py -k test_worker_crash_recovery_and_blocker_classification` verifies stale lease recovery and error classification.",
        "production_evidence": "Active `systemctl --user` worker timer/service logs and real timestamped heartbeats in `employee_state`.",
    },
    {
        "slug": "gmail-monitoring-and-executive-reporting",
        "name": "gmail-monitoring-and-executive-reporting",
        "capabilities": [49, 50, 51, 52, 53, 54, 55, 56],
        "capability_names": [
            "49. Gmail application submission",
            "50. Gmail response monitoring",
            "51. Recruiter communication",
            "52. Interview invitation detection",
            "53. Assessment invitation detection",
            "54. Offer and rejection detection",
            "55. Professional follow-up management",
            "56. Daily executive reporting",
        ],
        "description": "Manage authorized Gmail API submissions, recruiter inbox monitoring, thread correlation, interview/assessment/offer/rejection classification, follow-up tracking, and daily executive reports.",
        "purpose": "Ensure every employer email reply is detected, linked to its application record, classified accurately, and surfaced in the Recruiter Inbox and daily report.",
        "inputs": "- Encrypted Google Desktop OAuth credentials (`gmail_oauth.enc`)\n- Active `Application` records and employer domains",
        "instructions": "1. Authenticate via `google-auth-oauthlib` Desktop OAuth flow and store refresh token encrypted in vault.\n2. Poll Gmail API for threads matching employer domains or application references.\n3. Classify messages deterministically into `interview`, `assessment`, `offer`, `rejection`, `confirmation`, `recruiter_reply`, or `follow_up`.\n4. Correlate to `applications.id`, advance stage when verified (e.g., `interview`, `offer`, `rejected`), and generate daily executive digest.",
        "tools": "`recruitment_manager.gmail_client`, `google-api-python-client`, `google-auth`",
        "expected_output": "Correlated `RecruiterMessage` rows, updated `Application` stages, and daily executive summary JSON/Markdown.",
        "security": "Minimum required OAuth scopes; tokens encrypted at rest outside Git; never auto-send unapproved recruiter emails.",
        "failure_handling": "When OAuth JSON is not yet present on Account 2, report `oauth_not_configured` clearly in System Health and create one consolidated Action Required item.",
        "recovery": "Automatically refresh expired access tokens; on revoked refresh token, flag `oauth_reauth_required` cleanly.",
        "acceptance_tests": "`pytest tests/test_skills_and_pipeline.py -k test_gmail_classification_and_executive_digest` verifies accurate classification of interview, assessment, offer, and rejection emails.",
        "production_evidence": "Verified classifier tests, executive digest output, and live Gmail sync status in System Health.",
    },
    {
        "slug": "saas-dashboard-ui-ux-and-accessibility-qa",
        "name": "saas-dashboard-ui-ux-and-accessibility-qa",
        "capabilities": [57, 58, 59, 60, 61, 62, 63, 64, 65],
        "capability_names": [
            "57. Professional UI/UX design",
            "58. Responsive dashboard development",
            "59. Data visualization",
            "60. Accessible interface development",
            "61. Live activity widget development",
            "62. Frontend performance optimization",
            "63. Secure dashboard access",
            "64. Automated frontend testing",
            "65. Visual regression testing",
        ],
        "description": "Design, build, secure, and visually/accessibility-test the commercial SaaS Recruitment Dashboard with live employee widget, Light/Dark themes, English LTR & Arabic RTL, and responsive layouts.",
        "purpose": "Deliver an executive-grade recruitment cockpit backed 100% by real DB telemetry, verified across Desktop, iPad, Mobile, LTR/RTL, Dark/Light, and WCAG accessibility checks.",
        "inputs": "- FastAPI backend endpoints (`/api/*`)\n- React + TypeScript + Tailwind + TanStack Table/Query + Recharts + Lucide + Motion frontend",
        "instructions": "1. Enforce restrained commercial SaaS design tokens (clean typography, clear hierarchy, no excessive gradients or fake animations).\n2. Implement full English LTR and Arabic RTL (`dir='rtl'`) translations plus Dark/Light themes.\n3. Bind dashboard strictly to `127.0.0.1` with secure document streaming and zero password exposure.\n4. Run production Vite build + `axe-core` accessibility audit + live visual QA across Desktop, iPad, Mobile, Dark/Light, and Arabic RTL via Antigravity `browser` subagent; capture screenshots and fix any layout defect immediately.",
        "tools": "React 19, Vite, Tailwind CSS, TanStack Table/Query, Recharts, Lucide, Motion, `axe-core`, Antigravity `browser` subagent",
        "expected_output": "Zero-error production frontend bundle served by FastAPI, verified visual screenshots, and passing accessibility & functional tests.",
        "security": "Loopback binding (`127.0.0.1`), path-traversal-proof document downloads by ID only, zero secret fields in JSON serializers.",
        "failure_handling": "Show clear loading, empty, and API error states on every view without crashing.",
        "recovery": "Auto-refetch via TanStack Query with exponential backoff when backend restarts.",
        "acceptance_tests": "`npm run build`, FastAPI API test suite (`pytest tests/test_api.py`), and live multi-viewport/RTL/theme visual QA with `browser` subagent.",
        "production_evidence": "Running `recruitment-dashboard.service` on `http://127.0.0.1:8780` with captured visual QA screenshots across viewports and themes.",
    },
]


def main() -> None:
    SKILLS_DIR.mkdir(parents=True, exist_ok=True)
    matrix_rows: list[str] = []

    for s in SKILLS:
        folder = SKILLS_DIR / s["slug"]
        folder.mkdir(parents=True, exist_ok=True)
        caps_md = "\n".join(f"- {c}" for c in s["capability_names"])
        content = f"""---
name: {s['name']}
description: {s['description']}
---

# {s['name']}

## Covered Mandatory Capabilities
{caps_md}

## Purpose
{s['purpose']}

## Input Requirements
{s['inputs']}

## Execution Instructions
{s['instructions']}

## Available Tools
{s['tools']}

## Expected Output
{s['expected_output']}

## Security Boundaries
{s['security']}

## Failure Handling
{s['failure_handling']}

## Recovery Procedures
{s['recovery']}

## Acceptance Tests
{s['acceptance_tests']}

## Production Evidence Requirements
{s['production_evidence']}
"""
        (folder / "SKILL.md").write_text(content)
        for cap in s["capability_names"]:
            num, title = cap.split(". ", 1)
            matrix_rows.append(
                f"| {num} | {title} | `{s['name']}` | `.agents/skills/{s['slug']}/SKILL.md` | `{s['acceptance_tests']}` |"
            )

    matrix_rows.sort(key=lambda r: int(r.split("|")[1].strip()))
    matrix_doc = "\n".join([
        "# Agent Skill Capability Matrix (All 65 Required Capabilities)",
        "",
        f"Verified Antigravity discovery path: `.agents/skills/<skill-name>/SKILL.md` (total consolidated skills: **{len(SKILLS)}**, covering **65 / 65** mandatory capabilities).",
        "",
        "| # | Mandatory Capability | Consolidated Skill | Skill File | Acceptance Test |",
        "|---|---|---|---|---|",
        *matrix_rows,
        "",
    ])
    (ROOT / "SKILL_CAPABILITY_MATRIX.md").write_text(matrix_doc)
    print(f"Generated {len(SKILLS)} Antigravity skills covering {len(matrix_rows)} capabilities.")


if __name__ == "__main__":
    main()
