"""ATS platform detection, route qualification, and reusable field-mapping registry."""

from __future__ import annotations

from urllib.parse import urlparse

from sqlalchemy.orm import Session

from recruitment_manager.models import AtsMapping

ATS_TEMPLATES: dict[str, dict] = {
    "greenhouse": {
        "hosts": ("boards.greenhouse.io", "job-boards.greenhouse.io", "greenhouse.io"),
        "portal_domain": "boards.greenhouse.io",
        "field_mappings": {
            "first_name": "input#first_name, input[name='job_application[first_name]']",
            "last_name": "input#last_name, input[name='job_application[last_name]']",
            "email": "input#email, input[name='job_application[email]']",
            "phone": "input#phone, input[name='job_application[phone]']",
            "resume": "input[type='file'][name*='resume'], input#resume",
            "cover_letter": "input[type='file'][name*='cover_letter']",
            "linkedin": "input[autocomplete='url'], input[aria-label*='LinkedIn']",
            "github": "input[aria-label*='GitHub'], input[aria-label*='Website']",
        },
        "document_requirements": {"resume_required": True, "max_mb": 5, "formats": ["pdf"]},
        "confirmation_patterns": [
            "thank you for applying",
            "application has been received",
            "we have received your application",
            "confirmation",
        ],
    },
    "lever": {
        "hosts": ("jobs.lever.co", "jobs.eu.lever.co", "lever.co"),
        "portal_domain": "jobs.lever.co",
        "field_mappings": {
            "full_name": "input[name='name']",
            "email": "input[name='email']",
            "phone": "input[name='phone']",
            "resume": "input[type='file'][name='resume']",
            "linkedin": "input[name='urls[LinkedIn]']",
            "github": "input[name='urls[GitHub]']",
        },
        "document_requirements": {"resume_required": True, "max_mb": 5, "formats": ["pdf"]},
        "confirmation_patterns": ["application submitted", "thank you for your application"],
    },
    "ashby": {
        "hosts": ("jobs.ashbyhq.com", "ashbyhq.com"),
        "portal_domain": "jobs.ashbyhq.com",
        "field_mappings": {
            "full_name": "input[name='_systemfield_name']",
            "email": "input[name='_systemfield_email']",
            "resume": "input[type='file'][name='_systemfield_resume']",
            "linkedin": "input[aria-label*='LinkedIn']",
        },
        "document_requirements": {"resume_required": True, "max_mb": 10, "formats": ["pdf"]},
        "confirmation_patterns": ["application received", "thanks for applying"],
    },
    "smartrecruiters": {
        "hosts": ("jobs.smartrecruiters.com", "careers.smartrecruiters.com", "smartrecruiters.com"),
        "portal_domain": "jobs.smartrecruiters.com",
        "field_mappings": {
            "first_name": "input[name='firstName']",
            "last_name": "input[name='lastName']",
            "email": "input[name='email']",
            "phone": "input[name='phoneNumber']",
            "resume": "input[type='file']",
        },
        "document_requirements": {"resume_required": True, "max_mb": 5, "formats": ["pdf"]},
        "confirmation_patterns": ["application submitted", "thank you for applying"],
    },
    "workday": {
        "hosts": ("myworkdayjobs.com", "wd1.myworkdayjobs.com", "wd3.myworkdayjobs.com", "wd5.myworkdayjobs.com"),
        "portal_domain": "myworkdayjobs.com",
        "field_mappings": {
            "account_required": True,
            "first_name": "input[data-automation-id='legalNameSection_firstName']",
            "last_name": "input[data-automation-id='legalNameSection_lastName']",
            "resume": "input[data-automation-id='file-upload-input-ref']",
        },
        "document_requirements": {"resume_required": True, "max_mb": 5, "formats": ["pdf"]},
        "confirmation_patterns": ["application submitted", "thank you for applying", "candidate home"],
    },
    "sap_successfactors": {
        "hosts": ("successfactors.com", "successfactors.eu", "sapsf.com", "sapsf.eu"),
        "portal_domain": "successfactors.eu",
        "field_mappings": {"account_required": True, "resume": "input[type='file']"},
        "document_requirements": {"resume_required": True, "max_mb": 5, "formats": ["pdf"]},
        "confirmation_patterns": ["your application has been sent", "application received"],
    },
    "oracle_recruiting": {
        "hosts": ("oraclecloud.com",),
        "portal_domain": "fa.oraclecloud.com",
        "field_mappings": {"email": "input[type='email']", "resume": "input[type='file']"},
        "document_requirements": {"resume_required": True, "max_mb": 5, "formats": ["pdf"]},
        "confirmation_patterns": ["thank you for applying", "application confirmed"],
    },
    "taleo": {
        "hosts": ("taleo.net",),
        "portal_domain": "taleo.net",
        "field_mappings": {"account_required": True, "resume": "input[type='file']"},
        "document_requirements": {"resume_required": True, "max_mb": 5, "formats": ["pdf"]},
        "confirmation_patterns": ["submission completed", "thank you for your submission"],
    },
    "icims": {
        "hosts": ("icims.com",),
        "portal_domain": "careers.icims.com",
        "field_mappings": {"email": "input[type='email']", "resume": "input[type='file']"},
        "document_requirements": {"resume_required": True, "max_mb": 5, "formats": ["pdf"]},
        "confirmation_patterns": ["thank you for submitting", "application received"],
    },
    "teamtailor": {
        "hosts": ("teamtailor.com",),
        "portal_domain": "teamtailor.com",
        "field_mappings": {
            "first_name": "input[name='candidate[first_name]']",
            "last_name": "input[name='candidate[last_name]']",
            "email": "input[name='candidate[email]']",
            "resume": "input[type='file']",
        },
        "document_requirements": {"resume_required": True, "max_mb": 10, "formats": ["pdf"]},
        "confirmation_patterns": ["thank you for your application", "we got your application"],
    },
    "recruitee": {
        "hosts": ("recruitee.com",),
        "portal_domain": "recruitee.com",
        "field_mappings": {
            "full_name": "input[name='candidate[name]']",
            "email": "input[name='candidate[email]']",
            "resume": "input[type='file']",
        },
        "document_requirements": {"resume_required": True, "max_mb": 10, "formats": ["pdf"]},
        "confirmation_patterns": ["application received", "thank you for applying"],
    },
    "linkedin_supported": {
        "hosts": ("linkedin.com",),
        "portal_domain": "www.linkedin.com",
        "field_mappings": {"manual_or_external_redirect_only": True},
        "document_requirements": {"resume_required": True, "max_mb": 5, "formats": ["pdf"]},
        "confirmation_patterns": ["your application was sent"],
    },
    "official_company_portal": {
        "hosts": (),
        "portal_domain": "official-company-portal.local",
        "field_mappings": {"inspect_per_employer": True},
        "document_requirements": {"resume_required": True, "max_mb": 5, "formats": ["pdf"]},
        "confirmation_patterns": ["thank you for applying", "application received", "confirmation"],
    },
}


def detect_ats_type(url: str) -> str:
    host = (urlparse(url).hostname or "").lower()
    for ats_name, cfg in ATS_TEMPLATES.items():
        for h in cfg["hosts"]:
            if host == h or host.endswith(f".{h}"):
                return ats_name
    if "arbeitnow.com" in host:
        return "official_company_portal"
    if "remotive.com" in host:
        return "official_company_portal"
    return "official_company_portal"


def seed_ats_mappings(session: Session) -> int:
    created = 0
    for ats_name, cfg in ATS_TEMPLATES.items():
        domain = cfg["portal_domain"]
        existing = session.query(AtsMapping).filter_by(portal_domain=domain).first()
        if not existing:
            session.add(
                AtsMapping(
                    ats_type=ats_name,
                    portal_domain=domain,
                    permitted_route_verified=False,  # Per-employer permission always verified separately
                    field_mappings_json=cfg["field_mappings"],
                    document_requirements_json=cfg["document_requirements"],
                    confirmation_patterns_json=cfg["confirmation_patterns"],
                    verified_runs=0,
                )
            )
            created += 1
    return created
