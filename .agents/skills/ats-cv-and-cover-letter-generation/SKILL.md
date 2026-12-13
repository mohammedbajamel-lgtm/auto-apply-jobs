---
name: ats-cv-and-cover-letter-generation
description: Generate job-specific, region-tailored, searchable ATS-compliant PDF resumes and executive cover letters using a unified commercial design system.
---

# ats-cv-and-cover-letter-generation

## Covered Mandatory Capabilities
- 15. ATS resume generation
- 16. Job-specific resume tailoring
- 17. Professional cover letter writing
- 18. ATS keyword optimization

## Purpose
Produce bespoke, truthful, visually crisp PDF application documents tailored to each target employer, country strategy, and JD keyword profile.

## Input Requirements
- Verified `applicant_profile.enc`
- Target `Opportunity` record (title, company, country, JD keywords, cv_strategy)

## Execution Instructions
1. Select regional strategy (`saudi_arabia_gcc`, `germany_europe`, `international_remote`).
2. Reorder and emphasize verified projects, certifications, and bullet points matching JD keywords without fabricating skills.
3. Render vector-sharp, searchable A4 PDF CV (target 2 pages) and 1-page Cover Letter using ReportLab with unified typography and spacing tokens.
4. Compute SHA-256 hash, page count, byte size, and persist versioned `DocumentRecord` outside the Git repo under `~/.local/share/auto-apply-jobs/documents/`.

## Available Tools
`recruitment_manager.documents`, `reportlab`, `pypdf`, `pymupdf`

## Expected Output
Searchable PDF files on disk + versioned `DocumentRecord` rows linked to the target opportunity.

## Security Boundaries
Never send private applicant data or CVs to external third-party resume builder services.

## Failure Handling
Abort write via atomic temp-file swap if PDF rendering raises an exception.

## Recovery Procedures
Automatically trigger document regeneration with adjusted spacing/content if QA detects overflow or low keyword score.

## Acceptance Tests
`pytest tests/test_skills_and_pipeline.py -k test_document_generation_and_auto_qa` verifies searchable text extraction, valid PDF structure, SHA-256, and >=85 QA score.

## Production Evidence Requirements
Real job-specific PDFs generated for live discovered vacancies with verified `pypdf`/`pymupdf` checksums and QA scores.
