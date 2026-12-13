---
name: saas-dashboard-ui-ux-and-accessibility-qa
description: Design, build, secure, and visually/accessibility-test the commercial SaaS Recruitment Dashboard with live employee widget, Light/Dark themes, English LTR & Arabic RTL, and responsive layouts.
---

# saas-dashboard-ui-ux-and-accessibility-qa

## Covered Mandatory Capabilities
- 57. Professional UI/UX design
- 58. Responsive dashboard development
- 59. Data visualization
- 60. Accessible interface development
- 61. Live activity widget development
- 62. Frontend performance optimization
- 63. Secure dashboard access
- 64. Automated frontend testing
- 65. Visual regression testing

## Purpose
Deliver an executive-grade recruitment cockpit backed 100% by real DB telemetry, verified across Desktop, iPad, Mobile, LTR/RTL, Dark/Light, and WCAG accessibility checks.

## Input Requirements
- FastAPI backend endpoints (`/api/*`)
- React + TypeScript + Tailwind + TanStack Table/Query + Recharts + Lucide + Motion frontend

## Execution Instructions
1. Enforce restrained commercial SaaS design tokens (clean typography, clear hierarchy, no excessive gradients or fake animations).
2. Implement full English LTR and Arabic RTL (`dir='rtl'`) translations plus Dark/Light themes.
3. Bind dashboard strictly to `127.0.0.1` with secure document streaming and zero password exposure.
4. Run production Vite build + `axe-core` accessibility audit + live visual QA across Desktop, iPad, Mobile, Dark/Light, and Arabic RTL via Antigravity `browser` subagent; capture screenshots and fix any layout defect immediately.

## Available Tools
React 19, Vite, Tailwind CSS, TanStack Table/Query, Recharts, Lucide, Motion, `axe-core`, Antigravity `browser` subagent

## Expected Output
Zero-error production frontend bundle served by FastAPI, verified visual screenshots, and passing accessibility & functional tests.

## Security Boundaries
Loopback binding (`127.0.0.1`), path-traversal-proof document downloads by ID only, zero secret fields in JSON serializers.

## Failure Handling
Show clear loading, empty, and API error states on every view without crashing.

## Recovery Procedures
Auto-refetch via TanStack Query with exponential backoff when backend restarts.

## Acceptance Tests
`npm run build`, FastAPI API test suite (`pytest tests/test_api.py`), and live multi-viewport/RTL/theme visual QA with `browser` subagent.

## Production Evidence Requirements
Running `recruitment-dashboard.service` on `http://127.0.0.1:8780` with captured visual QA screenshots across viewports and themes.
