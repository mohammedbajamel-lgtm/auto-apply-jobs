---
name: browser-navigation-and-session-reuse
description: Execute permitted browser navigation, authorized session reuse, account registration, encrypted credential storage, and self-healing recovery on session expiration or selector drift.
---

# browser-navigation-and-session-reuse

## Covered Mandatory Capabilities
- 22. Browser navigation
- 23. Authorized session reuse
- 24. Recruitment account registration
- 25. Secure credential management
- 41. Self-healing browser workflows
- 45. Session expiration recovery

## Purpose
Enable reliable, secure interaction with official employer career portals without exposing credentials or bypassing access controls.

## Input Requirements
- Qualified portal URL, encrypted credential vault (`recruitment_credentials.enc`), and `RecruitmentAccount` records

## Execution Instructions
1. Check `recruitment_accounts` for an existing verified account on the target `portal_domain`.
2. Store any created account password strictly inside Fernet-encrypted `vault/recruitment_credentials.enc` (never in DB or UI).
3. Use Antigravity's Chrome DevTools `browser` subagent for live interactive portal steps, verifying origin match before every fill.
4. On expired session, detect login redirect cleanly, mark `session_health='expired'`, re-authenticate via permitted flow or escalate MFA/CAPTCHA to Action Required.

## Available Tools
`recruitment_manager.vault`, `RecruitmentAccount` model, Antigravity `browser` subagent

## Expected Output
Active verified portal session, zero plaintext credentials in DB/logs/UI, and logged `ApplicationEvent`.

## Security Boundaries
Passwords never leave local encrypted vault; never appear in API responses, dashboard UI, Git commits, or prompts.

## Failure Handling
On MFA/CAPTCHA/email-verification challenge, pause that specific application in `applicant_action_required` and immediately continue other jobs.

## Recovery Procedures
Detect DOM selector drift, re-inspect semantic labels (`aria-label`, `<label for>`), log working mapping to `recovery_knowledge`.

## Acceptance Tests
`pytest tests/test_skills_and_pipeline.py -k test_credential_vault_never_exposes_passwords` verifies encrypted storage and API redaction.

## Production Evidence Requirements
`recruitment_accounts` table with masked emails, session health timestamps, and zero secret leakage.
