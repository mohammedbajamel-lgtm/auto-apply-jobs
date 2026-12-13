---
name: global-job-discovery-and-ats-feeds
description: Discover current global, Saudi/GCC, German/European, and remote vacancies directly from official ATS JSON APIs (Greenhouse, Lever, Ashby, SmartRecruiters, Arbeitnow, Remotive) and bounded JobSpy searches.
---

# global-job-discovery-and-ats-feeds

## Covered Mandatory Capabilities
- 1. Global job discovery
- 2. Official company career discovery
- 3. Recruitment platform integration

## Purpose
Continuously replenish the Recruitment Manager queue with live, legitimate Cloud, Cybersecurity, DevSecOps, and AI Security roles from official company career boards.

## Input Requirements
- Target role keywords & regions from encrypted `applicant_profile.enc`
- Official ATS company board slugs and public JSON endpoints
- Deduplication index in `opportunities` table

## Execution Instructions
1. Query official ATS board APIs (`boards-api.greenhouse.io`, `api.lever.co`, `api.ashbyhq.com`, `api.smartrecruiters.com`, `arbeitnow.com/api`, `remotive.com/api`) over IPv4 using `httpx` with strict timeouts.
2. Optionally run bounded `python-jobspy` queries respecting rate limits.
3. Extract official company name, canonical apply URL, requisition ID, location, salary text, and full job description.
4. Persist normalized companies and new vacancies into SQLAlchemy without duplicating existing fingerprints.

## Available Tools
`recruitment_manager.discovery`, `httpx`, `beautifulsoup4`, `python-jobspy`, `tenacity`, SQLAlchemy DB

## Expected Output
Structured count of newly discovered, verified, and deduplicated `Opportunity` records written to DB with official apply URLs.

## Security Boundaries
Respect robots.txt and rate limits; never scrape authenticated portals aggressively or bypass anti-bot protections.

## Failure Handling
Isolate failures per source adapter; log HTTP 429/5xx with bounded exponential backoff via `tenacity` and proceed to remaining sources.

## Recovery Procedures
Record transient source failures in `recovery_knowledge` and schedule next retry on the subsequent worker tick.

## Acceptance Tests
`pytest tests/test_skills_and_pipeline.py -k test_discovery_and_deduplication` verifies official URL canonicalization, requisition ID parsing, and duplicate prevention.

## Production Evidence Requirements
Real live vacancies stored in `opportunities` with non-empty official apply URLs, source timestamps, and `employee_activity_log` telemetry.
