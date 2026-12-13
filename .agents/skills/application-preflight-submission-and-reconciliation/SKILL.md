---
name: application-preflight-submission-and-reconciliation
description: Complete truthful screening questions, upload verified PDFs, enforce preflight and duplicate guards, checkpoint before submit, detect official confirmations, and reconcile receipts.
---

# application-preflight-submission-and-reconciliation

## Covered Mandatory Capabilities
- 28. Truthful screening question completion
- 29. Document upload
- 30. Application preflight validation
- 31. Authorized final submission
- 32. Official confirmation detection
- 33. Application receipt reconciliation
- 34. Duplicate submission prevention
- 35. Application checkpoint and resume

## Purpose
Deliver verified, non-duplicated, evidence-backed job applications with crash-safe checkpoint/resume.

## Input Requirements
- `Application` record, QA-passed CV & Cover Letter `DocumentRecord`s, verified `applicant_profile.enc`

## Execution Instructions
1. Enforce unique DB constraint on `opportunity_id` and check `applications` history to guarantee zero duplicate submissions.
2. Run preflight gate: verified contact email & phone present, CV & Cover Letter `qa_passed=True`, valid official route, truthful screening answers grounded in vault.
3. Persist `checkpoint_stage='pre_submit'` BEFORE clicking final submit or sending email.
4. Capture official confirmation ID, confirmation text/URL, timestamp, and exact submitted file SHA-256 hashes.
5. If interrupted mid-submit, enter `awaiting_confirmation` and reconcile via portal/Gmail before ever retrying.

## Available Tools
`recruitment_manager.executor`, `Application` & `ApplicationEvent` models, Antigravity `browser` subagent, `gmail_client`

## Expected Output
Verified `submitted` application with `official_confirmation_id`, `confirmation_evidence_json`, and immutable `ApplicationEvent` trail — OR exact `action_required_items` gate if applicant contact/consent is missing.

## Security Boundaries
Never submit fabricated personal details; never retry an uncertain post-submit state without receipt reconciliation.

## Failure Handling
Checkpoint every stage so process crash resumes cleanly from last verified step.

## Recovery Procedures
Cross-check Gmail inbox and portal status for `awaiting_confirmation` records on startup.

## Acceptance Tests
`pytest tests/test_skills_and_pipeline.py -k test_preflight_duplicate_guard_and_checkpoint_loopback` verifies end-to-end loopback ATS submission, duplicate rejection, and checkpoint resume.

## Production Evidence Requirements
Real preflight reports, loopback fixture verification evidence, and live confirmation IDs once applicant contact credentials are imported.
