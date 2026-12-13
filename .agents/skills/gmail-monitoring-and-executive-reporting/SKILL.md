---
name: gmail-monitoring-and-executive-reporting
description: Manage authorized Gmail API submissions, recruiter inbox monitoring, thread correlation, interview/assessment/offer/rejection classification, follow-up tracking, and daily executive reports.
---

# gmail-monitoring-and-executive-reporting

## Covered Mandatory Capabilities
- 49. Gmail application submission
- 50. Gmail response monitoring
- 51. Recruiter communication
- 52. Interview invitation detection
- 53. Assessment invitation detection
- 54. Offer and rejection detection
- 55. Professional follow-up management
- 56. Daily executive reporting

## Purpose
Ensure every employer email reply is detected, linked to its application record, classified accurately, and surfaced in the Recruiter Inbox and daily report.

## Input Requirements
- Encrypted Google Desktop OAuth credentials (`gmail_oauth.enc`)
- Active `Application` records and employer domains

## Execution Instructions
1. Authenticate via `google-auth-oauthlib` Desktop OAuth flow and store refresh token encrypted in vault.
2. Poll Gmail API for threads matching employer domains or application references.
3. Classify messages deterministically into `interview`, `assessment`, `offer`, `rejection`, `confirmation`, `recruiter_reply`, or `follow_up`.
4. Correlate to `applications.id`, advance stage when verified (e.g., `interview`, `offer`, `rejected`), and generate daily executive digest.

## Available Tools
`recruitment_manager.gmail_client`, `google-api-python-client`, `google-auth`

## Expected Output
Correlated `RecruiterMessage` rows, updated `Application` stages, and daily executive summary JSON/Markdown.

## Security Boundaries
Minimum required OAuth scopes; tokens encrypted at rest outside Git; never auto-send unapproved recruiter emails.

## Failure Handling
When OAuth JSON is not yet present on Account 2, report `oauth_not_configured` clearly in System Health and create one consolidated Action Required item.

## Recovery Procedures
Automatically refresh expired access tokens; on revoked refresh token, flag `oauth_reauth_required` cleanly.

## Acceptance Tests
`pytest tests/test_skills_and_pipeline.py -k test_gmail_classification_and_executive_digest` verifies accurate classification of interview, assessment, offer, and rejection emails.

## Production Evidence Requirements
Verified classifier tests, executive digest output, and live Gmail sync status in System Health.
