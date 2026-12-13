---
name: automatic-document-qa-and-correction
description: Run substantive automated PDF quality assurance, visual page rendering with atomic media-guard validation, and automatic defect correction loops.
---

# automatic-document-qa-and-correction

## Covered Mandatory Capabilities
- 38. Automatic quality assurance
- 39. Automatic document correction
- 46. Invalid media prevention

## Purpose
Ensure zero broken PDFs, zero orphaned closing pages, zero fabricated claims, and zero corrupted/truncated PNG media enter model context or employer portals.

## Input Requirements
- Generated PDF `DocumentRecord` + target `Opportunity` + `applicant_profile.enc`

## Execution Instructions
1. Validate `%PDF-` signature, `pypdf` readability, selectable character count, page count limits (CV <= 2 pages, Cover Letter == 1 page), and byte size (< 5 MB).
2. Check ATS keyword alignment, absence of placeholder text (`TBD`, `Lorem`, `N/A`), and absence of orphaned trailing pages (< 120 chars on final page).
3. Render preview PNGs atomically via `pymupdf` (`fitz`) to temp files, verify PNG signature + `IEND` chunk + dimensions before rename.
4. If score < 85 or layout fails, automatically apply corrective typography/condensation pass and increment document version.

## Available Tools
`recruitment_manager.qa`, `pypdf`, `pymupdf`

## Expected Output
Structured QA report (`qa_score`, `qa_passed`, checks breakdown) and corrected PDF version if defects were detected.

## Security Boundaries
Quarantine malformed media immediately; never pass unvalidated images to AI tools.

## Failure Handling
Cap auto-correction at 2 iterations; if still failing, log exact defect and flag technical recovery task.

## Recovery Procedures
Keep previous valid document version intact until corrected file passes full QA.

## Acceptance Tests
`pytest tests/test_skills_and_pipeline.py -k test_media_guard_and_qa_correction` validates valid vs truncated PNG detection and PDF QA gating.

## Production Evidence Requirements
Persisted `qa_score`, `qa_passed=True`, and `qa_report_json` on every generated `DocumentRecord`.
