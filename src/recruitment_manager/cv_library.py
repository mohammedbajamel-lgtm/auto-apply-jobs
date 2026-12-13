"""CV Intelligence Library & 18 Canonical CV Variants Engine (Read-Only Recursive Importer)."""

from __future__ import annotations

import hashlib
import json
import os
import re
import xml.etree.ElementTree as ET
import zipfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from pypdf import PdfReader

from recruitment_manager.config import settings
from recruitment_manager.profile import load_or_seed_profile

CV_LIBRARY_FILE = settings.state_dir / "cv_intelligence_library.json"

SUPPORTED_EXTENSIONS = {".pdf", ".docx", ".txt", ".md", ".markdown"}

CANONICAL_CV_VARIANTS: list[dict[str, Any]] = [
    {"id": 1, "slug": "cloud_security_engineer", "title": "Cloud Security Engineer", "tier": "Tier A", "focus": ["AWS Security Specialty", "GuardDuty", "IAM", "KMS", "CloudSec AI", "Terraform"]},
    {"id": 2, "slug": "aws_security_engineer", "title": "AWS Security Engineer", "tier": "Tier A", "focus": ["AWS Security Specialty", "EventBridge", "Lambda", "Step Functions", "CloudTrail", "SCP/IAM"]},
    {"id": 3, "slug": "aws_cloud_engineer", "title": "AWS Cloud Engineer", "tier": "Tier A", "focus": ["AWS Solutions Architect", "AWS Developer", "VPC", "Serverless", "Terraform", "Python"]},
    {"id": 4, "slug": "cloudops_engineer", "title": "CloudOps Engineer", "tier": "Tier A", "focus": ["AWS Cloud Operations", "CloudWatch", "Automation", "Linux", "Incident Triage", "IaC"]},
    {"id": 5, "slug": "aws_solutions_architect", "title": "AWS Solutions Architect", "tier": "Tier A", "focus": ["AWS Solutions Architect", "Well-Architected", "Serverless", "Security-by-Design", "Client Enablement"]},
    {"id": 6, "slug": "devsecops_engineer", "title": "DevSecOps Engineer", "tier": "Tier A", "focus": ["CI/CD Security", "Terraform IaC", "Docker", "Python", "AWS IAM", "Automated Remediation"]},
    {"id": 7, "slug": "cybersecurity_engineer", "title": "Cybersecurity Engineer", "tier": "Tier A", "focus": ["MSc Information Security", "Security+", "CEH", "Threat Modeling", "Detection & Response"]},
    {"id": 8, "slug": "cloud_security_consultant", "title": "Cloud Security Consultant", "tier": "Tier B", "focus": ["NCA ECC/CCC", "SAMA CSF", "ISO 27001", "GDPR", "AWS Security Architecture", "Bilingual AR/EN"]},
    {"id": 9, "slug": "aws_technical_instructor", "title": "AWS Technical Instructor", "tier": "Tier A", "focus": ["2x AWS Academy Educator", "362 Learners Trained", "42 AWS Certified", "Hands-On Labs"]},
    {"id": 10, "slug": "cloud_computing_instructor", "title": "Cloud Computing Instructor", "tier": "Tier A", "focus": ["Curriculum Delivery", "Cohort Leadership", "6 Active AWS Certs", "University Instruction"]},
    {"id": 11, "slug": "devops_instructor", "title": "DevOps Instructor", "tier": "Tier A", "focus": ["Terraform", "Docker", "Linux", "CI/CD", "AWS Labs", "362 Learners Trained"]},
    {"id": 12, "slug": "cybersecurity_instructor", "title": "Cybersecurity Instructor", "tier": "Tier A", "focus": ["MSc Cybersecurity", "Security+", "CEH", "AWS Security Labs", "Incident Response Training"]},
    {"id": 13, "slug": "security_automation_engineer", "title": "Security Automation Engineer", "tier": "Tier A", "focus": ["Python 3.12", "EventBridge", "Lambda", "Step Functions", "Bedrock", "SOAR Playbooks"]},
    {"id": 14, "slug": "cloud_infrastructure_engineer", "title": "Cloud Infrastructure Engineer", "tier": "Tier B", "focus": ["AWS VPC", "Terraform", "Linux", "KMS", "S3", "DynamoDB", "High Availability"]},
    {"id": 15, "slug": "technical_account_manager", "title": "Technical Account Manager", "tier": "Tier B", "focus": ["AWS Architecture Advisory", "Stakeholder Communication", "Bilingual AR/EN", "Enablement"]},
    {"id": 16, "slug": "ai_security_engineer", "title": "AI Security Engineer", "tier": "Tier C", "focus": ["AWS AI Practitioner", "Amazon Bedrock", "Evidence-Bounded AI Agents", "Guardrails", "CloudSec AI"]},
    {"id": 17, "slug": "graduate_associate_cloud", "title": "Graduate & Associate Cloud Roles", "tier": "Tier A", "focus": ["MSc CS Sep 2026 (CGPA 3.269, Thesis A)", "BSc CS Dean's List", "6 Active AWS Certs"]},
    {"id": 18, "slug": "technical_trainer", "title": "Technical Trainer", "tier": "Tier A", "focus": ["AWS Academy Accredited Educator", "Cohort 1 & 2 (362 Learners)", "Hands-on Cloud & Security"]},
]

EMAIL_RE = re.compile(r"[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}")
PHONE_RE = re.compile(r"\+?\d[\d\s\-()]{7,18}\d")

CERT_PATTERNS = [
    "AWS Certified Security", "AWS Certified Solutions Architect", "AWS Certified Developer",
    "AWS Certified AI Practitioner", "AWS Certified AI Business Strategist",
    "AWS Certified Cloud Practitioner", "AWS Certified SysOps", "CompTIA Security+",
    "Certified Ethical Hacker", "CEH", "CISSP", "OSCP", "AWS Academy",
]

SKILL_TOKENS = [
    "aws", "iam", "guardduty", "eventbridge", "lambda", "step functions", "kms", "cloudtrail",
    "cloudwatch", "s3", "dynamodb", "vpc", "bedrock", "terraform", "python", "docker", "linux",
    "kubernetes", "ci/cd", "devsecops", "siem", "soar", "soc", "nca", "sama", "iso 27001", "gdpr",
]


def _extract_docx_text(path: Path) -> str:
    try:
        with zipfile.ZipFile(path) as zf:
            xml_bytes = zf.read("word/document.xml")
        root = ET.fromstring(xml_bytes)
        texts = [el.text for el in root.iter() if el.text]
        return re.sub(r"\s+", " ", " ".join(texts)).strip()
    except Exception:
        return ""


def _extract_text(path: Path) -> tuple[str, int]:
    ext = path.suffix.lower()
    if ext == ".pdf":
        reader = PdfReader(str(path))
        pages = [(p.extract_text() or "") for p in reader.pages]
        return "\n".join(pages).strip(), len(reader.pages)
    if ext == ".docx":
        return _extract_docx_text(path), 1
    return path.read_text(encoding="utf-8", errors="ignore").strip(), 1


def _detect_target_category(filename: str, text_lower: str) -> str:
    joined = f"{filename.lower()} {text_lower[:600]}"
    for v in CANONICAL_CV_VARIANTS:
        if v["title"].lower() in joined or v["slug"].replace("_", " ") in joined:
            return v["title"]
    if "instructor" in joined or "trainer" in joined or "lecturer" in joined:
        return "AWS Technical Instructor"
    if "devsecops" in joined:
        return "DevSecOps Engineer"
    if "solutions architect" in joined:
        return "AWS Solutions Architect"
    if "cloud security" in joined or "aws security" in joined:
        return "Cloud Security Engineer"
    if "cybersecurity" in joined or "security" in joined:
        return "Cybersecurity Engineer"
    if "cloud" in joined or "aws" in joined:
        return "AWS Cloud Engineer"
    return "General Technology / Mixed"


def analyze_single_cv(path: Path, verified_profile: dict[str, Any]) -> dict[str, Any]:
    """Read-only extraction & contradiction analysis of one existing CV file."""
    raw_bytes = path.read_bytes()
    sha = hashlib.sha256(raw_bytes).hexdigest()
    text, page_count = _extract_text(path)
    low = text.lower()

    found_certs = [c for c in CERT_PATTERNS if c.lower() in low]
    found_skills = sorted({s for s in SKILL_TOKENS if re.search(rf"\b{re.escape(s)}\b", low)})
    emails = sorted(set(EMAIL_RE.findall(text)))
    phones = sorted(set(PHONE_RE.findall(text)))[:3]

    # Contradiction & outdated claim checks against canonical verified profile
    contradictions: list[str] = []
    verified_email = ((verified_profile.get("contact") or {}).get("email") or "").lower()
    if verified_email and emails and verified_email not in [e.lower() for e in emails]:
        contradictions.append(f"Email differs from verified vault ({emails[0]})")
    if "cissp" in low or "oscp" in low or "aws certified sysops" in low:
        contradictions.append("Contains certification not present in current verified active certification list")
    if re.search(r"\b(500\+|1,000\+)\s+learners\b", low):
        contradictions.append("Learner count differs from verified 362 learners (Cohort 1 & 2)")
    if len(text) < 400:
        contradictions.append("Very low extractable text (possibly image-only / non-ATS-searchable PDF)")

    ats_friendly = len(text) >= 800 and page_count <= 3
    target_cat = _detect_target_category(path.name, low)

    return {
        "filename": path.name,
        "relative_path": str(path),
        "extension": path.suffix.lower(),
        "sha256": sha,
        "byte_size": len(raw_bytes),
        "page_count": page_count,
        "char_count": len(text),
        "target_category": target_cat,
        "ats_searchable": ats_friendly,
        "extracted_certs": found_certs,
        "extracted_skills": found_skills,
        "has_contact_email": bool(emails),
        "has_contact_phone": bool(phones),
        "contradictions_or_warnings": contradictions,
        "snippet": re.sub(r"\s+", " ", text)[:320],
        "analyzed_at": datetime.now(timezone.utc).isoformat(),
    }


def import_cv_collection(
    folder_path: str | Path,
    output_path: str | Path | None = None,
) -> dict[str, Any]:
    """Recursively imports & analyzes an existing CV folder in strict read-only mode."""
    root = Path(folder_path).expanduser().resolve()
    if not root.exists() or not root.is_dir():
        return {"ok": False, "error": f"Directory not found: {root}", "imported_count": 0}

    target_file = Path(output_path).expanduser().resolve() if output_path else CV_LIBRARY_FILE
    # Guard: never allow a /tmp test fixture folder to overwrite the production CV library index
    if output_path is None and str(root).startswith("/tmp/") and target_file == (settings.state_dir / "cv_intelligence_library.json"):
        return {
            "ok": False,
            "error": f"Blocked writing temporary folder {root} over production {target_file}; pass explicit output_path for tests.",
            "imported_count": 0,
        }

    profile = load_or_seed_profile()
    records: list[dict[str, Any]] = []
    seen_hashes: dict[str, str] = {}
    duplicates: list[dict[str, str]] = []
    errors: list[str] = []

    for fp in sorted(root.rglob("*")):
        if not fp.is_file() or fp.suffix.lower() not in SUPPORTED_EXTENSIONS:
            continue
        try:
            rec = analyze_single_cv(fp, profile)
            if rec["sha256"] in seen_hashes:
                duplicates.append({"file": str(fp), "duplicate_of": seen_hashes[rec["sha256"]]})
                rec["is_duplicate_content"] = True
            else:
                seen_hashes[rec["sha256"]] = str(fp)
                rec["is_duplicate_content"] = False
            records.append(rec)
        except Exception as exc:
            errors.append(f"{fp.name}: {type(exc).__name__}: {exc}")

    by_category: dict[str, int] = {}
    all_skills: dict[str, int] = {}
    for r in records:
        by_category[r["target_category"]] = by_category.get(r["target_category"], 0) + 1
        for sk in r["extracted_skills"]:
            all_skills[sk] = all_skills.get(sk, 0) + 1

    library = {
        "schema_version": "1.0.0",
        "source_folder": str(root),
        "imported_at": datetime.now(timezone.utc).isoformat(),
        "total_files_analyzed": len(records),
        "unique_content_files": len(seen_hashes),
        "duplicate_files_count": len(duplicates),
        "ats_searchable_count": sum(1 for r in records if r["ats_searchable"]),
        "contradictions_flagged_count": sum(1 for r in records if r["contradictions_or_warnings"]),
        "by_category": by_category,
        "top_skills": sorted(all_skills.items(), key=lambda kv: kv[1], reverse=True)[:25],
        "canonical_variants_count": len(CANONICAL_CV_VARIANTS),
        "errors": errors[:20],
        "records": records,
    }
    target_file.parent.mkdir(parents=True, exist_ok=True)
    target_file.write_text(json.dumps(library, indent=2) + "\n", encoding="utf-8")
    os.chmod(target_file, 0o600)
    return {"ok": True, **library}


def load_cv_intelligence_library() -> dict[str, Any]:
    if CV_LIBRARY_FILE.exists():
        data = json.loads(CV_LIBRARY_FILE.read_text(encoding="utf-8"))
        data["canonical_variants"] = CANONICAL_CV_VARIANTS
        return data
    return {
        "schema_version": "1.0.0",
        "source_folder": None,
        "imported_at": None,
        "total_files_analyzed": 0,
        "unique_content_files": 0,
        "duplicate_files_count": 0,
        "canonical_variants_count": len(CANONICAL_CV_VARIANTS),
        "canonical_variants": CANONICAL_CV_VARIANTS,
        "suggested_import_path": "/home/agy/ChatGPT-Root/cv",
        "records": [],
    }


def sync_cv_collection_if_changed() -> dict[str, Any]:
    """Automatically detects new/updated CVs in persistent /home/agy/ChatGPT-Root/cv or private import dir."""
    candidate_dirs = [
        Path("/home/agy/ChatGPT-Root/cv"),
        settings.private_dir / "cv_collection_imported",
    ]
    active_dir = next((d for d in candidate_dirs if d.exists() and d.is_dir()), None)
    if not active_dir:
        return {"status": "no_cv_directory_found", "changed": False}

    # Compute lightweight directory mtime+size fingerprint without modifying any files
    entries = []
    for fp in sorted(active_dir.rglob("*")):
        if fp.is_file() and fp.suffix.lower() in SUPPORTED_EXTENSIONS:
            st = fp.stat()
            entries.append(f"{fp.relative_to(active_dir)}:{st.st_size}:{int(st.st_mtime)}")
    dir_sig = hashlib.sha256("\n".join(entries).encode("utf-8")).hexdigest()

    sig_file = settings.state_dir / "cv_collection_sync_sig.txt"
    prev_sig = sig_file.read_text(encoding="utf-8").strip() if sig_file.exists() else ""
    if prev_sig == dir_sig and CV_LIBRARY_FILE.exists():
        return {"status": "up_to_date", "changed": False, "source_folder": str(active_dir), "file_count": len(entries)}

    res = import_cv_collection(active_dir)
    if res.get("ok"):
        sig_file.write_text(dir_sig + "\n", encoding="utf-8")
        return {"status": "reindexed", "changed": True, "source_folder": str(active_dir), "total_files_analyzed": res["total_files_analyzed"]}
    return {"status": "error", "changed": False, "error": res.get("error")}
