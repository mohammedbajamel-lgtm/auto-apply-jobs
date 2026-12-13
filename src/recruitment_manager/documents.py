"""Professional ATS-compliant searchable PDF CV & Cover Letter generator (ReportLab)."""

from __future__ import annotations

import hashlib
import os
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from reportlab.lib import colors
from reportlab.lib.enums import TA_LEFT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import HRFlowable, Paragraph, SimpleDocTemplate, Spacer
from sqlalchemy.orm import Session

from recruitment_manager.config import settings
from recruitment_manager.models import DocumentRecord, Opportunity
from recruitment_manager.profile import load_or_seed_profile

# Unified commercial executive palette (high contrast, ATS-clean, print-safe)
NAVY = colors.HexColor("#0F172A")
SLATE = colors.HexColor("#334155")
MUTED = colors.HexColor("#64748B")
ACCENT = colors.HexColor("#0F766E")
RULE = colors.HexColor("#CBD5E1")


def _safe_filename(text: str) -> str:
    cleaned = re.sub(r"[^A-Za-z0-9]+", "_", text).strip("_")
    return cleaned[:64] or "Document"


def _escape(text: str) -> str:
    return (
        str(text)
        .replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
    )


def _build_styles(compact: bool = False) -> dict[str, ParagraphStyle]:
    base = getSampleStyleSheet()
    body_size = 9.0 if compact else 9.6
    leading = 12.2 if compact else 13.4
    return {
        "name": ParagraphStyle(
            "CVName",
            parent=base["Heading1"],
            fontName="Helvetica-Bold",
            fontSize=17.5 if compact else 19.0,
            leading=21 if compact else 23,
            textColor=NAVY,
            spaceAfter=2,
        ),
        "headline": ParagraphStyle(
            "CVHeadline",
            parent=base["Normal"],
            fontName="Helvetica-Bold",
            fontSize=9.8 if compact else 10.3,
            leading=13.5,
            textColor=ACCENT,
            spaceAfter=3,
        ),
        "meta": ParagraphStyle(
            "CVMeta",
            parent=base["Normal"],
            fontName="Helvetica",
            fontSize=8.5,
            leading=11.5,
            textColor=MUTED,
            spaceAfter=6,
        ),
        "section": ParagraphStyle(
            "CVSection",
            parent=base["Heading2"],
            fontName="Helvetica-Bold",
            fontSize=10.2 if compact else 10.8,
            leading=13,
            textColor=NAVY,
            spaceBefore=7 if compact else 9,
            spaceAfter=3,
        ),
        "subhead": ParagraphStyle(
            "CVSubhead",
            parent=base["Normal"],
            fontName="Helvetica-Bold",
            fontSize=body_size + 0.3,
            leading=leading,
            textColor=NAVY,
            spaceBefore=4,
            spaceAfter=1.5,
        ),
        "body": ParagraphStyle(
            "CVBody",
            parent=base["Normal"],
            fontName="Helvetica",
            fontSize=body_size,
            leading=leading,
            textColor=SLATE,
            alignment=TA_LEFT,
            spaceAfter=3,
        ),
        "bullet": ParagraphStyle(
            "CVBullet",
            parent=base["Normal"],
            fontName="Helvetica",
            fontSize=body_size,
            leading=leading,
            textColor=SLATE,
            leftIndent=10,
            firstLineIndent=-7,
            spaceAfter=2.2 if compact else 2.8,
        ),
    }


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def _strategy_summary(profile: dict[str, Any], opp: Opportunity | None, strategy: str) -> str:
    role_target = opp.title if opp else "Cloud & Cybersecurity Engineering"
    company_name = opp.company.name if (opp and opp.company) else "enterprise security teams"
    matched = (opp.eligibility_reasons_json or {}).get("matched_keywords", []) if opp else []
    kw_clause = f" Core technical alignment: {', '.join(matched[:8])}." if matched else ""

    if strategy == "saudi_arabia_gcc":
        return (
            f"Bilingual Arabic/English Cloud Security Engineer holding an MSc in Computer Science (Thesis Grade A) "
            f"and 8 active security/cloud certifications including AWS Certified Security – Specialty, CompTIA Security+, and CEH. "
            f"Proven track record architecting serverless AWS detection and incident-response pipelines and delivering AWS cloud training "
            f"across 362 learners. Tailored for {role_target} at {company_name}, aligning AWS IAM, KMS, GuardDuty, and auditable "
            f"security controls with enterprise governance frameworks (NCA ECC/CCC, ISO 27001).{kw_clause}"
        )
    if strategy == "germany_europe":
        return (
            f"Cloud Security Engineer with an MSc in Computer Science (Example State University, CGPA 3.80/4.00, Thesis Grade A) "
            f"and 6 active AWS certifications led by AWS Certified Security – Specialty, plus CompTIA Security+ and CEH. "
            f"Specializes in reproducible Terraform and Python 3.12 serverless security automation, GuardDuty/EventBridge threat detection, "
            f"and privacy-preserving KMS/S3 security architectures supporting GDPR, ISO 27001, and NIS2 compliance for {role_target} at {company_name}.{kw_clause}"
        )
    return (
        f"Cloud & AI Security Engineer combining an MSc in Computer Science (Grade A thesis), AWS Certified Security – Specialty "
        f"(6 active AWS certifications), CompTIA Security+, and CEH. Hands-on builder of AWS-native threat detection and evidence-bounded "
        f"AI incident-response systems (GuardDuty, EventBridge, Lambda, Step Functions, Amazon Bedrock, Terraform) and AWS educator "
        f"across 362 learners. Positioned to contribute immediately as {role_target} at {company_name}.{kw_clause}"
    )


def render_cv_pdf(
    output_path: Path,
    profile: dict[str, Any],
    opp: Opportunity | None = None,
    strategy: str = "international_remote",
    compact: bool = False,
) -> dict[str, Any]:
    styles = _build_styles(compact=compact)
    margin = 14 * mm if compact else 16 * mm
    tmp_path = output_path.with_suffix(".pdf.tmp")
    doc = SimpleDocTemplate(
        str(tmp_path),
        pagesize=A4,
        leftMargin=margin,
        rightMargin=margin,
        topMargin=13 * mm if compact else 15 * mm,
        bottomMargin=13 * mm if compact else 15 * mm,
        title=f"{profile['full_name']} - CV" + (f" - {opp.title}" if opp else ""),
        author=profile["full_name"],
    )

    story: list[Any] = []
    story.append(Paragraph(_escape(profile["full_name"]), styles["name"]))
    story.append(Paragraph(_escape(profile["headline"]), styles["headline"]))

    contact = profile.get("contact", {})
    meta_parts = [
        profile.get("current_location", "Kuala Lumpur, Malaysia"),
        contact.get("email") or "Contact email provided via official portal",
        contact.get("linkedin_url", ""),
        contact.get("github_url", ""),
    ]
    if contact.get("phone"):
        meta_parts.insert(2, contact["phone"])
    story.append(Paragraph(_escape("  |  ".join(p for p in meta_parts if p)), styles["meta"]))
    story.append(HRFlowable(width="100%", thickness=1.0, color=ACCENT, spaceAfter=6))

    # Summary
    story.append(Paragraph("PROFESSIONAL SUMMARY", styles["section"]))
    story.append(Paragraph(_escape(_strategy_summary(profile, opp, strategy)), styles["body"]))

    # Active Certifications (foregrounded for KSA/GCC and Cloud Security ATS)
    story.append(Paragraph("ACTIVE PROFESSIONAL CERTIFICATIONS & ACCREDITATIONS", styles["section"]))
    story.append(HRFlowable(width="100%", thickness=0.5, color=RULE, spaceAfter=4))
    certs = [c["name"] for c in profile.get("active_certifications", [])]
    story.append(Paragraph(f"• <b>Active Industry Certifications ({len(certs)}):</b> {_escape(' · '.join(certs))}", styles["bullet"]))
    for acc in profile.get("instructor_accreditations", []):
        story.append(Paragraph(f"• <b>Educator Accreditation:</b> {_escape(acc['name'])} ({_escape(acc['issuer'])})", styles["bullet"]))

    # Experience
    story.append(Paragraph("EXPERIENCE & TECHNICAL LEADERSHIP", styles["section"]))
    story.append(HRFlowable(width="100%", thickness=0.5, color=RULE, spaceAfter=4))
    for exp in profile.get("experience", []):
        story.append(
            Paragraph(
                f"<b>{_escape(exp['role'])}</b> — {_escape(exp['organization'])} "
                f"<font color='#64748B'>({_escape(exp['location'])} | {_escape(exp['period'])})</font>",
                styles["subhead"],
            )
        )
        for h in exp.get("highlights", []):
            story.append(Paragraph(f"• {_escape(h)}", styles["bullet"]))

    # Portfolio Projects (verified from live GitHub)
    story.append(Paragraph("VERIFIED CLOUD & AI SECURITY ENGINEERING PROJECTS", styles["section"]))
    story.append(HRFlowable(width="100%", thickness=0.5, color=RULE, spaceAfter=4))
    for proj in profile.get("portfolio_projects", []):
        stack_str = ", ".join(proj.get("stack", []))
        story.append(
            Paragraph(
                f"<b>{_escape(proj['name'])}</b> — <font color='#0F766E'>{_escape(proj['url'])}</font>",
                styles["subhead"],
            )
        )
        story.append(Paragraph(f"• {_escape(proj['summary'])}", styles["bullet"]))
        story.append(Paragraph(f"• <b>Verified Stack:</b> {_escape(stack_str)}", styles["bullet"]))

    # Education
    story.append(Paragraph("EDUCATION", styles["section"]))
    story.append(HRFlowable(width="100%", thickness=0.5, color=RULE, spaceAfter=4))
    for edu in profile.get("education", []):
        extras = [f"CGPA {edu['cgpa']}"]
        if edu.get("thesis_grade"):
            extras.append(f"Thesis Grade {edu['thesis_grade']}")
        if edu.get("honors"):
            extras.append(edu["honors"])
        extras.append(f"English-medium")
        story.append(
            Paragraph(
                f"<b>{_escape(edu['degree'])}</b> — {_escape(edu['institution'])}, {_escape(edu['country'])} "
                f"<font color='#64748B'>(Conferred {_escape(edu['conferral_date'])})</font>",
                styles["subhead"],
            )
        )
        story.append(Paragraph(f"• {_escape(' · '.join(extras))}", styles["bullet"]))

    # Technical Skills & Languages
    story.append(Paragraph("TECHNICAL SKILLS & LANGUAGES", styles["section"]))
    story.append(HRFlowable(width="100%", thickness=0.5, color=RULE, spaceAfter=4))
    skills = profile.get("skills", {})
    story.append(Paragraph(f"• <b>Cloud & AWS:</b> {_escape(', '.join(skills.get('cloud_platforms', [])))}", styles["bullet"]))
    story.append(Paragraph(f"• <b>Cybersecurity & Compliance:</b> {_escape(', '.join(skills.get('cybersecurity', [])))}", styles["bullet"]))
    story.append(Paragraph(f"• <b>Engineering & Automation:</b> {_escape(', '.join(skills.get('engineering', [])))}", styles["bullet"]))
    langs = " · ".join(f"{l['language']} ({l['proficiency']})" for l in skills.get("languages", []))
    story.append(Paragraph(f"• <b>Languages:</b> {_escape(langs)}", styles["bullet"]))

    doc.build(story)
    os.replace(tmp_path, output_path)
    return {"path": str(output_path), "sha256": _sha256_file(output_path), "byte_size": output_path.stat().st_size}


def render_cover_letter_pdf(
    output_path: Path,
    profile: dict[str, Any],
    opp: Opportunity,
    strategy: str = "international_remote",
    compact: bool = False,
) -> dict[str, Any]:
    styles = _build_styles(compact=compact)
    margin = 16 * mm if compact else 18 * mm
    tmp_path = output_path.with_suffix(".pdf.tmp")
    company_name = opp.company.name if opp.company else "Hiring Team"
    doc = SimpleDocTemplate(
        str(tmp_path),
        pagesize=A4,
        leftMargin=margin,
        rightMargin=margin,
        topMargin=16 * mm,
        bottomMargin=16 * mm,
        title=f"{profile['full_name']} - Cover Letter - {company_name}",
        author=profile["full_name"],
    )

    contact = profile.get("contact", {})
    matched = (opp.eligibility_reasons_json or {}).get("matched_keywords", [])
    matched_str = ", ".join(matched[:6]) if matched else "AWS cloud security, detection engineering, Python, and Terraform"
    today = datetime.now(timezone.utc).strftime("%d %B %Y")

    regional_note = {
        "saudi_arabia_gcc": (
            "As a native Arabic and fluent English speaker with AWS Certified Security – Specialty and CEH credentials, "
            "I bring both deep technical cloud security execution and clear stakeholder alignment for GCC enterprise environments."
        ),
        "germany_europe": (
            "Holding an English-medium MSc in Computer Science (Thesis Grade A) and hands-on Terraform/Python serverless security "
            "architecture experience, I value rigorous threat modeling, GDPR-aligned KMS/S3 security design, and auditable engineering."
        ),
        "international_remote": (
            "Having designed open-source serverless AWS security automation systems and delivered technical instruction to 362 learners "
            "across distributed cohorts, I thrive in structured, documentation-first remote engineering teams."
        ),
    }.get(strategy, "")

    story: list[Any] = [
        Paragraph(_escape(profile["full_name"]), styles["name"]),
        Paragraph(_escape(profile["headline"]), styles["headline"]),
        Paragraph(
            _escape(
                "  |  ".join(
                    p for p in [
                        profile.get("current_location", ""),
                        contact.get("email") or "Contact details submitted in application form",
                        contact.get("linkedin_url", ""),
                        contact.get("github_url", ""),
                    ] if p
                )
            ),
            styles["meta"],
        ),
        HRFlowable(width="100%", thickness=1.0, color=ACCENT, spaceAfter=10),
        Paragraph(_escape(today), styles["meta"]),
        Paragraph(f"<b>Hiring Team — {_escape(company_name)}</b>", styles["subhead"]),
        Paragraph(f"<b>Re: Application for {_escape(opp.title)}</b> ({_escape(opp.location)})", styles["body"]),
        Spacer(1, 5),
        Paragraph(f"Dear {_escape(company_name)} Hiring Team,", styles["body"]),
        Spacer(1, 3),
        Paragraph(
            _escape(
                f"I am writing to apply for the {opp.title} role at {company_name}. With an MSc in Computer Science "
                f"(Example State University, Thesis Grade A), 6 active AWS certifications led by AWS Certified Security – Specialty, "
                f"CompTIA Security+, and Certified Ethical Hacker (CEH), I focus on building resilient, automated cloud security "
                f"architectures directly aligned with your stack ({matched_str})."
            ),
            styles["body"],
        ),
        Spacer(1, 3),
        Paragraph(
            _escape(
                "In my public engineering portfolio, I architected CloudSec AI (project-security), an AWS-native serverless "
                "incident-response platform coordinating EventBridge, Lambda, DynamoDB, S3, KMS, Step Functions, and advisory-only "
                "Amazon Bedrock recommendations behind deterministic safety gates and human approval controls. I also built "
                "AI Cloud Security Assistant, automating GuardDuty high-severity finding triage with Python 3.12, encrypted S3 storage, "
                "throttled API Gateway endpoints, and CloudFront security header injection."
            ),
            styles["body"],
        ),
        Spacer(1, 3),
        Paragraph(
            _escape(
                "Beyond hands-on engineering, I hold two AWS instructor/educator accreditations and have led structured cloud "
                "training across 362 learners (including 108 learners in Cohort 1 with 71 graduates and 42 AWS Certified Cloud "
                f"Practitioner earners, plus 254 learners in Cohort 2). {regional_note}"
            ),
            styles["body"],
        ),
        Spacer(1, 3),
        Paragraph(
            _escape(
                f"I would welcome the opportunity to discuss how my verified cloud security architecture, threat detection automation, "
                f"and collaborative engineering discipline can support {company_name}'s security objectives. Thank you for your time "
                "and consideration."
            ),
            styles["body"],
        ),
        Spacer(1, 8),
        Paragraph("Sincerely,", styles["body"]),
        Paragraph(f"<b>{_escape(profile['full_name'])}</b>", styles["subhead"]),
        Paragraph(_escape(f"GitHub: {contact.get('github_url', '')}  |  LinkedIn: {contact.get('linkedin_url', '')}"), styles["meta"]),
    ]

    doc.build(story)
    os.replace(tmp_path, output_path)
    return {"path": str(output_path), "sha256": _sha256_file(output_path), "byte_size": output_path.stat().st_size}


def generate_application_documents(
    session: Session,
    opp: Opportunity,
    compact_cv: bool = False,
    compact_cl: bool = False,
) -> tuple[DocumentRecord, DocumentRecord]:
    """Generates versioned, tailored CV + Cover Letter PDFs for an opportunity."""
    profile = load_or_seed_profile()
    settings.ensure_directories()
    company_name = opp.company.name if opp.company else "Company"
    base_slug = _safe_filename(f"{company_name}_{opp.title}")
    strategy = opp.cv_strategy or "international_remote"

    existing_cv_ver = (
        session.query(DocumentRecord)
        .filter_by(opportunity_id=opp.id, doc_type="cv")
        .count()
    )
    existing_cl_ver = (
        session.query(DocumentRecord)
        .filter_by(opportunity_id=opp.id, doc_type="cover_letter")
        .count()
    )

    cv_ver = existing_cv_ver + 1
    cl_ver = existing_cl_ver + 1

    cv_filename = f"Alex_Rivera_CV_{base_slug}_v{cv_ver}.pdf"
    cl_filename = f"Alex_Rivera_CoverLetter_{base_slug}_v{cl_ver}.pdf"
    cv_path = settings.documents_dir / cv_filename
    cl_path = settings.documents_dir / cl_filename

    cv_meta = render_cv_pdf(cv_path, profile, opp=opp, strategy=strategy, compact=compact_cv)
    cl_meta = render_cover_letter_pdf(cl_path, profile, opp=opp, strategy=strategy, compact=compact_cl)

    cv_rec = DocumentRecord(
        opportunity_id=opp.id,
        doc_type="cv",
        title=f"CV — {company_name} — {opp.title}",
        version=cv_ver,
        country_strategy=strategy,
        role_track=opp.job_category,
        filename=cv_filename,
        file_path=str(cv_path),
        sha256=cv_meta["sha256"],
        byte_size=cv_meta["byte_size"],
    )
    cl_rec = DocumentRecord(
        opportunity_id=opp.id,
        doc_type="cover_letter",
        title=f"Cover Letter — {company_name} — {opp.title}",
        version=cl_ver,
        country_strategy=strategy,
        role_track=opp.job_category,
        filename=cl_filename,
        file_path=str(cl_path),
        sha256=cl_meta["sha256"],
        byte_size=cl_meta["byte_size"],
    )
    session.add_all([cv_rec, cl_rec])
    session.flush()
    return cv_rec, cl_rec
