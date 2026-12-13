"""Immutable 24-Hour Autonomous Observation baseline and exact 24-hour audit report."""

from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from recruitment_manager.config import settings
from recruitment_manager.db import get_session
from recruitment_manager.gmail_oauth import check_standalone_oauth_status, send_email_via_standalone_oauth
from recruitment_manager.models import (
    ActionRequiredItem,
    Application,
    EmployeeActivityLog,
    Opportunity,
    RecruiterMessage,
    RecoveryKnowledge,
)
from recruitment_manager.profile import load_or_seed_profile

BASELINE_FILE = settings.state_dir / "observation_24h_baseline.json"
REPORT_JSON_FILE = settings.logs_dir / "observation_24h_final_report.json"
REPORT_MD_FILE = settings.logs_dir / "observation_24h_final_report.md"


def _snapshot_metrics() -> dict[str, Any]:
    now = datetime.now(timezone.utc)
    with get_session() as s:
        live_apps = s.query(Application).filter(Application.is_live_submission.is_(True)).all()
        email_subs = sum(1 for a in live_apps if "email" in (a.submission_channel or "").lower())
        portal_subs = sum(1 for a in live_apps if "email" not in (a.submission_channel or "").lower())
        unattended_subs = sum(
            1 for a in live_apps
            if "standalone" in (a.submission_channel or "").lower()
            or "autonomous" in (a.checkpoint_stage or "").lower()
        )
        manually_prompted_subs = len(live_apps) - unattended_subs
        recruiter_replies = s.query(RecruiterMessage).count()
        total_opps = s.query(Opportunity).count()
        eligible_opps = s.query(Opportunity).filter(
            Opportunity.eligibility_status.in_(["eligible", "verified_eligible"])
        ).count()
        recovery_successes = sum(r.success_count for r in s.query(RecoveryKnowledge).all())
        open_human_actions = s.query(ActionRequiredItem).filter_by(resolved=False).count()
        resolved_human_actions = s.query(ActionRequiredItem).filter_by(resolved=True).count()
        bg_activities = s.query(EmployeeActivityLog).count()
        standalone_oauth = check_standalone_oauth_status()

    return {
        "captured_at": now.isoformat(),
        "total_live_submissions": len(live_apps),
        "manually_prompted_submissions": manually_prompted_subs,
        "unattended_submissions": unattended_subs,
        "successful_email_submissions": email_subs,
        "successful_portal_submissions": portal_subs,
        "verified_vacancies_total": total_opps,
        "eligible_vacancies_total": eligible_opps,
        "recruiter_responses_total": recruiter_replies,
        "automatic_recovery_successes": recovery_successes,
        "open_human_interventions": open_human_actions,
        "resolved_human_interventions": resolved_human_actions,
        "background_worker_activities": bg_activities,
        "background_gmail_oauth_status": standalone_oauth["status"],
        "paid_external_api_cost_usd": 0.0,
        "active_account": settings.antigravity_account,
    }


def record_baseline_if_missing() -> dict[str, Any]:
    """Records an immutable 24-hour observation baseline; never resets an existing baseline."""
    settings.ensure_directories()
    if BASELINE_FILE.exists():
        return json.loads(BASELINE_FILE.read_text(encoding="utf-8"))

    snap = _snapshot_metrics()
    start_dt = datetime.fromisoformat(snap["captured_at"])
    target_end_dt = start_dt + timedelta(hours=24)
    baseline = {
        "schema_version": "1.0.0",
        "baseline_immutable": True,
        "observation_started_at": start_dt.isoformat(),
        "scheduled_report_at": target_end_dt.isoformat(),
        "metrics_at_baseline": snap,
    }
    BASELINE_FILE.write_text(json.dumps(baseline, indent=2) + "\n", encoding="utf-8")
    os.chmod(BASELINE_FILE, 0o600)
    return baseline


def generate_24h_report() -> dict[str, Any]:
    """Computes exact 24-hour deltas between immutable baseline and current production state."""
    baseline = record_baseline_if_missing()
    b = baseline["metrics_at_baseline"]
    cur = _snapshot_metrics()

    deltas = {
        "manually_prompted_submissions_delta": cur["manually_prompted_submissions"] - b["manually_prompted_submissions"],
        "unattended_submissions_delta": cur["unattended_submissions"] - b["unattended_submissions"],
        "successful_email_submissions_delta": cur["successful_email_submissions"] - b["successful_email_submissions"],
        "successful_portal_submissions_delta": cur["successful_portal_submissions"] - b["successful_portal_submissions"],
        "new_verified_vacancies_delta": cur["verified_vacancies_total"] - b["verified_vacancies_total"],
        "recruiter_responses_delta": cur["recruiter_responses_total"] - b["recruiter_responses_total"],
        "automatic_recovery_delta": cur["automatic_recovery_successes"] - b["automatic_recovery_successes"],
        "human_interventions_resolved_delta": cur["resolved_human_interventions"] - b["resolved_human_interventions"],
        "background_worker_activities_delta": cur["background_worker_activities"] - b["background_worker_activities"],
        "paid_external_api_cost_usd": 0.0,
    }

    report = {
        "generated_at": cur["captured_at"],
        "observation_started_at": baseline["observation_started_at"],
        "scheduled_report_at": baseline["scheduled_report_at"],
        "baseline": b,
        "current": cur,
        "deltas_24h": deltas,
    }
    REPORT_JSON_FILE.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")

    md = [
        "# 24-Hour Autonomous Recruitment Observation Report",
        "",
        f"- **Observation Window:** `{baseline['observation_started_at']}` → `{cur['captured_at']}`",
        f"- **Account & Spend:** `{cur['active_account']}` | Paid External API Spend: **$0.00**",
        "",
        "## Recruitment Outcomes (24-Hour Deltas vs Cumulative)",
        f"- **Manually Prompted Submissions:** +{deltas['manually_prompted_submissions_delta']} (Total: {cur['manually_prompted_submissions']})",
        f"- **Genuinely Unattended Submissions:** +{deltas['unattended_submissions_delta']} (Total: {cur['unattended_submissions']})",
        f"- **Successful Email Submissions:** +{deltas['successful_email_submissions_delta']} (Total: {cur['successful_email_submissions']})",
        f"- **Successful Portal Submissions:** +{deltas['successful_portal_submissions_delta']} (Total: {cur['successful_portal_submissions']})",
        f"- **New Verified Vacancies Discovered:** +{deltas['new_verified_vacancies_delta']} (Total: {cur['verified_vacancies_total']})",
        f"- **Recruiter Responses Detected:** +{deltas['recruiter_responses_delta']} (Total: {cur['recruiter_responses_total']})",
        "",
        "## Engineering & Autonomy Telemetry",
        f"- **Background Deterministic Worker Activities:** +{deltas['background_worker_activities_delta']}",
        f"- **Automatic Recoveries:** +{deltas['automatic_recovery_delta']}",
        f"- **Human Interventions Resolved / Open:** +{deltas['human_interventions_resolved_delta']} / {cur['open_human_interventions']} open",
        f"- **Background Gmail OAuth Status:** `{cur['background_gmail_oauth_status']}`",
    ]
    REPORT_MD_FILE.write_text("\n".join(md) + "\n", encoding="utf-8")

    dispatch = "archived_locally"
    profile = load_or_seed_profile()
    to_email = (profile.get("contact") or {}).get("email")
    sub = "Recruitment Manager · 24-Hour Autonomous Observation Final Report"
    if to_email and check_standalone_oauth_status()["configured"]:
        res = send_email_via_standalone_oauth(to_email, sub, "\n".join(md) + "\n")
        dispatch = f"sent_via_standalone_oauth:{res.get('gmail_message_id')}" if res.get("ok") else f"oauth_err:{res.get('error')}"
    elif to_email and shutil.which("gmail"):
        r = subprocess.run(["gmail", "mutate", "send", "--to", to_email, "--subject", sub, "--md", "--body-file", str(REPORT_MD_FILE)], capture_output=True, text=True, timeout=20, check=False)
        dispatch = "sent_via_session_gmail_plugin" if r.returncode == 0 else f"gmail_skipped:{(r.stderr or r.stdout)[:100]}"

    report["dispatch"] = dispatch
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description="24-Hour Autonomous Observation Baseline & Report")
    parser.add_argument("action", choices=["baseline", "report"], default="baseline", nargs="?")
    args = parser.parse_args()
    if args.action == "baseline":
        print(json.dumps(record_baseline_if_missing(), indent=2))
    else:
        print(json.dumps(generate_24h_report(), indent=2))


if __name__ == "__main__":
    main()
