---
name: official-route-qualification-and-ats-mapping
description: Qualify official employer submission routes and inspect/store reusable ATS field mappings for Workday, Greenhouse, Lever, SmartRecruiters, SAP SuccessFactors, Oracle Recruiting, Taleo, iCIMS, Ashby, Teamtailor, Recruitee, and company portals.
---

# official-route-qualification-and-ats-mapping

## Covered Mandatory Capabilities
- 21. Official application route qualification
- 26. Dynamic application form interpretation
- 27. ATS-specific field mapping

## Purpose
Standardize permitted form-handling logic across major ATS ecosystems while enforcing per-employer route verification.

## Input Requirements
- `Opportunity.official_apply_url`, `ats_type`, and existing `ats_mappings` table

## Execution Instructions
1. Identify ATS platform from official URL host and HTML/API metadata.
2. Verify the route is permitted (official ATS form or documented employer email; no CAPTCHA/anti-bot bypass).
3. Inspect form field names, required flags, document upload inputs, and confirmation signals.
4. Save reusable structural mappings in `ats_mappings` while requiring independent permission verification per new employer.

## Available Tools
`recruitment_manager.ats.registry`, `recruitment_manager.executor`, Antigravity `browser` subagent

## Expected Output
Qualified route specification + stored `AtsMapping` entry.

## Security Boundaries
Never treat permission on Employer A as automatic permission on Employer B; reject unofficial aggregator redirects.

## Failure Handling
If route presents CAPTCHA/Turnstile or login-wall requiring human verification, classify as `applicant_only_gate` and proceed to next eligible job.

## Recovery Procedures
Refresh field mappings when selector drift is detected on a previously working ATS.

## Acceptance Tests
`pytest tests/test_skills_and_pipeline.py -k test_ats_registry_and_route_qualification` verifies classification across all 12+ ATS types.

## Production Evidence Requirements
Populated `ats_mappings` table with verified ATS schemas and route qualification logs.
