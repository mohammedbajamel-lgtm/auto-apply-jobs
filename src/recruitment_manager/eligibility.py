"""Applicant eligibility scoring, Tier 1-3 geographic ranking, and strict 10-state vacancy classification."""

from __future__ import annotations

import re
from typing import Any

from sqlalchemy.orm import Session

from recruitment_manager.discovery import (
    EXCLUDED_TITLE_PATTERNS,
    TIER1_COUNTRIES,
    TIER2_COUNTRIES,
    TIER3_COUNTRIES,
    classify_location,
)
from recruitment_manager.models import Opportunity
from recruitment_manager.profile import load_or_seed_profile

HARD_DISQUALIFIERS = [
    (re.compile(r"(?i)(top secret|ts/sci|active\s+secret\s+clearance|u\.s\.\s+citizenship\s+required|must\s+be\s+a\s+u\.s\.\s+citizen|uk\s+sc\s+clearance\s+required)"), "Requires citizenship or national security clearance"),
    (re.compile(r"(?i)(saudi\s+national\b|saudi\s+only\b|saudis\s+only\b|saudi\s+citizens?\s+only|tamheer\s+program|emirati\s+national\b|uae\s+national\s+only)"), "Nationality restriction (Saudi/Emirati nationals only)"),
    (re.compile(r"(?i)(unable\s+to\s+sponsor|no\s+visa\s+sponsorship|cannot\s+sponsor\s+visas|must\s+already\s+have\s+work\s+authorization\s+without\s+sponsorship)"), "Explicitly states no visa sponsorship"),
    (re.compile(r"(?i)(8\+\s+years|10\+\s+years|12\+\s+years|15\+\s+years)\s+of\s+(experience|relevant)"), "Requires 8+ years senior experience beyond verified profile"),
    (re.compile(r"(?i)(fluent\s+german\s+required|c1\s+german|native\s+german|fließende\s+deutschkenntnisse|sehr\s+gute\s+deutschkenntnisse|deutsch\s+in\s+wort\s+und\s+schrift)"), "Requires fluent German (C1/native)"),
]

SPONSORSHIP_POSITIVE = re.compile(
    r"(?i)(visa\s+sponsorship|relocation\s+package|relocation\s+assistance|blue\s+card|work\s+permit\s+support|iqama\s+transfer|sponsor\s+visa)"
)

SALARY_PATTERN = re.compile(
    r"(?i)(USD|EUR|GBP|SAR|AED|CHF|MYR|SGD|\$|€|£)\s?(\d{2,3}(?:,\d{3})+|\d{2,3}k)\s*(?:-|to|–)\s*(?:USD|EUR|GBP|SAR|AED|CHF|MYR|SGD|\$|€|£)?\s?(\d{2,3}(?:,\d{3})+|\d{2,3}k)"
)


def _parse_amount(token: str) -> int | None:
    t = token.lower().replace(",", "").strip()
    if t.endswith("k"):
        try:
            return int(float(t[:-1]) * 1000)
        except ValueError:
            return None
    try:
        return int(t)
    except ValueError:
        return None


def extract_salary(text: str, existing: str | None = None) -> tuple[str | None, int | None, int | None, str | None]:
    source = f"{existing or ''} {text}"
    m = SALARY_PATTERN.search(source)
    if not m:
        return existing, None, None, None
    cur_raw, lo_raw, hi_raw = m.group(1), m.group(2), m.group(3)
    cur_map = {"$": "USD", "€": "EUR", "£": "GBP"}
    currency = cur_map.get(cur_raw, cur_raw.upper())
    lo, hi = _parse_amount(lo_raw), _parse_amount(hi_raw)
    text_out = existing or (f"{currency} {lo:,} – {hi:,}" if (lo and hi) else None)
    return text_out, lo, hi, currency


def build_applicant_keyword_set(profile: dict[str, Any]) -> set[str]:
    tokens = {
        "aws", "amazon web services", "iam", "guardduty", "eventbridge", "lambda",
        "step functions", "kms", "cloudtrail", "cloudwatch", "s3", "dynamodb", "vpc",
        "bedrock", "terraform", "python", "linux", "ci/cd", "devsecops", "cloud security",
        "cybersecurity", "incident response", "threat modeling", "detection", "siem",
        "soar", "soc", "vulnerability", "ethical hacking", "ai security", "llm security",
        "api security", "serverless", "docker", "security", "cloud", "gdpr", "iso 27001",
        "nca", "sama", "nist", "zero trust", "solutions architect", "security+", "ceh",
        "training", "instructor", "consulting",
    }
    for proj in profile.get("portfolio_projects", []):
        for tech in proj.get("stack", []):
            tokens.add(tech.lower())
    return tokens


def select_cv_strategy(country: str, region: str) -> str:
    if "GCC" in region or country in ("Saudi Arabia", "UAE", "Qatar", "Bahrain", "Oman"):
        return "saudi_arabia_gcc"
    if "Europe" in region or country in TIER2_COUNTRIES or country == "Germany":
        return "germany_europe"
    return "international_remote"


def evaluate_opportunity(opp: Opportunity, profile: dict[str, Any] | None = None) -> dict[str, Any]:
    prof = profile or load_or_seed_profile()
    applicant_kw = build_applicant_keyword_set(prof)

    # Re-normalize location & country accurately (fixes any older misclassified rows)
    country, region, remote_type = classify_location(
        opp.location or "", opp.remote_type == "remote", source_url=opp.official_apply_url
    )
    opp.country = country
    opp.region = region
    opp.remote_type = remote_type

    full_text = f"{opp.title}\n{opp.location}\n{opp.description_text or ''}"
    lower = full_text.lower()

    disqualifiers: list[str] = []
    nationality_restricted = False
    if EXCLUDED_TITLE_PATTERNS.search(opp.title):
        disqualifiers.append("Title outside target engineering/security/training scope")

    if country in ("India", "United States") and remote_type != "remote" and (opp.visa_sponsorship or "") not in ("sponsored", "available"):
        disqualifiers.append(f"Onsite location outside Tier 1–3 target geographies ({country})")

    for pattern, reason in HARD_DISQUALIFIERS:
        if pattern.search(full_text):
            if "sponsorship" in reason.lower() and remote_type == "remote" and country == "Remote":
                continue
            if "nationality restriction" in reason.lower():
                nationality_restricted = True
            disqualifiers.append(reason)

    job_kws = list(opp.keywords_json or [])
    matched_kws = [kw for kw in job_kws if kw.lower() in applicant_kw]
    missing_kws = [kw for kw in job_kws if kw.lower() not in applicant_kw]

    if job_kws:
        ats_score = round((len(matched_kws) / len(job_kws)) * 100.0, 1)
    else:
        title_hits = sum(1 for k in ("security", "cloud", "aws", "cyber", "devsecops", "detection", "sre", "devops", "ai", "instructor", "trainer") if k in opp.title.lower())
        ats_score = min(85.0, 40.0 + title_hits * 15.0)

    # Domain fit (0-40): strictly prioritize Core Cloud Security / Cybersecurity / AWS / DevSecOps / Instruction
    title_l = opp.title.lower()
    if any(k in title_l for k in (
        "cloud security", "aws security", "ai security", "devsecops", "security automation",
        "detection engineer", "incident response", "aws instructor", "aws trainer", "cloud trainer",
    )):
        domain_score = 40.0
        role_priority_tier = "core_primary"
    elif any(k in title_l for k in (
        "cybersecurity", "cyber security", "security engineer", "security analyst",
        "security architect", "security operations", "appsec", "soc ", "iam engineer", "infosec",
    )):
        domain_score = 36.0
        role_priority_tier = "core_primary"
    elif any(k in title_l for k in (
        "cloud engineer", "aws engineer", "aws cloud", "cloud operations", "cloud consulting",
        "cloud consultant", "cloud infrastructure", "devops", "sre", "site reliability", "solutions architect",
    )):
        domain_score = 31.0
        role_priority_tier = "core_cloud"
    else:
        # Secondary SWE / Backend / AI-ML / MLOps roles only qualify if verified AWS/Security stack genuinely matches
        has_verified_stack = any(k in lower for k in ("aws", "security", "cloud", "terraform", "guardduty", "iam", "bedrock"))
        domain_score = 18.0 if has_verified_stack else 10.0
        role_priority_tier = "secondary_adjacent"

    # Penalize explicitly "Senior" roles slightly so Junior/Mid/Intermediate rank ahead
    if re.search(r"(?i)\bsenior\b|\bsr\.\b", opp.title):
        domain_score -= 6.0

    # Geography Tier & Sponsorship (0-28)
    sponsorship = opp.visa_sponsorship or "unknown"
    if SPONSORSHIP_POSITIVE.search(full_text):
        sponsorship = "sponsored"
    elif remote_type == "remote" and country == "Remote":
        sponsorship = "remote_no_visa_needed"
    elif country == "Malaysia":
        sponsorship = "local_residence_malaysia"
    elif any("sponsorship" in d.lower() for d in disqualifiers):
        sponsorship = "not_sponsored"

    geo_tier = "Tier 1" if country in TIER1_COUNTRIES else ("Tier 2" if country in TIER2_COUNTRIES else ("Tier 3" if country in TIER3_COUNTRIES else "Other"))
    region_score = {"Tier 1": 24.0, "Tier 2": 20.0, "Tier 3": 17.0, "Other": 6.0}[geo_tier]
    if sponsorship in ("sponsored", "remote_no_visa_needed", "local_residence_malaysia"):
        region_score = min(28.0, region_score + 4.0)

    # Direct ATS / Official Direct-Email bonus (prioritize actionable zero-CAPTCHA & official ATS routes)
    if opp.ats_type == "direct_email":
        ats_bonus = 8.0
    elif opp.ats_type in ("greenhouse", "lever", "ashby", "smartrecruiters", "workable"):
        ats_bonus = 6.0
    else:
        ats_bonus = 2.0

    # Credential fit (0-12)
    cred_score = 9.0
    if "aws" in lower or "cloud" in lower:
        cred_score += 2.0
    if any(k in lower for k in ("security+", "ceh", "master", "msc", "computer science", "bedrock", "terraform", "python")):
        cred_score += 1.0
    cred_score = min(12.0, cred_score)

    total_score = round(min(100.0, max(0.0, domain_score + region_score + cred_score + ats_bonus + (ats_score * 0.16))), 1)

    # Strict 10-category operational classification (separating verified eligibility from unresolved sponsorship)
    if opp.freshness_status == "expired":
        status = "ineligible"
        operational_class = "expired"
    elif nationality_restricted:
        status = "ineligible"
        operational_class = "ineligible_nationality_restriction"
        total_score = min(total_score, 25.0)
    elif disqualifiers:
        status = "ineligible"
        operational_class = "not_suitable"
        total_score = min(total_score, 35.0)
    elif total_score >= 72.0:
        status = "eligible"
        if sponsorship in ("sponsored", "available", "remote_no_visa_needed", "local_residence_malaysia"):
            operational_class = "verified_eligible"
        elif sponsorship == "unknown" and country not in ("Remote", "Malaysia"):
            operational_class = "sponsorship_unresolved"
        else:
            operational_class = "verified_eligible"
    elif total_score >= 58.0:
        status = "stretch"
        operational_class = "eligibility_unresolved"
    else:
        status = "ineligible"
        operational_class = "not_suitable"

    sal_text, sal_min, sal_max, sal_cur = extract_salary(full_text, opp.salary_text)
    opp.salary_text = sal_text
    opp.salary_min = sal_min
    opp.salary_max = sal_max
    opp.salary_currency = sal_cur
    opp.visa_sponsorship = sponsorship
    opp.ats_keyword_score = ats_score
    opp.eligibility_score = total_score
    opp.eligibility_status = status
    opp.cv_strategy = select_cv_strategy(opp.country, opp.region)
    opp.eligibility_reasons_json = {
        "operational_classification": operational_class,
        "role_priority_tier": role_priority_tier,
        "geo_tier": geo_tier,
        "matched_keywords": matched_kws,
        "missing_keywords": missing_kws[:10],
        "disqualifiers": disqualifiers,
        "domain_score": domain_score,
        "region_score": region_score,
        "credential_score": cred_score,
        "cv_strategy": opp.cv_strategy,
    }
    return {
        "opportunity_id": opp.id,
        "status": status,
        "operational_classification": operational_class,
        "geo_tier": geo_tier,
        "eligibility_score": total_score,
        "ats_keyword_score": ats_score,
        "visa_sponsorship": sponsorship,
        "cv_strategy": opp.cv_strategy,
    }


def evaluate_pending_opportunities(session: Session, reassess_all: bool = False) -> dict[str, int]:
    profile = load_or_seed_profile()
    q = session.query(Opportunity)
    if not reassess_all:
        q = q.filter(Opportunity.eligibility_status == "pending")
    opps = q.all()
    counts = {"evaluated": 0, "eligible": 0, "stretch": 0, "ineligible": 0}
    for opp in opps:
        res = evaluate_opportunity(opp, profile)
        counts["evaluated"] += 1
        counts[res["status"]] = counts.get(res["status"], 0) + 1
    return counts
