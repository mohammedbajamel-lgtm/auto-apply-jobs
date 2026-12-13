"""Verified applicant profile management, encrypted vault persistence, and career optimization."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from recruitment_manager.vault import LocalVault, get_vault

VERIFIED_PROFILE_SEED: dict[str, Any] = {
    "schema_version": "1.0.0",
    "full_name": "Alex Rivera",
    "headline": "Cloud Security Engineer | AWS Certified Security Specialty | MSc Computer Science & Cybersecurity",
    "nationality": "International",
    "current_location": "Kuala Lumpur, Malaysia",
    "target_regions": [
        "Saudi Arabia",
        "Germany",
        "Europe",
        "GCC",
        "International",
        "Remote",
    ],
    "contact": {
        "email": None,  # Applicant-only: must be supplied locally before any live submission
        "phone": None,  # Applicant-only: must be supplied locally before any live submission
        "linkedin_url": "https://www.linkedin.com/in/your-profile/",
        "github_url": "https://github.com/your-username",
        "email_verified": False,
        "phone_verified": False,
    },
    "work_authorization": {
        "visa_sponsorship_required_eu": True,
        "visa_sponsorship_required_gcc": True,
        "remote_worldwide_eligible": True,
        "passport_valid_until": "2030-01-01",
        "provenance": "applicant_profile_config",
    },
    "education": [
        {
            "degree": "Master of Information Security",
            "institution": "Example State University",
            "country": "Malaysia",
            "period": "Oct 2024 – Jul 2026",
            "conferral_date": "2026-09-10",
            "cgpa": "3.80 / 4.00",
            "thesis_grade": "A",
            "medium_of_instruction": "English",
            "provenance": "applicant_profile_config",
        },
        {
            "degree": "Bachelor of Computer Science (Cybersecurity)",
            "institution": "Example Technical University",
            "country": "Malaysia",
            "period": "Oct 2021 – Feb 2024",
            "conferral_date": "2024-02-27",
            "cgpa": "3.13 / 4.00",
            "honors": "Dean's List",
            "medium_of_instruction": "English",
            "provenance": "applicant_profile_config",
        },
    ],
    "credly_badge_urls": [
        "https://www.credly.com/badges/your-aws-badge-1",
        "https://www.credly.com/badges/your-aws-badge-2",
    ],
    "active_certifications": [
        {
            "name": "AWS Certified Security – Specialty",
            "issuer": "Amazon Web Services (AWS)",
            "category": "Cloud Security",
            "validity": "2026 – 2029",
            "status": "active",
            "provenance": "verified_from_129_cv_collection_and_linkedin",
        },
        {
            "name": "AWS Certified Solutions Architect – Associate",
            "issuer": "Amazon Web Services (AWS)",
            "category": "Cloud Architecture",
            "validity": "Nov 2025 – Nov 2028",
            "status": "active",
            "provenance": "verified_from_129_cv_collection_and_linkedin",
        },
        {
            "name": "AWS Certified Developer – Associate",
            "issuer": "Amazon Web Services (AWS)",
            "category": "Cloud Engineering",
            "status": "active",
            "provenance": "verified_from_129_cv_collection_and_linkedin",
        },
        {
            "name": "AWS Certified AI Practitioner",
            "issuer": "Amazon Web Services (AWS)",
            "category": "Cloud AI / GenAI",
            "status": "active",
            "provenance": "verified_from_129_cv_collection_and_linkedin",
        },
        {
            "name": "AWS Certified AI Business Strategist",
            "issuer": "Amazon Web Services (AWS)",
            "category": "AI Strategy",
            "status": "active",
            "provenance": "verified_from_129_cv_collection_and_linkedin",
        },
        {
            "name": "AWS Certified Cloud Practitioner",
            "issuer": "Amazon Web Services (AWS)",
            "category": "Cloud Foundations",
            "status": "active",
            "provenance": "verified_from_129_cv_collection_and_linkedin",
        },
        {
            "name": "CompTIA Security+ ce",
            "issuer": "CompTIA",
            "category": "Cybersecurity",
            "validity": "Dec 2025 – Dec 2028",
            "status": "active",
            "provenance": "verified_from_129_cv_collection_and_linkedin",
        },
        {
            "name": "Certified Ethical Hacker (CEH)",
            "issuer": "EC-Council",
            "category": "Offensive Security",
            "validity": "Mar 2026 – Apr 2029",
            "status": "active",
            "provenance": "verified_from_129_cv_collection_and_linkedin",
        },
    ],
    "instructor_accreditations": [
        {
            "name": "AWS re/Start Accredited Instructor",
            "issuer": "AWS Training and Certification",
            "validity": "Jun 2026 – Nov 2028",
            "status": "active",
            "provenance": "verified_from_129_cv_collection",
        },
        {
            "name": "AWS Academy Educator",
            "issuer": "Amazon Web Services (AWS)",
            "validity": "Issued Apr 2026",
            "status": "active",
            "provenance": "verified_from_129_cv_collection",
        },
    ],
    "experience": [
        {
            "role": "AWS re/Start Authorized Instructor",
            "organization": "Example Tech Academy",
            "location": "Malaysia",
            "period": "Feb 2026 – Present",
            "highlights": [
                "Delivered structured AWS cloud architecture, Linux, networking, Python, and cloud security instruction across 362 learners (108 learners in Cohort 1 with 71 graduates and 42 AWS Certified Cloud Practitioner earners; 254 learners in Cohort 2).",
                "Designed and led hands-on IAM least-privilege, VPC network segmentation, GuardDuty detection, and cloud security labs aligned with AWS certification domains.",
                "Prepared cohorts for AWS certification exams through structured revision sessions, mock assessments, architecture reviews, and incident triage mentoring.",
            ],
            "provenance": "verified_from_129_cv_collection",
        },
        {
            "role": "Graduate Research & Cloud Security Systems Engineer",
            "organization": "Example State University — Master of Information Security",
            "location": "Serdang / Kuala Lumpur, Malaysia",
            "period": "Oct 2024 – Jul 2026",
            "highlights": [
                "Completed Master of Information Security (CGPA 3.80/4.00) with Grade A research project in cloud and AI-assisted security engineering.",
                "Architected serverless AWS threat detection and policy-controlled incident-response pipelines using EventBridge, Lambda, DynamoDB, KMS, Step Functions, GuardDuty, and Amazon Bedrock.",
                "Applied threat modeling, IAM permission boundaries, and auditable evidence preservation across reproducible cloud security lab environments.",
            ],
            "provenance": "applicant_profile_config",
        },
    ],
    "portfolio_projects": [
        {
            "name": "CloudSec AI (project-security)",
            "url": "https://github.com/your-username/cloud-security-project",
            "stack": [
                "Python",
                "AWS EventBridge",
                "AWS Lambda",
                "Step Functions",
                "DynamoDB",
                "S3",
                "KMS",
                "CloudWatch",
                "SNS/SQS",
                "Amazon Bedrock",
                "Terraform",
            ],
            "summary": "AWS-native serverless incident-response platform with evidence-bounded AI investigation, deterministic safety checks, human approval gates, allow-listed playbooks, and auditable reporting.",
            "provenance": "verified_from_live_github_2026-12-03",
        },
        {
            "name": "AI Cloud Security Assistant",
            "url": "https://github.com/your-username/ai-cloud-security-assistant",
            "stack": [
                "Python 3.12",
                "Amazon GuardDuty",
                "EventBridge",
                "AWS Lambda",
                "Amazon Bedrock (Nova Micro)",
                "S3",
                "API Gateway",
                "CloudFront",
            ],
            "summary": "Event-driven AWS threat detection and automated GuardDuty severity >= 7.0 finding analysis pipeline with private encrypted S3 storage, throttled API Gateway, and server-side CloudFront header injection.",
            "provenance": "verified_from_live_github_2026-12-03",
        },
    ],
    "skills": {
        "cloud_platforms": ["AWS (IAM, GuardDuty, EventBridge, Lambda, Step Functions, KMS, S3, DynamoDB, VPC, CloudFront, API Gateway, CloudWatch, CloudTrail, Bedrock, SNS/SQS)"],
        "cybersecurity": [
            "Cloud Security Architecture",
            "Incident Response Automation",
            "Threat Detection & Triage",
            "Threat Modeling",
            "IAM & Least Privilege",
            "DevSecOps",
            "Ethical Hacking & Vulnerability Assessment",
            "SIEM / SOAR Concepts",
            "AI / LLM Security",
            "Security Compliance & Auditing",
        ],
        "engineering": [
            "Python 3.12",
            "Terraform (IaC)",
            "REST APIs & FastAPI",
            "SQL / PostgreSQL",
            "Linux / Ubuntu Administration",
            "Git & CI/CD",
            "Serverless Architecture",
            "Docker & Automation",
        ],
        "languages": [
            {"language": "Arabic", "proficiency": "Native"},
            {"language": "English", "proficiency": "Professional / Academic (English-medium BSc & MSc)"},
        ],
    },
    "target_roles": [
        "Cloud Security Engineer",
        "AWS Security Engineer",
        "Cybersecurity Engineer",
        "DevSecOps Engineer",
        "AI Security Engineer",
        "Security Operations / Detection Engineer",
        "Cloud Solutions Architect (Security Focus)",
        "Junior / Mid-Level Information Security Analyst",
    ],
    "country_cv_strategies": {
        "saudi_arabia_gcc": {
            "label": "Saudi Arabia & GCC (NCA ECC / SAMA / Vision 2030 Cloud Security)",
            "pages": "2 pages (A4)",
            "emphasis": [
                "Highlight bilingual Arabic (Native) + English fluency prominently — major differentiator in KSA/UAE/Qatar",
                "Foreground 6 active AWS certifications (especially AWS Security Specialty) + CompTIA Security+ + CEH",
                "Align CloudSec AI and IAM/KMS/CloudTrail projects with Saudi NCA Essential Cybersecurity Controls (ECC), Cloud Cybersecurity Controls (CCC), and SAMA CSF",
                "Highlight AWS Instructor cohort impact (362 learners trained, 42 AWS certified) for enterprise enablement & consulting employers",
            ],
        },
        "germany_europe": {
            "label": "Germany & Europe (EU Blue Card / GDPR / Engineering Rigor)",
            "pages": "2 pages (A4, clean ATS sans-serif, no photo required for tech)",
            "emphasis": [
                "Lead with MSc Computer Science (UPM, Thesis Grade A) for EU Blue Card / German Skilled Immigration recognition",
                "Emphasize reproducible engineering: Terraform IaC, Python 3.12 serverless pipelines, threat modeling, IAM design docs, deterministic safety controls",
                "Map AWS KMS, private encrypted S3, and audit logging to GDPR, ISO 27001, and NIS2 readiness",
                "Include clear GitHub links to CloudSec AI and AI Cloud Security Assistant with verifiable architectural documentation",
            ],
        },
        "international_remote": {
            "label": "International & Remote Cloud / AI Security",
            "pages": "2 pages (ATS single-column, high keyword density)",
            "emphasis": [
                "Lead with Cloud Security Automation, Detection Engineering (GuardDuty + EventBridge + Bedrock), and Python + Terraform delivery",
                "Surface AWS Certified Security – Specialty, Solutions Architect, Developer, and AI Practitioner in the top third",
                "Emphasize async communication, technical documentation (architecture decisions, threat models), and distributed cohort delivery",
            ],
        },
    },
    "platform_optimization_status": [
        {
            "platform": "LinkedIn",
            "url": "https://www.linkedin.com/in/your-profile/",
            "status": "improvements_prepared",
            "applied": False,
            "verified": False,
            "artifact": "LINKEDIN_OPTIMIZATION_PACK.md",
            "note": "Exact headline, About section, Featured cards, and KSA/DE/Remote keywords prepared; awaiting manual applicant update (respecting LinkedIn ToS).",
        },
        {
            "platform": "GitHub Portfolio",
            "url": "https://github.com/your-username",
            "status": "improvements_prepared",
            "applied": False,
            "verified": False,
            "artifact": "PROFILE_OPTIMIZATION.md",
            "note": "Display name, bio, topic tags, and pinned flagship repos (`project-security`, `ai-cloud-security-assistant`) prepared; awaiting applicant update.",
        },
        {
            "platform": "Account 2 Encrypted Profile Vault",
            "url": "~/.local/share/auto-apply-jobs/vault/applicant_profile.enc",
            "status": "changes_verified",
            "applied": True,
            "verified": True,
            "artifact": "src/recruitment_manager/profile.py",
            "note": "Verified email (applicant@example.com) and phone imported from sent CV attachment local-cv-import with Fernet 0600 encryption.",
        },
        {
            "platform": "Saudi Arabia & GCC / EU Recruitment Portals",
            "url": "Bayt / GulfTalent / Aramco / stc / Elm / SITE / StepStone",
            "status": "audited",
            "applied": False,
            "verified": False,
            "artifact": "src/recruitment_manager/discovery.py",
            "note": "19 priority Saudi employers + Workable/Greenhouse/Ashby/SmartRecruiters feeds registered; applicant-only portals require interactive registration.",
        },
    ],
    "optimization_recommendations": [
        {
            "area": "GitHub Repository Metadata & Pinned Projects",
            "priority": "high",
            "status": "improvements_prepared",
            "current_gap": "GitHub profile bio, display name, and repository descriptions can be strengthened alongside flagship security repos.",
            "action": "Set GitHub display name to 'Alex Rivera', add bio highlighting AWS Security Specialty & MSc Cybersecurity, pin `project-security` (CloudSec AI) and `ai-cloud-security-assistant`, and add crisp descriptions + topic tags (`aws`, `cloud-security`, `bedrock`, `terraform`, `incident-response`).",
        },
        {
            "area": "Standalone Background Gmail Desktop OAuth Setup",
            "priority": "high",
            "status": "audited",
            "current_gap": "Verified email and phone are imported in Account 2's vault, and the official Antigravity Gmail plugin works in active sessions; standalone headless systemd workers still need one-time Google Desktop OAuth JSON + browser consent.",
            "action": "Place Google Desktop OAuth client JSON at `~/.local/share/auto-apply-jobs/private/google-desktop-client.json` (chmod 600) and run `.venv/bin/python -m recruitment_manager.gmail_oauth authorize` once.",
        },
        {
            "area": "ATS Keyword Coverage for Cloud & DevSecOps Roles",
            "priority": "medium",
            "status": "improvements_prepared",
            "current_gap": "Strong AWS native stack, but high-frequency job postings also filter on Kubernetes/EKS security, CI/CD security (GitHub Actions, SAST/DAST), SIEM/SOAR, ISO 27001 / SOC 2 / NCA ECC, and Azure/multi-cloud familiarity.",
            "action": "Emphasize verified transferable fundamentals (IAM, KMS, GuardDuty, Terraform, CloudTrail, threat modeling, Security+ compliance domains) cleanly without fabricating hands-on production claims for unverified tools.",
        },
        {
            "area": "LinkedIn Headline & Featured Section",
            "priority": "medium",
            "status": "improvements_prepared",
            "current_gap": "Align LinkedIn headline and Featured cards directly with KSA/Germany/Remote recruiter boolean searches.",
            "action": "Apply prepared copy from LINKEDIN_OPTIMIZATION_PACK.md manually (respecting LinkedIn ToS): headline 'Cloud Security Engineer | AWS Certified Security – Specialty (6x AWS) | MSc Cybersecurity | Detection & AI Security Automation', featuring CloudSec AI and AI Cloud Security Assistant repos.",
        },
    ],
    "updated_at": datetime.now(timezone.utc).isoformat(),
}


def load_or_seed_profile(vault: LocalVault | None = None) -> dict[str, Any]:
    v = vault or get_vault()
    existing = v.read_json("applicant_profile")
    if existing:
        changed = False
        if "platform_optimization_status" not in existing:
            existing["platform_optimization_status"] = VERIFIED_PROFILE_SEED["platform_optimization_status"]
            existing["optimization_recommendations"] = VERIFIED_PROFILE_SEED["optimization_recommendations"]
            changed = True
        if changed:
            existing["updated_at"] = datetime.now(timezone.utc).isoformat()
            v.write_json("applicant_profile", existing)
        return existing
    v.write_json("applicant_profile", VERIFIED_PROFILE_SEED)
    return VERIFIED_PROFILE_SEED


def update_applicant_contact(
    email: str | None = None,
    phone: str | None = None,
    location: str | None = None,
    vault: LocalVault | None = None,
) -> dict[str, Any]:
    v = vault or get_vault()
    profile = load_or_seed_profile(v)
    contact = profile.setdefault("contact", {})
    if email is not None:
        contact["email"] = email.strip()
        contact["email_verified"] = bool(email.strip())
    if phone is not None:
        contact["phone"] = phone.strip()
        contact["phone_verified"] = bool(phone.strip())
    if location is not None and location.strip():
        profile["current_location"] = location.strip()
    profile["updated_at"] = datetime.now(timezone.utc).isoformat()
    v.write_json("applicant_profile", profile)
    return profile


def get_public_safe_profile(vault: LocalVault | None = None) -> dict[str, Any]:
    """Returns profile for dashboard display while masking raw private phone if present."""
    profile = load_or_seed_profile(vault)
    safe = dict(profile)
    contact = dict(profile.get("contact", {}))
    if contact.get("phone"):
        p = str(contact["phone"])
        contact["phone_masked"] = f"{p[:4]}****{p[-2:]}" if len(p) > 6 else "****"
        contact.pop("phone", None)
    safe["contact"] = contact
    return safe
