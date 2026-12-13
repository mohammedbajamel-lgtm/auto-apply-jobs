---
name: career-profile-and-portfolio-optimization
description: Audit and optimize LinkedIn, GitHub portfolio, recruitment accounts, active certifications, and employment evidence with strict provenance verification.
---

# career-profile-and-portfolio-optimization

## Covered Mandatory Capabilities
- 11. LinkedIn profile audit
- 12. LinkedIn professional optimization
- 13. Recruitment account optimization
- 14. Professional portfolio optimization
- 19. Professional certification verification
- 20. Employment evidence verification

## Purpose
Keep applicant positioning sharp for Saudi, German, European, GCC, and Remote cloud/cybersecurity recruiters without ever fabricating claims.

## Input Requirements
- Encrypted `applicant_profile.enc`
- Live public GitHub API metadata
- Verified certification and academic provenance records

## Execution Instructions
1. Inspect live public GitHub repos and verify architecture/README claims before citing them.
2. Maintain separate classifications for active certifications, instructor accreditations, and training badges.
3. Generate region-specific positioning recommendations in `PROFILE_OPTIMIZATION.md`.
4. For platforms prohibiting automated edits (e.g., LinkedIn), output exact copy ready for manual update.

## Available Tools
`recruitment_manager.profile`, GitHub REST API (`curl -4` / `httpx`), `PROFILE_OPTIMIZATION.md`

## Expected Output
Audited encrypted profile with provenance tags and actionable recommendations in `PROFILE_OPTIMIZATION.md` and the Profile dashboard view.

## Security Boundaries
Zero fabricated metrics, fake endorsements, or prohibited LinkedIn automation.

## Failure Handling
Mark unverified fields explicitly (`email_verified: false`, `phone_verified: false`) and surface only genuine missing inputs.

## Recovery Procedures
Fallback to last verified encrypted profile snapshot if external GitHub API is rate-limited.

## Acceptance Tests
`pytest tests/test_skills_and_pipeline.py -k test_profile_vault_and_masking` verifies encryption, provenance preservation, and phone masking.

## Production Evidence Requirements
Encrypted `applicant_profile.enc`, verified GitHub repo metadata, and `PROFILE_OPTIMIZATION.md`.
