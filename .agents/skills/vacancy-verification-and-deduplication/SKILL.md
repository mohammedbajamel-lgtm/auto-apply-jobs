---
name: vacancy-verification-and-deduplication
description: Verify vacancy freshness, extract clean structured job descriptions, audit employer legitimacy, and eliminate cross-source duplicate listings.
---

# vacancy-verification-and-deduplication

## Covered Mandatory Capabilities
- 4. Vacancy freshness verification
- 5. Job description extraction
- 9. Employer legitimacy verification
- 10. Duplicate vacancy detection

## Purpose
Guarantee the autonomous employee never wastes preparation or submission effort on expired, spoofed, or duplicate job postings.

## Input Requirements
- Candidate `Opportunity` records
- Official apply URL & company domain

## Execution Instructions
1. Canonicalize URLs by stripping UTM/tracking query parameters.
2. Compute deterministic SHA-256 fingerprint across normalized `(company_slug, requisition_id or normalized_title, country)`.
3. Strip HTML cleanly via BeautifulSoup to extract structured requirements, skills, and deadline clues.
4. Verify official HTTPS domain match against known ATS hostnames or verified corporate domain; mark closed/404/elapsed listings `expired`.

## Available Tools
`recruitment_manager.discovery`, `httpx`, `beautifulsoup4`, SQLAlchemy unique constraints

## Expected Output
Updated `freshness_status`, clean `description_text`, extracted `keywords_json`, `legitimacy_status`, and zero duplicate opportunity rows.

## Security Boundaries
Reject unencrypted HTTP application forms, suspicious lookalike domains, or fee-charging recruitment scams.

## Failure Handling
On network timeout, retain `needs_recheck` rather than falsely deleting a live vacancy.

## Recovery Procedures
Re-verify `needs_recheck` URLs on the next tick with bounded retry count.

## Acceptance Tests
`pytest tests/test_skills_and_pipeline.py -k test_discovery_and_deduplication` confirms duplicate URLs with tracking params collapse to one record.

## Production Evidence Requirements
Verified `dedup_fingerprint` uniqueness constraint and freshness timestamps in `opportunities`.
