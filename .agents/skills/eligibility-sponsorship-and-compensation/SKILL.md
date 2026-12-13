---
name: eligibility-sponsorship-and-compensation
description: Score vacancy eligibility against the verified applicant profile, assess visa/relocation sponsorship cues, and extract structured salary/compensation bands.
---

# eligibility-sponsorship-and-compensation

## Covered Mandatory Capabilities
- 6. Job eligibility matching
- 7. Visa sponsorship assessment
- 8. Salary and compensation research

## Purpose
Prioritize highest-fit roles across Saudi Arabia, Germany, Europe, GCC, and Remote markets based strictly on verified skills, education, certifications, and sponsorship compatibility.

## Input Requirements
- Verified `applicant_profile.enc`
- Clean `Opportunity` record (title, location, description, keywords)

## Execution Instructions
1. Compute deterministic ATS keyword overlap between job requirements and verified applicant skills/certifications/projects.
2. Detect hard disqualifiers (e.g., active US Secret/TS clearance required, explicit 'no visa sponsorship' for onsite EU/US roles).
3. Classify visa sponsorship (`sponsored`, `remote_no_visa_needed`, `not_sponsored`, `unknown`).
4. Extract published salary min/max/currency from text and assign `eligibility_status` (`eligible`, `stretch`, `ineligible`) + regional CV strategy.

## Available Tools
`recruitment_manager.eligibility`, `recruitment_manager.profile`

## Expected Output
`eligibility_status`, `eligibility_score` (0-100), `ats_keyword_score`, `visa_sponsorship`, `salary_text`, and itemized `eligibility_reasons_json`.

## Security Boundaries
Never inflate applicant qualifications or ignore explicit citizenship/clearance restrictions.

## Failure Handling
When salary or sponsorship is unspecified, record `unknown` instead of guessing.

## Recovery Procedures
Re-score opportunities automatically whenever the encrypted applicant profile is updated.

## Acceptance Tests
`pytest tests/test_skills_and_pipeline.py -k test_eligibility_and_sponsorship` verifies clearance rejection, AWS/Cloud Security high scoring, and salary parsing.

## Production Evidence Requirements
Scored opportunities in DB with explicit reason breakdowns visible in Job Discovery and Overview.
