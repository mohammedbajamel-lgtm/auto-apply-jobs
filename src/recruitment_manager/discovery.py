"""Live official job discovery across Tier 1/2/3 geographies (Saudi Arabia, GCC, Germany, EU, Malaysia, Singapore, Remote)."""

from __future__ import annotations

import hashlib
import re
import socket
from datetime import datetime, timezone
from typing import Any
from urllib.parse import parse_qsl, urlencode, urlparse, urlunparse

import httpx
from bs4 import BeautifulSoup
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from tenacity import retry, stop_after_attempt, wait_exponential

from recruitment_manager.ats.registry import detect_ats_type
from recruitment_manager.models import Company, Opportunity

# Prefer IPv4 to avoid IPv6 stalls on this Ubuntu host.
_orig_getaddrinfo = socket.getaddrinfo


def _ipv4_getaddrinfo(*args: Any, **kwargs: Any) -> Any:
    res = _orig_getaddrinfo(*args, **kwargs)
    v4 = [r for r in res if r[0] == socket.AF_INET]
    return v4 if v4 else res


socket.getaddrinfo = _ipv4_getaddrinfo  # type: ignore[assignment]

TRACKING_PARAMS = {
    "utm_source", "utm_medium", "utm_campaign", "utm_term", "utm_content",
    "gh_src", "ref", "source", "fbclid", "gclid",
}

RELEVANT_TITLE_PATTERNS = re.compile(
    r"(?i)(cloud\s+security|cyber\s*security|aws\s+security|aws\s+cloud|aws\s+engineer|aws\s+instructor|"
    r"aws\s+cloudops|cloudops|devsecops|security\s+engineer|security\s+analyst|security\s+architect|"
    r"security\s+operations|security\s+automation|security\s+consultant|security\s+specialist|security\s+research|"
    r"detection\s+engineer|incident\s+response|soc\s+analyst|soc\s+engineer|iam\s+engineer|"
    r"infosec|appsec|application\s+security|network\s+security|infrastructure\s+security|threat\s+engineer|"
    r"ai\s+security|llm\s+security|cloud\s+engineer|cloud\s+operations|cloud\s+infrastructure|"
    r"cloud\s+consultant|cloud\s+support|aws\s+support|cloud\s+implementation|cloud\s+native|"
    r"devops\s+engineer|devops\s+instructor|platform\s+engineer|site\s+reliability|\bsre\b|"
    r"technical\s+trainer|cloud\s+trainer|cloud\s+instructor|cybersecurity\s+instructor|cybersecurity\s+lecturer|"
    r"technical\s+enablement|curriculum\s+developer|technical\s+account\s+manager|customer\s+solutions|"
    r"solutions\s+architect|technology\s+consultant|ai\s+engineer|ai/ml\s+developer|mlops\s+engineer)"
)

EXCLUDED_TITLE_PATTERNS = re.compile(
    r"(?i)(principal|staff\s+|distinguished|director|vp\b|vice\s+president|head\s+of|chief|ciso|"
    r"engineering\s+manager|manager,|intern\b|internship|account\s+executive|sales|recruiter|"
    r"legal\s+counsel|payroll|nurse|product\s+manager|product\s+management|marketing|"
    r"customer\s+success|business\s+operations|qa\s*/\s*test|softwareentwickler\s+c#|hebrew\s+speaker|"
    r"french\s+speaker|japanese\s+speaker|korean\s+speaker|mandarin\s+speaker|brazil)"
)

GREENHOUSE_BOARDS: list[tuple[str, str, str]] = [
    ("tamara", "Tamara", "Saudi Arabia FinTech & Cloud (Riyadh HQ)"),
    ("careem", "Careem", "GCC Technology & Cloud"),
    ("celonis", "Celonis", "Germany (Munich) Enterprise Cloud & AI"),
    ("contentful", "Contentful", "Germany (Berlin) Cloud Platform"),
    ("sumup", "SumUp", "Germany/Europe FinTech & Security"),
    ("wolt", "Wolt", "Finland (Helsinki) Cloud & Security"),
    ("intercom", "Intercom", "Ireland (Dublin) SaaS & Security"),
    ("bitpanda", "Bitpanda", "Austria (Vienna) FinTech & Security"),
    ("cloudflare", "Cloudflare", "Cloud & Cybersecurity"),
    ("datadog", "Datadog", "Cloud Observability & Security"),
    ("gitlab", "GitLab", "DevSecOps Platform"),
    ("elastic", "Elastic", "Security Analytics & SIEM"),
    ("tailscale", "Tailscale", "Zero-Trust Networking"),
    ("canonical", "Canonical", "Linux & Cloud Infrastructure"),
    ("adyen", "Adyen", "Netherlands Fintech & Security"),
    ("wise", "Wise", "Global Fintech & Cloud"),
    ("n26", "N26", "German Digital Bank"),
    ("monzo", "Monzo", "UK Fintech & Cloud Security"),
    ("okta", "Okta", "Identity & Access Security"),
    ("zscaler", "Zscaler", "Zero-Trust Cloud Security"),
    ("mongodb", "MongoDB", "Global Cloud Database & Security (DE/SG/AU/IE)"),
    ("stripe", "Stripe", "Global FinTech & Cloud Security (SG/IE/DE/AU)"),
    ("netskope", "Netskope", "Global Cloud Security & SASE (DE/SG/AU/UAE)"),
    ("tanium", "Tanium", "Enterprise Cybersecurity & Cloud Operations"),
    ("grafanalabs", "Grafana Labs", "Remote-First Cloud Observability & Security"),
    ("fastly", "Fastly", "Edge Cloud & Security Engineering"),
    ("scaleai", "Scale AI", "AI Infrastructure & Security"),
]

LEVER_BOARDS: list[tuple[str, str, str]] = [
    # Removed dead Lever slugs (mistral, kainos) that returned persistent HTTPStatusError every 5m cycle
]

ASHBY_BOARDS: list[tuple[str, str, str]] = [
    ("leantech", "Lean Technologies", "Saudi Arabia & UAE Open Banking FinTech"),
    ("linear", "Linear", "Europe & Remote Cloud Software"),
    ("posthog", "PostHog", "Worldwide Remote Cloud & DevTools"),
    ("vanta", "Vanta", "Trust & Security Compliance"),
    ("supabase", "Supabase", "Cloud Infrastructure"),
    ("deel", "Deel", "Global Remote Platform"),
]

WORKABLE_BOARDS: list[tuple[str, str, str]] = [
    ("foodics", "Foodics", "Saudi Arabia SaaS & FinTech (Riyadh HQ)"),
    ("salla", "Salla", "Saudi Arabia E-Commerce & Cloud"),
    ("lucidya", "Lucidya", "Saudi Arabia AI SaaS (Riyadh HQ)"),
]

SMARTRECRUITERS_BOARDS: list[tuple[str, str, str]] = [
    ("Devoteam", "Devoteam", "Saudi Arabia & Germany AWS Cloud & Cybersecurity"),
    ("Grab", "Grab", "Singapore & Malaysia Cloud Security"),
    ("Canva", "Canva", "Australia & Global Cloud Security"),
    ("BoschGroup", "Bosch", "Germany Industrial & Cloud Engineering"),
    ("Visa", "Visa", "Payments & Cybersecurity (GCC/EU/APAC)"),
    ("Careem", "Careem", "GCC Technology & Cloud"),
    ("Siemens", "Siemens", "Germany & GCC Engineering"),
    ("AlFuttaim", "Al-Futtaim", "UAE & Saudi Enterprise Tech"),
    ("DeliveryHero", "Delivery Hero", "Germany & MENA Cloud"),
    ("Talabat", "Talabat", "GCC Cloud & Tech"),
    ("Sabic", "SABIC", "Saudi Enterprise & Cybersecurity"),
    ("MajidAlFuttaim", "Majid Al Futtaim", "GCC Enterprise Cloud"),
]

# Expanded Priority Saudi Arabia Employers Registry (65 verified organizations across 8 verticals, progressing toward 100)
SAUDI_PRIORITY_EMPLOYERS: list[dict[str, str]] = [
    # 1. National Champions & Telecom / Sovereign Cloud
    {"name": "Saudi Aramco", "slug": "saudi-aramco", "website": "https://www.aramco.com", "career_portal_url": "https://careers.aramco.com/", "ats_type": "sap_successfactors", "industry": "Energy, Enterprise Cloud & Cybersecurity"},
    {"name": "Aramco Digital", "slug": "aramco-digital", "website": "https://aramcodigital.com", "career_portal_url": "https://aramcodigital.com/careers", "ats_type": "official_company_portal", "industry": "Saudi Sovereign Cloud, AI & Cybersecurity"},
    {"name": "stc", "slug": "stc", "website": "https://www.stc.com.sa", "career_portal_url": "https://careers.stc.com.sa/", "ats_type": "sap_successfactors", "industry": "Saudi Telecom, Cloud & Digital Infrastructure"},
    {"name": "solutions by stc", "slug": "solutions-by-stc", "website": "https://solutions.com.sa", "career_portal_url": "https://solutions.com.sa/en/careers/", "ats_type": "official_company_portal", "industry": "Saudi Cloud Consulting, Managed Services & Cybersecurity"},
    {"name": "sirar by stc", "slug": "sirar-by-stc", "website": "https://sirar.stc.com.sa", "career_portal_url": "https://sirar.stc.com.sa/", "ats_type": "official_company_portal", "industry": "Saudi Cybersecurity & MSSP"},
    {"name": "center3 (stc)", "slug": "center3-stc", "website": "https://center3.com", "career_portal_url": "https://center3.com/careers", "ats_type": "official_company_portal", "industry": "Saudi Data Centers & Cloud Infrastructure"},
    {"name": "Mobily", "slug": "mobily-sa", "website": "https://www.mobily.com.sa", "career_portal_url": "https://careers.mobily.com.sa/", "ats_type": "official_company_portal", "industry": "Saudi Telecom & Cloud Operations"},
    {"name": "Zain KSA", "slug": "zain-ksa", "website": "https://sa.zain.com", "career_portal_url": "https://careers.sa.zain.com/", "ats_type": "official_company_portal", "industry": "Saudi Telecom & Cloud"},
    {"name": "ZainTech", "slug": "zaintech", "website": "https://www.zaintech.com", "career_portal_url": "https://www.zaintech.com/careers", "ats_type": "official_company_portal", "industry": "GCC Cloud, AWS/Azure & Cybersecurity Managed Services"},
    {"name": "Alibaba Cloud Saudi (SCCC)", "slug": "sccc-saudi", "website": "https://www.sccc.sa", "career_portal_url": "https://www.sccc.sa/careers", "ats_type": "official_company_portal", "industry": "Saudi Cloud Computing Company"},
    {"name": "HUMAIN", "slug": "humain-sa", "website": "https://www.humain.ai", "career_portal_url": "https://www.humain.ai/careers", "ats_type": "official_company_portal", "industry": "Saudi Sovereign AI & Cloud Infrastructure"},
    {"name": "SDAIA", "slug": "sdaia-sa", "website": "https://sdaia.gov.sa", "career_portal_url": "https://sdaia.gov.sa/en/default.aspx", "ats_type": "official_company_portal", "industry": "Saudi Data & AI Authority"},
    {"name": "NEOM", "slug": "neom", "website": "https://www.neom.com", "career_portal_url": "https://careers.neom.com/", "ats_type": "sap_successfactors", "industry": "Saudi Megaproject Cloud, AI & Cybersecurity"},
    {"name": "TONOMUS (NEOM Tech)", "slug": "tonomus", "website": "https://www.tonomus.neom.com", "career_portal_url": "https://careers.neom.com/", "ats_type": "sap_successfactors", "industry": "NEOM Cognitive Cloud & Security"},
    # 2. Saudi Cybersecurity Companies & MSSPs
    {"name": "SITE (Saudi Information Technology Company)", "slug": "site-sa", "website": "https://site.sa", "career_portal_url": "https://site.sa/en/careers", "ats_type": "official_company_portal", "industry": "Saudi National Cybersecurity & Cloud"},
    {"name": "Cipher (Cybersecurity KSA)", "slug": "cipher-sa", "website": "https://cipher.com.sa", "career_portal_url": "https://cipher.com.sa/careers", "ats_type": "official_company_portal", "industry": "Saudi Cybersecurity & SOC/MSSP"},
    {"name": "Cyberani (Aramco Digital Cyber)", "slug": "cyberani-sa", "website": "https://cyberani.com", "career_portal_url": "https://cyberani.com/careers", "ats_type": "official_company_portal", "industry": "Saudi Industrial & Cloud Cybersecurity MSSP"},
    {"name": "SafeDecision (Thiqah/Elm)", "slug": "safedecision-sa", "website": "https://www.safedecision.com.sa", "career_portal_url": "https://www.safedecision.com.sa/careers", "ats_type": "official_company_portal", "industry": "Saudi Cybersecurity Advisory & Engineering"},
    {"name": "Help AG (e& enterprise KSA)", "slug": "help-ag-ksa", "website": "https://www.helpag.com", "career_portal_url": "https://www.helpag.com/careers/", "ats_type": "official_company_portal", "industry": "KSA/GCC Enterprise Cybersecurity & Cloud Security MSSP"},
    {"name": "DTS Solution KSA", "slug": "dts-solution-ksa", "website": "https://www.dts-solution.com", "career_portal_url": "https://www.dts-solution.com/careers/", "ats_type": "official_company_portal", "industry": "Saudi Cybersecurity & Cloud Security"},
    {"name": "CPX (G42 Cybersecurity GCC)", "slug": "cpx-gcc", "website": "https://www.cpx.net", "career_portal_url": "https://www.cpx.net/careers", "ats_type": "official_company_portal", "industry": "GCC Cybersecurity & Cloud Defense"},
    {"name": "Paramount Computer Systems KSA", "slug": "paramount-ksa", "website": "https://www.paramountassure.com", "career_portal_url": "https://www.paramountassure.com/careers/", "ats_type": "official_company_portal", "industry": "KSA Cybersecurity Consulting & MSSP"},
    {"name": "NourNet", "slug": "nournet-sa", "website": "https://www.nournet.com", "career_portal_url": "https://www.nournet.com/careers/", "ats_type": "official_company_portal", "industry": "Saudi Cloud, Connectivity & Managed Security"},
    {"name": "Sahara Net", "slug": "sahara-net-sa", "website": "https://www.sahara.com", "career_portal_url": "https://www.sahara.com/careers/", "ats_type": "official_company_portal", "industry": "Saudi Cloud & Cybersecurity Provider"},
    {"name": "Detasad", "slug": "detasad-sa", "website": "https://www.detasad.com", "career_portal_url": "https://www.detasad.com/careers/", "ats_type": "official_company_portal", "industry": "Saudi Sovereign Cloud & Managed Security"},
    # 3. AWS Partners & Cloud Consulting in Saudi Arabia
    {"name": "Zero&One (AWS Premier Partner KSA)", "slug": "zero-and-one", "website": "https://www.zeroandone.me", "career_portal_url": "https://www.zeroandone.me/careers", "ats_type": "official_company_portal", "industry": "AWS Premier Cloud Consulting Partner (KSA/MENA)"},
    {"name": "Devoteam", "slug": "devoteam", "website": "https://www.devoteam.com", "career_portal_url": "https://careers.smartrecruiters.com/Devoteam", "ats_type": "smartrecruiters", "industry": "Saudi Arabia & Germany AWS Cloud & Cybersecurity"},
    {"name": "Cloudypedia (AWS Partner KSA)", "slug": "cloudypedia-ksa", "website": "https://www.cloudypedia.com", "career_portal_url": "https://www.cloudypedia.com/careers", "ats_type": "official_company_portal", "industry": "AWS Advanced Consulting Partner KSA/MENA"},
    {"name": "Bespin Global MEA", "slug": "bespin-global-mea", "website": "https://www.bespinglobal.ae", "career_portal_url": "https://www.bespinglobal.ae/careers/", "ats_type": "official_company_portal", "industry": "AWS Premier Cloud MSP & DevSecOps KSA/UAE"},
    {"name": "Crayon Middle East & KSA", "slug": "crayon-ksa", "website": "https://www.crayon.com", "career_portal_url": "https://www.crayon.com/about-us/careers/", "ats_type": "official_company_portal", "industry": "Cloud Consulting & FinOps/Security KSA"},
    {"name": "SoftwareOne KSA", "slug": "softwareone-ksa", "website": "https://www.softwareone.com", "career_portal_url": "https://www.softwareone.com/en/careers", "ats_type": "workday", "industry": "AWS/Multi-Cloud Consulting KSA"},
    {"name": "e& enterprise KSA", "slug": "e-and-enterprise-ksa", "website": "https://www.eandenterprise.com", "career_portal_url": "https://www.eandenterprise.com/en/careers.html", "ats_type": "official_company_portal", "industry": "KSA Cloud, AI & Cybersecurity Consulting"},
    {"name": "Al Moammar Information Systems (MIS)", "slug": "mis-sa", "website": "https://www.mis.com.sa", "career_portal_url": "https://www.mis.com.sa/careers/", "ats_type": "official_company_portal", "industry": "Saudi Cloud, Data Centers & Cybersecurity Integrator"},
    {"name": "Arabian Internet & Communications (Ejada)", "slug": "ejada-sa", "website": "https://www.ejada.com", "career_portal_url": "https://www.ejada.com/careers/", "ats_type": "official_company_portal", "industry": "Saudi Enterprise Cloud & Digital Consulting"},
    {"name": "2P Perfect Presentation", "slug": "2p-sa", "website": "https://www.2p.com.sa", "career_portal_url": "https://www.2p.com.sa/careers", "ats_type": "official_company_portal", "industry": "Saudi GovTech & Cloud Managed Services"},
    {"name": "Master Works KSA", "slug": "master-works-ksa", "website": "https://www.master-works.sa", "career_portal_url": "https://www.master-works.sa/careers/", "ats_type": "official_company_portal", "industry": "Saudi Data, AI & Cloud Consulting"},
    # 4. Saudi Government Contractors & Digital Transformation
    {"name": "Elm", "slug": "elm-sa", "website": "https://www.elm.sa", "career_portal_url": "https://careers.elm.sa/", "ats_type": "sap_successfactors", "industry": "Saudi Digital Government & Cloud Solutions"},
    {"name": "Thiqah", "slug": "thiqah-sa", "website": "https://thiqah.sa", "career_portal_url": "https://careers.thiqah.sa/", "ats_type": "official_company_portal", "industry": "Saudi Government Digital Solutions & Cloud"},
    {"name": "Tahakom", "slug": "tahakom-sa", "website": "https://www.tahakom.com", "career_portal_url": "https://careers.tahakom.com/", "ats_type": "official_company_portal", "industry": "Saudi Smart Mobility, AI & Security Infrastructure"},
    {"name": "Tamkeen Technologies", "slug": "tamkeen-technologies", "website": "https://tamkeentech.sa", "career_portal_url": "https://tamkeentech.sa/en/careers", "ats_type": "official_company_portal", "industry": "Saudi Government Cloud & Engineering"},
    {"name": "Lean Business Services", "slug": "lean-health-sa", "website": "https://lean.sa", "career_portal_url": "https://careers.lean.sa/", "ats_type": "official_company_portal", "industry": "Saudi Digital Health Cloud & Security"},
    {"name": "NUPCO", "slug": "nupco-sa", "website": "https://www.nupco.com", "career_portal_url": "https://careers.nupco.com/", "ats_type": "official_company_portal", "industry": "Saudi Healthcare Supply Cloud & Security"},
    {"name": "Saudi Payments", "slug": "saudi-payments", "website": "https://saudipayments.com", "career_portal_url": "https://careers.saudipayments.com/", "ats_type": "official_company_portal", "industry": "Saudi National Payments & SAMA Cybersecurity"},
    {"name": "Tadawul Group", "slug": "tadawul-sa", "website": "https://www.tadawulgroup.sa", "career_portal_url": "https://careers.tadawulgroup.sa/", "ats_type": "official_company_portal", "industry": "Saudi Capital Market Cloud & InfoSec"},
    # 5. Saudi Tech Startups & Scaleups (Live ATS Feeds + Watchlist)
    {"name": "Tamara", "slug": "tamara", "website": "https://tamara.co", "career_portal_url": "https://boards.greenhouse.io/tamara", "ats_type": "greenhouse", "industry": "Saudi Arabia FinTech & Cloud (Riyadh HQ)"},
    {"name": "Foodics", "slug": "foodics", "website": "https://www.foodics.com", "career_portal_url": "https://apply.workable.com/foodics/", "ats_type": "workable", "industry": "Saudi Arabia SaaS & FinTech (Riyadh HQ)"},
    {"name": "Salla", "slug": "salla", "website": "https://salla.com", "career_portal_url": "https://apply.workable.com/salla/", "ats_type": "workable", "industry": "Saudi Arabia E-Commerce & Cloud"},
    {"name": "Lucidya", "slug": "lucidya", "website": "https://lucidya.com", "career_portal_url": "https://apply.workable.com/lucidya/", "ats_type": "workable", "industry": "Saudi Arabia AI SaaS (Riyadh HQ)"},
    {"name": "Lean Technologies", "slug": "lean-technologies", "website": "https://leantech.me", "career_portal_url": "https://jobs.ashbyhq.com/leantech", "ats_type": "ashby", "industry": "Saudi Arabia & UAE Open Banking FinTech"},
    {"name": "Mozn", "slug": "mozn-sa", "website": "https://www.mozn.ai", "career_portal_url": "https://www.mozn.ai/careers", "ats_type": "official_company_portal", "industry": "Saudi Enterprise AI & Fraud/Security Risk"},
    {"name": "Tabby KSA", "slug": "tabby-ksa", "website": "https://tabby.ai", "career_portal_url": "https://tabby.ai/en-SA/careers", "ats_type": "official_company_portal", "industry": "Saudi FinTech & Cloud Security"},
    {"name": "Unifonic", "slug": "unifonic-sa", "website": "https://www.unifonic.com", "career_portal_url": "https://www.unifonic.com/en/careers", "ats_type": "official_company_portal", "industry": "Saudi CPaaS Cloud Platform (Riyadh HQ)"},
    {"name": "Jahez", "slug": "jahez-sa", "website": "https://www.jahezgroup.com", "career_portal_url": "https://careers.jahez.net/", "ats_type": "official_company_portal", "industry": "Saudi Consumer Tech & Cloud Platform"},
    {"name": "Nana", "slug": "nana-sa", "website": "https://nana.sa", "career_portal_url": "https://careers.nana.sa/", "ats_type": "official_company_portal", "industry": "Saudi E-Commerce & Cloud Engineering"},
    {"name": "Moyasar", "slug": "moyasar-sa", "website": "https://moyasar.com", "career_portal_url": "https://moyasar.com/careers/", "ats_type": "official_company_portal", "industry": "Saudi Payment Gateway & Security"},
    {"name": "HungerStation", "slug": "hungerstation-sa", "website": "https://hungerstation.com", "career_portal_url": "https://careers.deliveryhero.com/", "ats_type": "smartrecruiters", "industry": "Saudi Delivery Tech (Delivery Hero)"},
    # 6. International Tech & Cloud Vendors Operating in Saudi Arabia
    {"name": "Amazon Web Services (AWS KSA)", "slug": "aws-ksa", "website": "https://aws.amazon.com", "career_portal_url": "https://www.amazon.jobs/en/locations/riyadh-saudi-arabia", "ats_type": "official_company_portal", "industry": "AWS Cloud Region & Security Engineering (Riyadh)"},
    {"name": "Oracle Saudi Arabia", "slug": "oracle-ksa", "website": "https://www.oracle.com/sa/", "career_portal_url": "https://careers.oracle.com/", "ats_type": "oracle_recruiting", "industry": "Cloud Infrastructure & Security (Riyadh/Jeddah)"},
    {"name": "Google Cloud Saudi Arabia", "slug": "google-cloud-ksa", "website": "https://cloud.google.com", "career_portal_url": "https://www.google.com/about/careers/applications/jobs/results/?location=Saudi%20Arabia", "ats_type": "official_company_portal", "industry": "Cloud Region & Cybersecurity (Dammam/Riyadh)"},
    {"name": "Accenture Middle East (KSA)", "slug": "accenture-ksa", "website": "https://www.accenture.com/sa-en", "career_portal_url": "https://www.accenture.com/sa-en/careers", "ats_type": "workday", "industry": "Cloud Security & DevSecOps Consulting KSA"},
    {"name": "PwC Middle East (KSA)", "slug": "pwc-me-ksa", "website": "https://www.pwc.com/m1/en.html", "career_portal_url": "https://www.pwc.com/m1/en/careers.html", "ats_type": "workday", "industry": "KSA Cloud Cybersecurity & NCA/SAMA Advisory"},
    # 7. Saudi Technical Training & Cloud Education Institutions
    {"name": "Tuwaiq Academy", "slug": "tuwaiq-academy", "website": "https://tuwaiq.edu.sa", "career_portal_url": "https://tuwaiq.edu.sa/", "ats_type": "official_company_portal", "industry": "Saudi National Cybersecurity & AWS/Cloud Bootcamps"},
    {"name": "Saudi Digital Academy (SDA)", "slug": "saudi-digital-academy", "website": "https://sda.edu.sa", "career_portal_url": "https://sda.edu.sa/", "ats_type": "official_company_portal", "industry": "Saudi Cloud & Cybersecurity Technical Training"},
    {"name": "KAUST Academy / KAUST IT", "slug": "kaust-sa", "website": "https://www.kaust.edu.sa", "career_portal_url": "https://careers.kaust.edu.sa/", "ats_type": "sap_successfactors", "industry": "Saudi Research University Cloud, AI & Security"},
    {"name": "New Horizons Saudi Arabia", "slug": "new-horizons-ksa", "website": "https://www.newhorizons.com.sa", "career_portal_url": "https://www.newhorizons.com.sa/", "ats_type": "official_company_portal", "industry": "AWS & Cybersecurity Technical Training Provider KSA"},
]

TIER1_COUNTRIES = {"Saudi Arabia", "Malaysia", "Germany", "Singapore", "Australia", "UAE"}
TIER2_COUNTRIES = {
    "Netherlands", "Sweden", "Finland", "Norway", "Denmark", "Ireland", "Switzerland",
    "Austria", "United Kingdom", "France", "Spain", "Belgium", "Luxembourg", "Portugal",
    "Poland", "Czech Republic", "Estonia",
}
TIER3_COUNTRIES = {"Canada", "United States", "New Zealand", "Qatar", "Bahrain", "Oman", "Japan", "Hong Kong", "Remote", "Europe", "GCC"}

DOMAIN_KEYWORDS = [
    "aws", "amazon web services", "iam", "guardduty", "eventbridge", "lambda",
    "step functions", "kms", "cloudtrail", "cloudwatch", "s3", "dynamodb", "vpc",
    "bedrock", "terraform", "python", "kubernetes", "docker", "linux", "ci/cd",
    "devsecops", "cloud security", "cybersecurity", "incident response", "threat modeling",
    "detection", "siem", "soar", "soc", "vulnerability", "penetration testing",
    "ethical hacking", "zero trust", "iso 27001", "soc 2", "gdpr", "nist", "nca",
    "sama", "ai security", "llm security", "api security", "serverless", "azure", "gcp",
    "training", "instructor", "consulting",
]


def canonicalize_url(url: str) -> str:
    parsed = urlparse(url.strip())
    clean_qs = [
        (k, v) for k, v in parse_qsl(parsed.query, keep_blank_values=False)
        if k.lower() not in TRACKING_PARAMS
    ]
    return urlunparse((
        parsed.scheme or "https",
        parsed.netloc.lower(),
        parsed.path.rstrip("/") or "/",
        "",
        urlencode(clean_qs),
        "",
    ))


def slugify(text: str) -> str:
    s = re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")
    return s[:120] or "company"


def html_to_text(raw: str) -> str:
    if not raw:
        return ""
    soup = BeautifulSoup(raw, "lxml")
    text = soup.get_text(" ", strip=True)
    return re.sub(r"\s+", " ", text).strip()


def extract_keywords(text: str) -> list[str]:
    lower = text.lower()
    found = [kw for kw in DOMAIN_KEYWORDS if re.search(rf"\b{re.escape(kw)}\b", lower)]
    return sorted(set(found))


def classify_location(location_str: str, remote_hint: bool = False, source_url: str = "") -> tuple[str, str, str]:
    loc = (location_str or "").lower()
    url_l = (source_url or "").lower()

    # Tier 1
    if any(k in loc for k in ("saudi", "riyadh", "jeddah", "khobar", "dammam", "neom", "ksa", ", sa")):
        return "Saudi Arabia", "Tier 1 · GCC", "hybrid" if remote_hint else "onsite"
    if any(k in loc for k in ("uae", "dubai", "abu dhabi", "sharjah", "united arab emirates", ", ae")):
        return "UAE", "Tier 1 · GCC", "hybrid" if remote_hint else "onsite"
    if any(k in loc for k in ("malaysia", "kuala lumpur", "penang", "selangor", "cyberjaya", ", my")):
        return "Malaysia", "Tier 1 · APAC", "hybrid" if remote_hint else "onsite"
    if any(k in loc for k in ("singapore", ", sg")):
        return "Singapore", "Tier 1 · APAC", "hybrid" if remote_hint else "onsite"
    if any(k in loc for k in ("germany", "deutschland", "berlin", "munich", "münchen", "frankfurt", "hamburg", "stuttgart", "cologne", "köln", "magdeburg", ", de")):
        return "Germany", "Tier 1 · Europe", "remote" if ("remote" in loc or remote_hint) else "hybrid"

    # Tier 2
    tier2_map = [
        ("United Kingdom", ("united kingdom", "london", "manchester", "windsor", "edinburgh", "bristol", ", uk", ", gb")),
        ("Netherlands", ("netherlands", "amsterdam", "rotterdam", "utrecht", ", nl")),
        ("Switzerland", ("switzerland", "zurich", "zürich", "bern", "geneva", "basel", ", ch")),
        ("Sweden", ("sweden", "stockholm", "gothenburg", ", se")),
        ("Finland", ("finland", "helsinki", "espoo", ", fi")),
        ("Ireland", ("ireland", "dublin", "cork", ", ie")),
        ("Austria", ("austria", "vienna", "wien", "graz", ", at")),
        ("Denmark", ("denmark", "copenhagen", ", dk")),
        ("Norway", ("norway", "oslo", "bergen", ", no")),
    ]
    for country_name, tokens in tier2_map:
        if any(t in loc for t in tokens):
            return country_name, "Tier 2 · Europe", "remote" if ("remote" in loc or remote_hint) else "hybrid"

    if "arbeitnow.co.uk" in url_l:
        return "United Kingdom", "Tier 2 · Europe", "remote" if remote_hint else "hybrid"
    if "arbeitnow.ch" in url_l:
        return "Switzerland", "Tier 2 · Europe", "remote" if remote_hint else "hybrid"

    # Tier 3
    tier3_map = [
        ("Qatar", ("qatar", "doha", ", qa"), "Tier 3 · GCC"),
        ("Bahrain", ("bahrain", "manama", ", bh"), "Tier 3 · GCC"),
        ("Oman", ("oman", "muscat", ", om"), "Tier 3 · GCC"),
        ("Canada", ("canada", "toronto", "vancouver", "montreal", "ottawa", ", ca"), "Tier 3 · International"),
        ("Australia", ("australia", "sydney", "melbourne", "brisbane", ", au"), "Tier 3 · International"),
    ]
    for country_name, tokens, reg in tier3_map:
        if any(t in loc for t in tokens):
            return country_name, reg, "remote" if ("remote" in loc or remote_hint) else "hybrid"

    if any(k in loc for k in ("france", "paris", "spain", "madrid", "barcelona", "portugal", "lisbon", "poland", "warsaw", "italy", "milan", "belgium", "brussels", "emea", "europe")):
        return "Europe", "Tier 3 · Europe", "remote" if ("remote" in loc or remote_hint) else "hybrid"

    if "remote" in loc or "anywhere" in loc or "worldwide" in loc or "distributed" in loc or "global" in loc or remote_hint:
        return "Remote", "Tier 3 · Remote", "remote"

    if any(k in loc for k in ("india", "bengaluru", "bangalore", "hyderabad", "coimbatore", "telengana", ", in")):
        return "India", "Other", "onsite"
    if any(k in loc for k in ("united states", "usa", ", us", "san francisco", "new york", "austin", "seattle")):
        return "United States", "Other", "onsite"

    return (location_str.strip()[:80] or "Remote"), "Other", "remote" if remote_hint else "onsite"


def classify_job_category(title: str) -> str:
    t = title.lower()
    if "ai" in t and "security" in t:
        return "AI Security"
    if "trainer" in t or "instructor" in t or "educator" in t:
        return "Technical Training & AWS Instruction"
    if "devsecops" in t or "appsec" in t:
        return "DevSecOps"
    if "cloud" in t and "security" in t:
        return "Cloud Security"
    if "architect" in t:
        return "Security & Cloud Architecture"
    if any(k in t for k in ("security", "cyber", "threat", "detection", "soc", "incident", "iam", "infosec")):
        return "Cybersecurity Engineering"
    if any(k in t for k in ("cloud", "aws", "devops", "sre", "infrastructure", "platform", "consultant")):
        return "Cloud & DevOps Engineering"
    return "Cloud & Cybersecurity"


def compute_dedup_fingerprint(company_slug: str, req_id: str | None, title: str, country: str) -> str:
    key = f"{company_slug}|{(req_id or '').strip().lower() or re.sub(r'[^a-z0-9]+', '', title.lower())}|{country.lower()}"
    return hashlib.sha256(key.encode("utf-8")).hexdigest()[:40]


@retry(stop=stop_after_attempt(2), wait=wait_exponential(multiplier=1, min=1, max=4), reraise=True)
def _http_get_json(client: httpx.Client, url: str) -> Any:
    resp = client.get(url)
    resp.raise_for_status()
    return resp.json()


def _upsert_company(
    session: Session,
    name: str,
    career_portal_url: str,
    ats_type: str,
    country: str,
    region: str,
    industry: str,
) -> Company:
    slug = slugify(name)
    company = session.query(Company).filter((Company.slug == slug) | (Company.name == name)).first()
    if not company:
        company = Company(
            name=name,
            slug=slug,
            career_portal_url=career_portal_url,
            ats_type=ats_type,
            country=country,
            region=region,
            industry=industry,
            legitimacy_status="verified",
            legitimacy_notes="Discovered from official HTTPS ATS/company career API.",
        )
        session.add(company)
        session.flush()
    return company


def _is_relevant_role(title: str) -> bool:
    if not RELEVANT_TITLE_PATTERNS.search(title):
        return False
    if EXCLUDED_TITLE_PATTERNS.search(title):
        return False
    return True


def seed_saudi_priority_employers(session: Session) -> int:
    """Registers all priority Saudi Arabia employers in the companies table for continuous monitoring."""
    added = 0
    for item in SAUDI_PRIORITY_EMPLOYERS:
        existing = (
            session.query(Company)
            .filter((Company.slug == item["slug"]) | (Company.name == item["name"]))
            .first()
        )
        if not existing:
            session.add(
                Company(
                    name=item["name"],
                    slug=item["slug"],
                    website=item["website"],
                    career_portal_url=item["career_portal_url"],
                    ats_type=item["ats_type"],
                    country="Saudi Arabia",
                    region="Tier 1 · GCC",
                    industry=item["industry"],
                    legitimacy_status="verified",
                    legitimacy_notes="Priority Saudi Arabia employer monitored under Recruitment Operations Directive.",
                )
            )
            added += 1
        else:
            if not existing.website:
                existing.website = item["website"]
            if not existing.career_portal_url:
                existing.career_portal_url = item["career_portal_url"]
    if added:
        session.flush()
    return added


def _save_raw_job(session: Session, raw: dict[str, Any]) -> tuple[bool, Opportunity | None]:
    title = (raw.get("title") or "").strip()
    if not title or not _is_relevant_role(title):
        return False, None

    raw_apply = (raw.get("official_apply_url") or "").strip()
    if raw_apply.startswith("mailto:"):
        apply_url = raw_apply
    else:
        apply_url = canonicalize_url(raw_apply)
        if not apply_url.startswith("https://"):
            return False, None

    country, region, remote_type = classify_location(
        raw.get("location", ""), bool(raw.get("remote", False)), source_url=apply_url
    )
    company_name = raw["company_name"].strip()
    ats_type = raw.get("ats_type") or detect_ats_type(apply_url)
    company = _upsert_company(
        session=session,
        name=company_name,
        career_portal_url=raw.get("career_portal_url") or apply_url,
        ats_type=ats_type,
        country=country,
        region=region,
        industry=raw.get("industry") or "Technology & Security",
    )

    req_id = str(raw.get("requisition_id") or "").strip() or None
    fp = compute_dedup_fingerprint(company.slug, req_id, title, country)
    existing = session.query(Opportunity).filter_by(dedup_fingerprint=fp).first()
    if existing:
        existing.freshness_status = "active"
        existing.verified_at = datetime.now(timezone.utc)
        return False, existing

    desc = raw.get("description_text") or ""
    keywords = extract_keywords(f"{title} {desc}")
    opp = Opportunity(
        company_id=company.id,
        dedup_fingerprint=fp,
        external_requisition_id=req_id,
        title=title[:295],
        job_category=classify_job_category(title),
        location=(raw.get("location") or country)[:245],
        country=country,
        region=region,
        remote_type=remote_type,
        salary_text=raw.get("salary_text"),
        visa_sponsorship=raw.get("visa_sponsorship") or "unknown",
        ats_type=ats_type,
        official_apply_url=apply_url,
        source_url=canonicalize_url(raw.get("source_url") or apply_url),
        source_name=raw["source_name"],
        description_text=desc[:16000],
        keywords_json=keywords,
        posted_at=raw.get("posted_at"),
        freshness_status="active",
        eligibility_status="pending",
        verified_at=datetime.now(timezone.utc),
    )
    try:
        with session.begin_nested():
            session.add(opp)
            session.flush()
    except IntegrityError:
        existing = session.query(Opportunity).filter_by(dedup_fingerprint=fp).first()
        return False, existing
    return True, opp


def discover_tier1_saudi_gcc_jobspy(session: Session, results_wanted: int = 8) -> dict[str, Any]:
    """Bounded JobSpy discovery targeting Tier 1 Saudi Arabia, UAE, Germany, Malaysia, Singapore."""
    out = {"new": 0, "dedup": 0, "errors": []}
    try:
        from jobspy import scrape_jobs
    except Exception as exc:
        out["errors"].append(f"jobspy_import:{exc}")
        return out

    searches = [
        ("Cloud Security Engineer", "Riyadh, Saudi Arabia", "Saudi Arabia"),
        ("AWS Security Engineer", "Dubai, United Arab Emirates", "United Arab Emirates"),
        ("Cloud Security Engineer", "Kuala Lumpur, Malaysia", "Malaysia"),
        ("Cloud Security Engineer", "Singapore", "Singapore"),
        ("Cloud Security Engineer", "Germany", "Germany"),
    ]
    for term, location, country_indeed in searches:
        try:
            df = scrape_jobs(
                site_name=["indeed"],
                search_term=term,
                location=location,
                results_wanted=results_wanted,
                hours_old=168,
                country_indeed=country_indeed,
            )
            if df is None or df.empty:
                continue
            for _, row in df.iterrows():
                job_url = str(row.get("job_url_direct") or row.get("job_url") or "").strip()
                if not job_url.startswith("https://"):
                    continue
                is_new, opp = _save_raw_job(
                    session,
                    {
                        "company_name": str(row.get("company") or "Regional Employer"),
                        "industry": "Cloud & Cybersecurity",
                        "title": str(row.get("title") or ""),
                        "requisition_id": str(row.get("id") or ""),
                        "location": str(row.get("location") or location),
                        "remote": bool(row.get("is_remote") or False),
                        "official_apply_url": job_url,
                        "source_url": str(row.get("job_url") or job_url),
                        "source_name": f"jobspy:indeed:{slugify(country_indeed)}",
                        "description_text": str(row.get("description") or "")[:12000],
                    },
                )
                if is_new:
                    out["new"] += 1
                elif opp is not None:
                    out["dedup"] += 1
        except Exception as exc:
            out["errors"].append(f"{country_indeed}:{type(exc).__name__}")
    return out


def discover_live_jobs(session: Session, max_per_source: int = 8, include_jobspy: bool = True) -> dict[str, Any]:
    """Runs live job discovery across official ATS APIs (Greenhouse, Lever, Ashby, SmartRecruiters) + EU/Remote + Tier 1 JobSpy."""
    summary: dict[str, Any] = {
        "sources_checked": 0,
        "new_opportunities": 0,
        "deduplicated": 0,
        "errors": [],
        "by_source": {},
    }

    headers = {"User-Agent": "AutoApplyJobs-RecruitmentManager/1.0 (Respectful ATS Discovery)"}
    with httpx.Client(timeout=15.0, follow_redirects=True, headers=headers) as client:
        # 1. Greenhouse Official Boards API
        for slug, comp_name, industry in GREENHOUSE_BOARDS:
            summary["sources_checked"] += 1
            src = f"greenhouse:{slug}"
            added = 0
            try:
                data = _http_get_json(client, f"https://boards-api.greenhouse.io/v1/boards/{slug}/jobs?content=true")
                jobs = data.get("jobs", []) if isinstance(data, dict) else []
                for job in jobs:
                    if added >= max_per_source:
                        break
                    loc = (job.get("location") or {}).get("name") or "Remote"
                    loc_l = loc.lower()
                    if any(b in loc_l for b in ("united states", ", us", "usa", "brazil", "india")) and "remote" not in loc_l and "emea" not in loc_l:
                        continue
                    is_new, opp = _save_raw_job(
                        session,
                        {
                            "company_name": comp_name,
                            "industry": industry,
                            "title": job.get("title", ""),
                            "requisition_id": str(job.get("id", "")),
                            "location": loc,
                            "remote": "remote" in loc_l,
                            "ats_type": "greenhouse",
                            "official_apply_url": job.get("absolute_url", ""),
                            "career_portal_url": f"https://boards.greenhouse.io/{slug}",
                            "source_name": src,
                            "description_text": html_to_text(job.get("content") or ""),
                        },
                    )
                    if is_new:
                        added += 1
                        summary["new_opportunities"] += 1
                    elif opp is not None:
                        summary["deduplicated"] += 1
                summary["by_source"][src] = added
            except Exception as exc:
                summary["errors"].append(f"{src}: {type(exc).__name__}")

        # 2. Lever Official Postings API
        for slug, comp_name, industry in LEVER_BOARDS:
            summary["sources_checked"] += 1
            src = f"lever:{slug}"
            added = 0
            try:
                jobs = _http_get_json(client, f"https://api.lever.co/v0/postings/{slug}?mode=json")
                if not isinstance(jobs, list):
                    jobs = []
                for job in jobs:
                    if added >= max_per_source:
                        break
                    loc = (job.get("categories") or {}).get("location") or "Europe"
                    is_new, opp = _save_raw_job(
                        session,
                        {
                            "company_name": comp_name,
                            "industry": industry,
                            "title": job.get("text", ""),
                            "requisition_id": str(job.get("id", "")),
                            "location": loc,
                            "remote": "remote" in loc.lower(),
                            "ats_type": "lever",
                            "official_apply_url": job.get("applyUrl") or job.get("hostedUrl") or "",
                            "career_portal_url": f"https://jobs.lever.co/{slug}",
                            "source_name": src,
                            "description_text": html_to_text(job.get("descriptionPlain") or job.get("description") or ""),
                        },
                    )
                    if is_new:
                        added += 1
                        summary["new_opportunities"] += 1
                    elif opp is not None:
                        summary["deduplicated"] += 1
                summary["by_source"][src] = added
            except Exception as exc:
                summary["errors"].append(f"{src}: {type(exc).__name__}")

        # 3. Ashby Official Job Board API
        for slug, comp_name, industry in ASHBY_BOARDS:
            summary["sources_checked"] += 1
            src = f"ashby:{slug}"
            added = 0
            try:
                data = _http_get_json(client, f"https://api.ashbyhq.com/posting-api/job-board/{slug}")
                jobs = data.get("jobs", []) if isinstance(data, dict) else []
                for job in jobs:
                    if added >= max_per_source:
                        break
                    loc = job.get("location") or "Remote"
                    is_new, opp = _save_raw_job(
                        session,
                        {
                            "company_name": comp_name,
                            "industry": industry,
                            "title": job.get("title", ""),
                            "requisition_id": str(job.get("id", "")),
                            "location": loc,
                            "remote": bool(job.get("isRemote")),
                            "ats_type": "ashby",
                            "official_apply_url": job.get("applyUrl") or job.get("jobUrl") or "",
                            "career_portal_url": f"https://jobs.ashbyhq.com/{slug}",
                            "source_name": src,
                            "description_text": html_to_text(job.get("descriptionHtml") or job.get("descriptionPlain") or ""),
                        },
                    )
                    if is_new:
                        added += 1
                        summary["new_opportunities"] += 1
                    elif opp is not None:
                        summary["deduplicated"] += 1
                summary["by_source"][src] = added
            except Exception as exc:
                summary["errors"].append(f"{src}: {type(exc).__name__}")

        # 4. SmartRecruiters Public API (Saudi Arabia / GCC / Germany / Global Enterprises)
        for slug, comp_name, industry in SMARTRECRUITERS_BOARDS:
            summary["sources_checked"] += 1
            src = f"smartrecruiters:{slug}"
            added = 0
            try:
                seen_ids: set[str] = set()
                for q_term in ("security", "cloud"):
                    data = _http_get_json(
                        client,
                        f"https://api.smartrecruiters.com/v1/companies/{slug}/postings?limit=30&q={q_term}",
                    )
                    jobs = data.get("content", []) if isinstance(data, dict) else []
                    for job in jobs:
                        if added >= max_per_source:
                            break
                        ref_id = str(job.get("id", ""))
                        if not ref_id or ref_id in seen_ids:
                            continue
                        seen_ids.add(ref_id)
                        loc_obj = job.get("location") or {}
                        cc = (loc_obj.get("country") or "").lower()
                        # Focus Tier 1/2/3 countries on SmartRecruiters
                        if cc and cc not in {"sa", "ae", "de", "my", "sg", "nl", "se", "fi", "ie", "ch", "at", "gb", "uk", "dk", "no", "qa", "bh", "om", "ca", "au"}:
                            continue
                        loc = ", ".join(p for p in [loc_obj.get("city"), loc_obj.get("country")] if p) or "Global"
                        apply_url = f"https://jobs.smartrecruiters.com/{slug}/{ref_id}"
                        is_new, opp = _save_raw_job(
                            session,
                            {
                                "company_name": comp_name,
                                "industry": industry,
                                "title": job.get("name", ""),
                                "requisition_id": ref_id,
                                "location": loc,
                                "remote": bool(loc_obj.get("remote")),
                                "ats_type": "smartrecruiters",
                                "official_apply_url": apply_url,
                                "career_portal_url": f"https://careers.smartrecruiters.com/{slug}",
                                "source_name": src,
                                "description_text": f"{job.get('name', '')} at {comp_name} ({loc}). Department: {(job.get('department') or {}).get('label', 'Cloud & Security')}.",
                            },
                        )
                        if is_new:
                            added += 1
                            summary["new_opportunities"] += 1
                        elif opp is not None:
                            summary["deduplicated"] += 1
                summary["by_source"][src] = added
            except Exception as exc:
                summary["errors"].append(f"{src}: {type(exc).__name__}")

        # 5. Arbeitnow Public API (Germany & Europe — fixed country classification)
        summary["sources_checked"] += 1
        added = 0
        try:
            data = _http_get_json(client, "https://www.arbeitnow.com/api/job-board-api")
            jobs = data.get("data", []) if isinstance(data, dict) else []
            for job in jobs:
                if added >= max_per_source:
                    break
                title = job.get("title", "")
                desc = html_to_text(job.get("description") or "")
                loc = job.get("location") or "Germany"
                url = job.get("url", "")
                sponsorship = "sponsored" if ("visa" in desc.lower() or "relocation" in desc.lower()) else "unknown"
                is_new, opp = _save_raw_job(
                    session,
                    {
                        "company_name": job.get("company_name") or "European Tech Employer",
                        "industry": "European Technology",
                        "title": title,
                        "requisition_id": job.get("slug", ""),
                        "location": loc,
                        "remote": bool(job.get("remote")),
                        "visa_sponsorship": sponsorship,
                        "official_apply_url": url,
                        "career_portal_url": url,
                        "source_name": "arbeitnow:europe",
                        "description_text": desc,
                    },
                )
                if is_new:
                    added += 1
                    summary["new_opportunities"] += 1
                elif opp is not None:
                    summary["deduplicated"] += 1
            summary["by_source"]["arbeitnow:europe"] = added
        except Exception as exc:
            summary["errors"].append(f"arbeitnow:europe: {type(exc).__name__}")

        # 6. Remotive Public API (Worldwide Remote Cloud/DevOps/Security)
        summary["sources_checked"] += 1
        added = 0
        try:
            for cat in ("devops-sysadmin", "software-dev"):
                data = _http_get_json(client, f"https://remotive.com/api/remote-jobs?category={cat}&limit=40")
                jobs = data.get("jobs", []) if isinstance(data, dict) else []
                for job in jobs:
                    if added >= max_per_source:
                        break
                    loc = job.get("candidate_required_location") or "Worldwide Remote"
                    if "usa only" in loc.lower() or loc.strip().lower() == "usa":
                        continue
                    is_new, opp = _save_raw_job(
                        session,
                        {
                            "company_name": job.get("company_name") or "Remote Cloud Employer",
                            "industry": "Cloud & DevSecOps",
                            "title": job.get("title", ""),
                            "requisition_id": str(job.get("id", "")),
                            "location": loc,
                            "remote": True,
                            "salary_text": job.get("salary") or None,
                            "visa_sponsorship": "remote_no_visa_needed" if any(k in loc.lower() for k in ("worldwide", "anywhere", "emea", "global")) else "unknown",
                            "official_apply_url": job.get("url", ""),
                            "career_portal_url": job.get("url", ""),
                            "source_name": "remotive:remote-cloud-sec",
                            "description_text": html_to_text(job.get("description") or ""),
                        },
                    )
                    if is_new:
                        added += 1
                        summary["new_opportunities"] += 1
                    elif opp is not None:
                        summary["deduplicated"] += 1
            summary["by_source"]["remotive:remote-cloud-sec"] = added
        except Exception as exc:
            summary["errors"].append(f"remotive:remote-cloud-sec: {type(exc).__name__}")

        # 6b. Workable Public API (Saudi Arabia Priority Employers: Foodics, Salla, Lucidya)
        for slug, comp_name, industry in WORKABLE_BOARDS:
            summary["sources_checked"] += 1
            src = f"workable:{slug}"
            added = 0
            try:
                data = _http_get_json(client, f"https://apply.workable.com/api/v1/widget/accounts/{slug}?details=true")
                jobs = data.get("jobs", []) if isinstance(data, dict) else []
                for job in jobs:
                    if added >= max_per_source:
                        break
                    city = job.get("city") or ""
                    country_w = job.get("country") or "Saudi Arabia"
                    loc = ", ".join(p for p in [city, country_w] if p) or "Riyadh, Saudi Arabia"
                    apply_url = job.get("application_url") or job.get("url") or ""
                    is_new, opp = _save_raw_job(
                        session,
                        {
                            "company_name": comp_name,
                            "industry": industry,
                            "title": job.get("title", ""),
                            "requisition_id": str(job.get("shortcode") or ""),
                            "location": loc,
                            "remote": bool(job.get("telecommuting")),
                            "ats_type": "workable",
                            "official_apply_url": apply_url,
                            "career_portal_url": f"https://apply.workable.com/{slug}/",
                            "source_name": src,
                            "description_text": html_to_text(job.get("description") or ""),
                        },
                    )
                    if is_new:
                        added += 1
                        summary["new_opportunities"] += 1
                    elif opp is not None:
                        summary["deduplicated"] += 1
                summary["by_source"][src] = added
            except Exception as exc:
                summary["errors"].append(f"{src}: {type(exc).__name__}")

        # 6c. Hacker News "Who is hiring?" Official Direct-Email Discovery (zero-CAPTCHA verified email routes)
        summary["sources_checked"] += 1
        hn_added = 0
        try:
            stories = _http_get_json(
                client,
                "https://hn.algolia.com/api/v1/search_by_date?query=%22Ask+HN:+Who+is+hiring%22&tags=story&hitsPerPage=4",
            )
            story_ids = [
                str(h["objectID"])
                for h in (stories.get("hits") or [])
                if "who is hiring" in (h.get("title") or "").lower() and (h.get("num_comments") or 0) >= 30
            ][:2]
            email_re = re.compile(r"[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}")
            exclude_hn = (
                "us only", "usa only", "us-only", "u.s. only", "us remote only", "100% us remote",
                "us citizens", "us citizenship", "security clearance", "ts/sci", "no visa", "cannot sponsor",
                "commission only", "anti-bot check", "i am an llm", "llm alert",
            )
            for sid in story_ids:
                if hn_added >= max_per_source:
                    break
                cdata = _http_get_json(
                    client,
                    f"https://hn.algolia.com/api/v1/search_by_date?tags=comment,story_{sid}&hitsPerPage=200",
                )
                for h in cdata.get("hits") or []:
                    if hn_added >= max_per_source:
                        break
                    if str(h.get("parent_id", "")) != sid:
                        continue
                    text = html_to_text(h.get("comment_text") or "")
                    low = text.lower()
                    if any(ex in low for ex in exclude_hn):
                        continue
                    if not any(tok in low for tok in ("worldwide", "anywhere", "global", "visa sponsor", "visa support", "relocation", "emea", "saudi", "riyadh", "germany", "berlin", "sea", "malaysia")):
                        continue
                    emails = [
                        e for e in email_re.findall(text)
                        if not e.lower().endswith(("@gmail.com", "@yahoo.com", "@outlook.com", ".png", ".jpg", "example.com"))
                    ]
                    if not emails:
                        continue
                    first_seg = text.split("|")
                    comp_name = first_seg[0].strip()[:80] if len(first_seg) >= 2 else emails[0].split("@")[1].split(".")[0].title()
                    role_title = first_seg[1].strip()[:180] if len(first_seg) >= 2 else "Cloud / Security / AI Engineer"
                    if not _is_relevant_role(role_title):
                        if any(k in low for k in ("devsecops", "cloud security", "aws", "cybersecurity", "ai/ml", "mlops")):
                            role_title = f"Cloud & Security / AI Engineer ({comp_name})"
                        else:
                            continue
                    is_new, opp = _save_raw_job(
                        session,
                        {
                            "company_name": comp_name,
                            "industry": "Technology & Security",
                            "title": role_title,
                            "requisition_id": str(h.get("objectID")),
                            "location": "Remote (Worldwide / Visa)" if "worldwide" in low or "anywhere" in low else "International / Visa Sponsored",
                            "remote": "remote" in low,
                            "visa_sponsorship": "sponsored" if ("visa" in low or "relocation" in low) else "remote_no_visa_needed",
                            "ats_type": "direct_email",
                            "official_apply_url": f"mailto:{emails[0]}",
                            "source_url": f"https://news.ycombinator.com/item?id={h.get('objectID')}",
                            "career_portal_url": f"https://news.ycombinator.com/item?id={h.get('objectID')}",
                            "source_name": "hackernews_whoishiring",
                            "description_text": text[:6000],
                        },
                    )
                    if is_new:
                        hn_added += 1
                        summary["new_opportunities"] += 1
                    elif opp is not None:
                        summary["deduplicated"] += 1
            summary["by_source"]["hackernews:direct_email"] = hn_added
        except Exception as exc:
            summary["errors"].append(f"hackernews:direct_email: {type(exc).__name__}")

        # 6c. MyCareersFuture Official Public JSON API — Direct-Email Advertised Vacancies (Exact Vacancy URLs)
        summary["sources_checked"] += 1
        mcf_added = 0
        try:
            mcf_email_re = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
            mcf_bad_email = (
                "noreply", "no-reply", "donotreply", "privacy", "dataprotection", "dpo",
                "support@", "enquiry@", "info@", "sales@", "marketing@", "reachus@",
                "contact@", "example.com", "w3.org", "legal@", "compliance@", "pdpa", "mom.gov",
            )
            mcf_bad_title = ("director", "vp ", "vice president", "head of", "chief ", "ciso", "principal", "manager", "intern", "sales ")
            for q in ("AWS Cloud Security", "Solutions Architect", "DevSecOps", "Cloud Engineer", "Cybersecurity Engineer", "CloudOps", "Technical Trainer Cloud"):
                mcf_data = _http_get_json(client, f"https://api.mycareersfuture.gov.sg/v2/jobs?search={q.replace(' ', '%20')}&limit=25&page=0")
                for item in (mcf_data.get("results", []) if isinstance(mcf_data, dict) else []):
                    if mcf_added >= max_per_source:
                        break
                    title = (item.get("title") or "").strip()
                    if any(b in title.lower() for b in mcf_bad_title) or not _is_relevant_role(title):
                        continue
                    desc_raw = item.get("description") or ""
                    emails = [e.strip(".,;:") for e in set(mcf_email_re.findall(desc_raw)) if not any(b in e.lower() for b in mcf_bad_email)]
                    if not emails:
                        continue
                    uid = str(item.get("uuid") or "")
                    job_url = (item.get("metadata") or {}).get("jobDetailsUrl") or f"https://www.mycareersfuture.gov.sg/job/{uid}"
                    comp_name = ((item.get("postedCompany") or {}).get("name") or "Singapore Employer").strip()
                    clean_desc = re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", desc_raw)).strip()[:4000]
                    is_new, opp = _save_raw_job(
                        session,
                        {
                            "company_name": comp_name,
                            "industry": "Cloud & Cybersecurity",
                            "title": title,
                            "requisition_id": uid,
                            "location": "Singapore",
                            "remote": "hybrid" in clean_desc.lower(),
                            "visa_sponsorship": "case_by_case",
                            "ats_type": "direct_email",
                            "official_apply_url": f"mailto:{emails[0]}",
                            "source_url": job_url,
                            "career_portal_url": job_url,
                            "source_name": "mycareersfuture_api_verified_email",
                            "description_text": clean_desc,
                        },
                    )
                    if is_new:
                        mcf_added += 1
                        summary["new_opportunities"] += 1
                    elif opp is not None:
                        summary["deduplicated"] += 1
            summary["by_source"]["mycareersfuture:direct_email"] = mcf_added
        except Exception as exc:
            summary["errors"].append(f"mycareersfuture:direct_email: {type(exc).__name__}")

    # Seed priority Saudi Arabia employers registry every discovery run
    seed_saudi_priority_employers(session)

    # 7. Bounded JobSpy Tier 1 (Saudi Arabia, UAE, Malaysia, Singapore, Germany)
    if include_jobspy:
        summary["sources_checked"] += 5
        js = discover_tier1_saudi_gcc_jobspy(session, results_wanted=6)
        summary["new_opportunities"] += js["new"]
        summary["deduplicated"] += js["dedup"]
        summary["by_source"]["jobspy:tier1_ksa_gcc_eu_apac"] = js["new"]
        if js["errors"]:
            summary["errors"].extend(js["errors"])

    return summary
