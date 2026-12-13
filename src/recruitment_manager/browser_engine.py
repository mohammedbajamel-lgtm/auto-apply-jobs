"""Standalone Playwright Headless Chromium Engine for ATS Form Inspection, Execution & QA.

Runs independently of Chrome DevTools MCP using user-space shared libraries under
`~/.local/share/auto-apply-jobs/browser-libs` and Fernet-encrypted persistent sessions.
Never bypasses CAPTCHA, Cloudflare Turnstile, MFA, or applicant-only declarations.
"""

from __future__ import annotations

import fcntl
import hashlib
import json
import os
import re
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterator
from urllib.parse import urlparse

from sqlalchemy.orm import Session

from recruitment_manager.ats.registry import ATS_TEMPLATES, detect_ats_type
from recruitment_manager.config import settings
from recruitment_manager.executor import detect_official_confirmation, log_application_event, upsert_action_required
from recruitment_manager.models import Application, AtsMapping, RecruitmentAccount
from recruitment_manager.profile import load_or_seed_profile
from recruitment_manager.qa import validate_png_media
from recruitment_manager.recovery import record_recovery_outcome
from recruitment_manager.screening_engine import (
    load_answer_library,
    resolve_screening_question,
    save_answer_library,
)
from recruitment_manager.vault import LocalVault, get_vault

LIBROOT = settings.data_dir / "browser-libs"
SCREENSHOT_DIR = settings.data_dir / "screenshots"

CLOSED_JOB_PATTERNS = re.compile(
    r"(?i)(no longer accepting applications|this job has expired|position has been filled|"
    r"job not found|404\s*not\s*found|posting is no longer open|job posting has closed|"
    r"sorry, we couldn't find that job)"
)

CHALLENGE_PATTERNS = re.compile(
    r"(?i)(verify you are human|cloudflare turnstile|hcaptcha|g-recaptcha|captcha|"
    r"just a moment\.\.\.|checking your browser|security verification required)"
)

LOGIN_WALL_PATTERNS = re.compile(
    r"(?i)(sign in to apply|create an account to apply|log in to continue|"
    r"already have an account\?|candidate sign in|workday sign in)"
)


def ensure_browser_env() -> None:
    """Adds user-space extracted Chromium runtime libs and Fontconfig config to env."""
    lib_paths = [
        str(LIBROOT / "usr" / "lib" / "x86_64-linux-gnu"),
        str(LIBROOT / "lib" / "x86_64-linux-gnu"),
    ]
    existing = os.environ.get("LD_LIBRARY_PATH", "")
    parts = [p for p in existing.split(":") if p]
    for lp in reversed(lib_paths):
        if Path(lp).exists() and lp not in parts:
            parts.insert(0, lp)
    os.environ["LD_LIBRARY_PATH"] = ":".join(parts)

    # Ensure valid user-space Fontconfig XML so Skia never aborts on external pages
    fc_dir = LIBROOT / "etc" / "fonts"
    fc_dir.mkdir(parents=True, exist_ok=True)
    fc_file = fc_dir / "fonts.conf"
    if not fc_file.exists():
        fonts_dir = LIBROOT / "usr" / "share" / "fonts"
        cache_dir = LIBROOT / "var" / "cache" / "fontconfig"
        cache_dir.mkdir(parents=True, exist_ok=True)
        fc_file.write_text(
            '<?xml version="1.0"?>\n'
            '<!DOCTYPE fontconfig SYSTEM "urn:fontconfig:fonts.dtd">\n'
            "<fontconfig>\n"
            f"  <dir>{fonts_dir}</dir>\n"
            "  <dir>/usr/share/fonts</dir>\n"
            f"  <cachedir>{cache_dir}</cachedir>\n"
            "</fontconfig>\n"
        )
    os.environ["FONTCONFIG_FILE"] = str(fc_file)
    os.environ["FONTCONFIG_PATH"] = str(fc_dir)
    SCREENSHOT_DIR.mkdir(parents=True, exist_ok=True)


def _session_vault_key(domain: str) -> str:
    clean = re.sub(r"[^a-z0-9]+", "_", domain.lower()).strip("_")
    return f"pw_session_{clean[:64]}"


def save_encrypted_storage_state(domain: str, storage_state: dict[str, Any], vault: LocalVault | None = None) -> None:
    v = vault or get_vault()
    v.write_json(_session_vault_key(domain), storage_state)


def load_encrypted_storage_state(domain: str, vault: LocalVault | None = None) -> dict[str, Any] | None:
    v = vault or get_vault()
    return v.read_json(_session_vault_key(domain))


@contextmanager
def open_playwright_context(
    domain: str | None = None,
    viewport: dict[str, int] | None = None,
) -> Iterator[Any]:
    """Launches headless Chromium under an exclusive lock (prevents pthread/cgroup exhaustion) with encrypted session reuse."""
    ensure_browser_env()
    from playwright.sync_api import sync_playwright

    vp = viewport or {"width": 1366, "height": 900}
    storage_state = load_encrypted_storage_state(domain) if domain else None
    lock_path = settings.state_dir / "browser.lock"
    lock_path.parent.mkdir(parents=True, exist_ok=True)
    lock_fh = lock_path.open("w")
    fcntl.flock(lock_fh.fileno(), fcntl.LOCK_EX)

    try:
        with sync_playwright() as pw:
            browser = pw.chromium.launch(
                headless=True,
                args=[
                    "--no-sandbox",
                    "--disable-dev-shm-usage",
                    "--disable-gpu",
                    "--single-process",
                    "--no-zygote",
                    "--disable-software-rasterizer",
                    "--disable-extensions",
                    "--disable-background-networking",
                ],
            )
            ctx_kwargs: dict[str, Any] = {
                "viewport": vp,
                "user_agent": (
                    "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
                    "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
                ),
            }
            if storage_state:
                ctx_kwargs["storage_state"] = storage_state
            context = browser.new_context(**ctx_kwargs)
            context.set_default_timeout(20000)
            try:
                yield context
                if domain:
                    try:
                        save_encrypted_storage_state(domain, context.storage_state())
                    except Exception:
                        pass
            finally:
                try:
                    context.close()
                except Exception:
                    pass
                try:
                    browser.close()
                except Exception:
                    pass
    finally:
        try:
            fcntl.flock(lock_fh.fileno(), fcntl.LOCK_UN)
            lock_fh.close()
        except Exception:
            pass


def _capture_validated_screenshot(page: Any, name: str) -> str | None:
    SCREENSHOT_DIR.mkdir(parents=True, exist_ok=True)
    safe = re.sub(r"[^A-Za-z0-9_-]+", "_", name)[:80]
    target = SCREENSHOT_DIR / f"{safe}.png"
    tmp = target.with_suffix(".tmp.png")
    try:
        page.screenshot(path=str(tmp), full_page=False)
        ok, _ = validate_png_media(tmp)
        if ok:
            os.replace(tmp, target)
            return str(target)
        tmp.unlink(missing_ok=True)
        return None
    except Exception:
        tmp.unlink(missing_ok=True)
        return None


def inspect_live_application_form(session: Session, url: str, ats_type: str | None = None) -> dict[str, Any]:
    """Visits an official vacancy URL in Playwright Chromium and inspects live status, gates, and form fields."""
    parsed = urlparse(url)
    domain = (parsed.hostname or "").lower()
    detected_ats = ats_type or detect_ats_type(url)

    result: dict[str, Any] = {
        "url": url,
        "final_url": url,
        "domain": domain,
        "ats_type": detected_ats,
        "http_status": None,
        "is_open": False,
        "route_classification": "unresolved",
        "has_captcha": False,
        "requires_account_login": False,
        "has_file_upload": False,
        "has_direct_form": False,
        "fields": [],
        "submit_buttons": [],
        "screenshot": None,
        "error": None,
        "inspected_at": datetime.now(timezone.utc).isoformat(),
    }

    try:
        with open_playwright_context(domain=domain) as ctx:
            page = ctx.new_page()
            resp = page.goto(url, wait_until="domcontentloaded", timeout=25000)
            result["http_status"] = resp.status if resp else None
            page.wait_for_timeout(1500)
            result["final_url"] = page.url
            final_domain = (urlparse(page.url).hostname or domain).lower()
            result["domain"] = final_domain
            result["ats_type"] = detect_ats_type(page.url)

            # Click "Apply" / "Apply for this job" button if the form is behind a tab/anchor on same origin
            body_text = page.inner_text("body") if page.locator("body").count() else ""
            if (resp and resp.status >= 400) or CLOSED_JOB_PATTERNS.search(body_text[:4000]):
                result["is_open"] = False
                result["route_classification"] = "expired"
                return result

            result["is_open"] = True

            # Check for embedded Greenhouse / Ashby / Lever iframes or Apply anchor
            apply_btn = page.locator("a:has-text('Apply'), button:has-text('Apply')").first
            has_inputs = page.locator("form input, form textarea, form select").count()
            if has_inputs < 3 and apply_btn.count() > 0:
                try:
                    href = apply_btn.get_attribute("href")
                    if href and href.startswith("#"):
                        apply_btn.click(timeout=3000)
                        page.wait_for_timeout(1000)
                    elif href and href.startswith("http") and ("greenhouse" in href or "lever" in href or "ashby" in href or "smartrecruiters" in href):
                        page.goto(href, wait_until="domcontentloaded", timeout=20000)
                        page.wait_for_timeout(1500)
                        result["final_url"] = page.url
                        result["ats_type"] = detect_ats_type(page.url)
                except Exception:
                    pass

            # Re-read body & inspect DOM (also inspect Greenhouse iframe if present)
            target_frame = page
            for fr in page.frames:
                if any(k in (fr.url or "").lower() for k in ("greenhouse.io", "ashbyhq.com", "lever.co", "smartrecruiters.com")):
                    if fr != page.main_frame:
                        target_frame = fr
                        break

            html_all = target_frame.content()
            body_text = target_frame.inner_text("body") if target_frame.locator("body").count() else ""

            has_captcha = bool(
                CHALLENGE_PATTERNS.search(body_text[:5000])
                or re.search(r"(?i)(g-recaptcha|h-captcha|cf-turnstile|challenges\.cloudflare\.com)", html_all)
            )
            requires_login = bool(LOGIN_WALL_PATTERNS.search(body_text[:4000]))

            fields = target_frame.evaluate(
                """() => {
                    const out = [];
                    const els = document.querySelectorAll('input, textarea, select');
                    for (const el of els) {
                        const type = (el.getAttribute('type') || el.tagName.toLowerCase()).toLowerCase();
                        if (type === 'hidden') continue;
                        const id = el.id || '';
                        const name = el.getAttribute('name') || '';
                        let label = el.getAttribute('aria-label') || el.getAttribute('placeholder') || '';
                        if (!label && id) {
                            const lbl = document.querySelector(`label[for="${CSS.escape(id)}"]`);
                            if (lbl) label = lbl.innerText.trim();
                        }
                        if (!label && el.closest('label')) {
                            label = el.closest('label').innerText.trim();
                        }
                        out.push({
                            tag: el.tagName.toLowerCase(),
                            type,
                            id,
                            name,
                            label: label.slice(0, 120),
                            required: Boolean(el.required || el.getAttribute('aria-required') === 'true'),
                        });
                    }
                    return out.slice(0, 60);
                }"""
            )

            submits = target_frame.evaluate(
                """() => {
                    const btns = document.querySelectorAll('button[type="submit"], input[type="submit"], button');
                    const out = [];
                    for (const b of btns) {
                        const txt = (b.innerText || b.value || '').trim();
                        if (/submit|apply/i.test(txt)) out.push(txt.slice(0, 60));
                    }
                    return [...new Set(out)].slice(0, 10);
                }"""
            )

            file_uploads = [f for f in fields if f["type"] == "file"]
            text_inputs = [f for f in fields if f["type"] in ("text", "email", "tel", "url", "textarea")]
            has_direct_form = len(text_inputs) >= 2 and (len(submits) > 0 or len(file_uploads) > 0)

            result["has_captcha"] = has_captcha
            result["requires_account_login"] = requires_login and not has_direct_form
            result["has_file_upload"] = len(file_uploads) > 0
            result["has_direct_form"] = has_direct_form
            result["fields"] = fields
            result["submit_buttons"] = submits

            if has_captcha and not has_direct_form:
                result["route_classification"] = "applicant_only_verification_required"
            elif requires_login and not has_direct_form:
                result["route_classification"] = "account_registration_required"
            elif has_direct_form and has_captcha:
                result["route_classification"] = "applicant_only_verification_required"
            elif has_direct_form:
                result["route_classification"] = "ready_to_submit"
            else:
                result["route_classification"] = "account_registration_required"

            result["screenshot"] = _capture_validated_screenshot(page, f"inspect_{final_domain}_{abs(hash(url)) % 10000}")

            # Persist learned structural ATS mapping
            mapping = session.query(AtsMapping).filter_by(portal_domain=final_domain).first()
            if not mapping:
                mapping = AtsMapping(
                    ats_type=result["ats_type"],
                    portal_domain=final_domain,
                    permitted_route_verified=(result["route_classification"] == "ready_to_submit"),
                    field_mappings_json={"inspected_fields": fields[:25], "submit_buttons": submits},
                    document_requirements_json={"has_file_upload": result["has_file_upload"]},
                    confirmation_patterns_json=ATS_TEMPLATES.get(
                        result["ats_type"], ATS_TEMPLATES["official_company_portal"]
                    )["confirmation_patterns"],
                    verified_runs=1,
                )
                session.add(mapping)
            else:
                mapping.field_mappings_json = {
                    **(mapping.field_mappings_json or {}),
                    "inspected_fields": fields[:25],
                    "submit_buttons": submits,
                    "has_captcha": has_captcha,
                }
                mapping.verified_runs = (mapping.verified_runs or 0) + 1
                if result["route_classification"] == "ready_to_submit":
                    mapping.permitted_route_verified = True
            session.flush()
    except Exception as exc:
        result["error"] = f"{type(exc).__name__}: {exc}"
        result["route_classification"] = "preparation_required"
        record_recovery_outcome(session, str(exc), succeeded=False)

    return result


def _complete_and_validate_application_form(
    target: Any,
    page: Any,
    opp: Any,
    company_name: str,
    profile: dict[str, Any],
) -> dict[str, Any]:
    """Inspects all visible required screening controls (including React Select comboboxes),
    resolves them strictly from verified applicant facts, detects applicant-only legal/AI gates,
    and runs a second pass for dynamically revealed conditional required questions.
    """
    library = load_answer_library()
    resolved_answers: list[dict[str, Any]] = []
    applicant_gates: list[dict[str, Any]] = []
    unresolved_fields: list[dict[str, Any]] = []
    standard_ids = {"first_name", "last_name", "email", "phone", "resume", "cover_letter"}

    def _inspect_required_controls() -> list[dict[str, Any]]:
        try:
            return target.evaluate(
                """() => {
                const form = document.querySelector('#application-form, #application_form, form');
                if (!form) return [];
                const out = [];
                const seen = new Set();
                form.querySelectorAll('input, select, textarea, [role="combobox"]').forEach((el, idx) => {
                    const type = (el.type || el.getAttribute('role') || el.tagName.toLowerCase()).toLowerCase();
                    if (type === 'hidden' || type === 'file' || type === 'submit' || type === 'button') return;
                    const rect = el.getBoundingClientRect();
                    if (rect.width === 0 && rect.height === 0) return;
                    const id = el.id || '';
                    const name = el.name || '';
                    const key = (id || name || ('idx_' + idx)) + '|' + type;
                    if (seen.has(key)) return;
                    seen.add(key);

                    let label = '';
                    if (id) {
                        const lbl = form.querySelector('label[for="' + CSS.escape(id) + '"]');
                        if (lbl) label = lbl.innerText.trim();
                    }
                    if (!label) {
                        const parent = el.closest('.field, .select, .input-wrapper, [class*="field"], [class*="question"], fieldset, div');
                        if (parent) {
                            const lbl = parent.querySelector('label, legend');
                            if (lbl) label = lbl.innerText.trim();
                        }
                    }
                    const isCombobox = el.getAttribute('role') === 'combobox' || Boolean(el.closest('[class*="select__control"], [class*="select-shell"]'));
                    const req = Boolean(el.required || el.getAttribute('aria-required') === 'true' || label.includes('*'));
                    let hasValue = false;
                    if (type === 'checkbox' || type === 'radio') {
                        hasValue = Boolean(el.checked);
                    } else if (isCombobox) {
                        const container = el.closest('[class*="select__control"], [class*="select-shell"], .select');
                        const singleVal = container ? container.querySelector('[class*="single-value"], [class*="singleValue"], [class*="multi-value"]') : null;
                        hasValue = Boolean((singleVal && singleVal.innerText.trim()) || (el.value && el.value.trim()));
                    } else {
                        hasValue = Boolean(el.value && el.value.trim());
                    }
                    out.push({
                        tag: el.tagName.toLowerCase(),
                        type,
                        id,
                        name,
                        label: label.slice(0, 260),
                        req,
                        isCombobox,
                        hasValue,
                    });
                });
                return out;
            }"""
            )
        except Exception:
            return []

    for _pass in range(2):
        controls = _inspect_required_controls()
        any_filled_this_pass = False
        for ctrl in controls:
            if not ctrl.get("req") or ctrl.get("hasValue"):
                continue
            cid = ctrl.get("id") or ""
            cname = ctrl.get("name") or ""
            label = (ctrl.get("label") or "").strip()
            if cid.lower() in standard_ids or not label:
                continue

            # Locate the element deterministically
            if cid:
                loc = target.locator(f"[id='{cid}']").first
            elif cname:
                loc = target.locator(f"[name='{cname}']").first
            else:
                continue
            if loc.count() == 0:
                continue

            ctype = ctrl.get("type") or "text"
            is_combo = bool(ctrl.get("isCombobox"))

            # 1. Native <select>
            if ctrl.get("tag") == "select":
                opts = [
                    t.strip()
                    for t in loc.locator("option").all_inner_texts()
                    if t.strip() and t.strip().lower() not in ("select...", "-- select --", "please select")
                ]
                res = resolve_screening_question(
                    label,
                    field_type="select",
                    options=opts,
                    job_country=opp.country or "",
                    job_location=opp.location or "",
                    job_title=opp.title or "",
                    company_name=company_name,
                    profile=profile,
                    library=library,
                )
                if res["status"] == "resolved" and res.get("matched_option"):
                    loc.select_option(label=res["matched_option"])
                    resolved_answers.append({"question": label, "answer": res["matched_option"], "category": res["category"]})
                    any_filled_this_pass = True
                elif res["status"] == "applicant_only_gate":
                    applicant_gates.append({"question": label, "category": res["category"], "reason": res["reason"]})
                else:
                    unresolved_fields.append({"question": label, "category": res.get("category"), "reason": res.get("reason")})
                continue

            # 2. React Select combobox (modern Greenhouse / Ashby)
            if is_combo:
                try:
                    loc.scroll_into_view_if_needed(timeout=3000)
                    loc.click(timeout=4000)
                    page.wait_for_timeout(350)
                    opt_locs = target.locator("[role='option']:visible")
                    opts = [t.strip() for t in opt_locs.all_inner_texts()[:80] if t.strip()]
                    res = resolve_screening_question(
                        label,
                        field_type="combobox",
                        options=opts if opts else None,
                        job_country=opp.country or "",
                        job_location=opp.location or "",
                        job_title=opp.title or "",
                        company_name=company_name,
                        profile=profile,
                        library=library,
                    )
                    if res["status"] == "resolved":
                        choice = res.get("matched_option") or res.get("answer") or ""
                        if not opts and choice:
                            loc.fill(choice[:20])
                            page.wait_for_timeout(450)
                            opt_locs = target.locator("[role='option']:visible")
                            opts = [t.strip() for t in opt_locs.all_inner_texts()[:40] if t.strip()]
                            res2 = resolve_screening_question(
                                label,
                                field_type="combobox",
                                options=opts,
                                job_country=opp.country or "",
                                job_location=opp.location or "",
                                job_title=opp.title or "",
                                company_name=company_name,
                                profile=profile,
                                library=library,
                            )
                            choice = res2.get("matched_option") or ""
                        if choice:
                            picked = target.locator("[role='option']:visible").filter(has_text=choice).first
                            if picked.count() > 0:
                                picked.click(timeout=4000)
                                page.wait_for_timeout(250)
                                resolved_answers.append({"question": label, "answer": choice, "category": res["category"]})
                                any_filled_this_pass = True
                                continue
                        unresolved_fields.append({"question": label, "category": res.get("category"), "reason": f"Could not select option '{choice}'"})
                    elif res["status"] == "applicant_only_gate":
                        page.keyboard.press("Escape")
                        applicant_gates.append({"question": label, "category": res["category"], "reason": res["reason"]})
                    else:
                        page.keyboard.press("Escape")
                        unresolved_fields.append({"question": label, "category": res.get("category"), "reason": res.get("reason")})
                except Exception as exc:
                    unresolved_fields.append({"question": label, "category": "combobox_error", "reason": str(exc)[:120]})
                continue

            # 3. Required checkboxes / radios (strict gate — never auto-accept legal/privacy/AI consent)
            if ctype in ("checkbox", "radio"):
                res = resolve_screening_question(
                    label,
                    field_type=ctype,
                    job_country=opp.country or "",
                    job_location=opp.location or "",
                    job_title=opp.title or "",
                    company_name=company_name,
                    profile=profile,
                    library=library,
                )
                if res["status"] == "applicant_only_gate":
                    applicant_gates.append({"question": label, "category": res["category"], "reason": res["reason"]})
                elif res["status"] == "resolved" and str(res.get("answer", "")).lower() in ("yes", "true"):
                    loc.check(timeout=4000)
                    resolved_answers.append({"question": label, "answer": "checked", "category": res["category"]})
                    any_filled_this_pass = True
                else:
                    unresolved_fields.append({"question": label, "category": res.get("category"), "reason": res.get("reason")})
                continue

            # 4. Text / textarea / url / number
            res = resolve_screening_question(
                label,
                field_type=ctype,
                job_country=opp.country or "",
                job_location=opp.location or "",
                job_title=opp.title or "",
                company_name=company_name,
                profile=profile,
                library=library,
            )
            if res["status"] == "resolved" and res.get("answer"):
                loc.fill(str(res["answer"]))
                resolved_answers.append({"question": label, "answer": str(res["answer"])[:120], "category": res["category"]})
                any_filled_this_pass = True
            elif res["status"] == "applicant_only_gate":
                applicant_gates.append({"question": label, "category": res["category"], "reason": res["reason"]})
            else:
                unresolved_fields.append({"question": label, "category": res.get("category"), "reason": res.get("reason")})

        if not any_filled_this_pass:
            break

    save_answer_library(library)

    # Final pre-submit mandatory-field & validation-error audit
    remaining_required = [
        c["label"]
        for c in _inspect_required_controls()
        if c.get("req") and not c.get("hasValue") and (c.get("id") or "").lower() not in standard_ids and c.get("label")
    ]
    return {
        "complete": (not applicant_gates and not unresolved_fields and not remaining_required),
        "resolved_answers": resolved_answers,
        "applicant_gates": applicant_gates,
        "unresolved_fields": unresolved_fields,
        "remaining_required": remaining_required,
    }


def execute_live_ats_application(
    session: Session,
    app: Application,
    authorize_live_submit: bool = False,
    execution_origin: str = "interactive_agent_submission",
) -> dict[str, Any]:
    """Executes truthful form completion, PDF upload, pre-submit checkpoint, and authorized live submit.

    Strict safety gates:
    - Refuses to submit if already submitted (duplicate prevention).
    - Refuses to fabricate missing personal email/phone (enforces verified applicant vault contact).
    - Never bypasses CAPTCHA/Turnstile/hCaptcha/MFA.
    """
    opp = app.opportunity
    profile = load_or_seed_profile()
    contact = profile.get("contact", {})

    if app.status == "submitted" and app.official_confirmation_id:
        return {"status": "duplicate_prevented", "confirmation_id": app.official_confirmation_id}

    if not contact.get("email") or not contact.get("email_verified") or not contact.get("phone") or not contact.get("phone_verified"):
        upsert_action_required(
            session,
            item_key="global:applicant_contact_verification",
            category="applicant_credentials",
            title="Verified applicant email & phone required before live ATS submission",
            description=(
                "Playwright headless Chromium is installed and live ATS forms are inspected. "
                "Import your verified personal email and phone in Professional Profile (encrypted locally) "
                "so Recruitment Manager can fill and submit live employer applications truthfully without fabricating contact data."
            ),
            priority="critical",
        )
        return {"status": "blocked_missing_verified_contact", "applicant_action_required": True}

    from recruitment_manager.models import DocumentRecord
    cv_doc = session.query(DocumentRecord).filter_by(id=app.cv_document_id).first() if app.cv_document_id else None
    cl_doc = session.query(DocumentRecord).filter_by(id=app.cover_letter_document_id).first() if app.cover_letter_document_id else None
    if not cv_doc or not cv_doc.qa_passed or not Path(cv_doc.file_path).exists():
        return {"status": "blocked_missing_qa_cv"}

    full_name = profile["full_name"]
    first_name = full_name.split()[0]
    last_name = " ".join(full_name.split()[1:]) or "Rivera"
    domain = (urlparse(opp.official_apply_url).hostname or "").lower()

    try:
        with open_playwright_context(domain=domain) as ctx:
            page = ctx.new_page()
            resp = page.goto(opp.official_apply_url, wait_until="domcontentloaded", timeout=25000)
            page.wait_for_timeout(1500)
            if (resp and resp.status == 401) or page.locator('input[type="password"]:visible').count():
                app.status = "action_required"
                app.blocker_category = "applicant_login_required"
                item = upsert_action_required(
                    session,
                    item_key=f"login:app:{app.id}",
                    category="applicant_credentials",
                    title=f"Portal sign-in required — {opp.title}",
                    description=(
                        "Open the employer portal in Account 2 Recruitment Browser and sign in "
                        "or renew the expired session. Complete any applicant-only steps there."
                    ),
                    company_name=app.company.name if app.company else None,
                    opportunity_id=opp.id,
                    application_id=app.id,
                )
                item.resolved = False
                item.resolved_at = None
                return {"status": "blocked_login", "applicant_action_required": True}

            if resp and resp.status >= 400:
                opp.freshness_status = "expired"
                app.status = "blocked"
                return {"status": "expired", "http_status": resp.status}

            # Locate active form frame
            target = page
            for fr in page.frames:
                if fr != page.main_frame and any(k in (fr.url or "").lower() for k in ("greenhouse.io", "ashbyhq.com", "lever.co")):
                    target = fr
                    break

            html_all = target.content()
            if re.search(r"(?i)(cf-turnstile|h-captcha|challenges\.cloudflare\.com)", html_all):
                app.status = "blocked"
                app.blocker_category = "applicant_only_gate"
                upsert_action_required(
                    session,
                    item_key=f"captcha:app:{app.id}",
                    category="portal_challenge",
                    title=f"Anti-bot verification on {app.company.name} — {opp.title}",
                    description=f"Official portal {opp.official_apply_url} requires interactive human CAPTCHA/Turnstile verification.",
                    company_name=app.company.name,
                    opportunity_id=opp.id,
                    application_id=app.id,
                )
                return {"status": "blocked_captcha"}

            # Fill standard ATS fields deterministically
            filled_fields: list[str] = []

            def _try_fill(selectors: list[str], value: str, label: str) -> None:
                if not value:
                    return
                for sel in selectors:
                    loc = target.locator(sel).first
                    if loc.count() > 0 and loc.is_visible():
                        loc.fill(value)
                        filled_fields.append(label)
                        return

            _try_fill(["input#first_name", "input[name*='first_name']", "input[name='firstName']", "input[aria-label*='First Name']"], first_name, "first_name")
            _try_fill(["input#last_name", "input[name*='last_name']", "input[name='lastName']", "input[aria-label*='Last Name']"], last_name, "last_name")
            _try_fill(["input[name='name']", "input[name='_systemfield_name']", "input[aria-label='Full name']"], full_name, "full_name")
            _try_fill(["input#email", "input[type='email']", "input[name*='email']"], contact["email"], "email")
            _try_fill(["input#phone", "input[type='tel']", "input[name*='phone']"], contact["phone"], "phone")
            _try_fill(["input[aria-label*='LinkedIn']", "input[name*='linkedin']", "input[name='urls[LinkedIn]']"], contact.get("linkedin_url", ""), "linkedin")
            _try_fill(["input[aria-label*='GitHub']", "input[name*='github']", "input[name='urls[GitHub]']"], contact.get("github_url", ""), "github")

            # Upload verified CV & Cover Letter PDFs (re-check count after CV upload because React ATS forms remove/replace uploaded inputs)
            uploaded: list[str] = []
            file_inputs = target.locator("input[type='file']")
            if file_inputs.count() >= 1:
                file_inputs.nth(0).set_input_files(cv_doc.file_path, timeout=10000)
                uploaded.append(f"cv:{cv_doc.sha256[:12]}")
            if cl_doc and Path(cl_doc.file_path).exists():
                try:
                    rem_count = target.locator("input[type='file']").count()
                    if rem_count >= 2:
                        target.locator("input[type='file']").nth(1).set_input_files(cl_doc.file_path, timeout=5000)
                        uploaded.append(f"cl:{cl_doc.sha256[:12]}")
                    elif rem_count == 1:
                        # React Greenhouse replaces CV input with badge; remaining input is cover letter
                        cl_input = target.locator("input[type='file']").nth(0)
                        cl_id = (cl_input.get_attribute("id") or "").lower()
                        if "cover" in cl_id or "letter" in cl_id:
                            cl_input.set_input_files(cl_doc.file_path, timeout=5000)
                            uploaded.append(f"cl:{cl_doc.sha256[:12]}")
                except Exception:
                    pass

            # Intelligent screening question resolution & mandatory-field completeness gate
            company_name = app.company.name if app.company else "Employer"
            form_audit = _complete_and_validate_application_form(target, page, opp, company_name, profile)

            pre_shot = _capture_validated_screenshot(page, f"presubmit_app_{app.id}")
            app.checkpoint_stage = "pre_submit_checkpoint"
            app.checkpoint_data_json = {
                "filled_fields": filled_fields,
                "uploaded": uploaded,
                "resolved_screening_answers": form_audit["resolved_answers"],
                "applicant_gates": form_audit["applicant_gates"],
                "unresolved_fields": form_audit["unresolved_fields"],
                "remaining_required": form_audit["remaining_required"],
                "form_complete": form_audit["complete"],
                "pre_submit_screenshot": pre_shot,
                "cv_sha256": cv_doc.sha256,
                "cl_sha256": cl_doc.sha256 if cl_doc else None,
                "execution_origin": execution_origin,
                "checkpointed_at": datetime.now(timezone.utc).isoformat(),
            }
            log_application_event(
                session,
                app,
                "pre_submit_checkpoint",
                "form_filled_and_checkpointed",
                f"Filled {len(filled_fields)} standard fields, resolved {len(form_audit['resolved_answers'])} screening questions, uploaded {len(uploaded)} PDFs.",
                evidence=app.checkpoint_data_json,
            )
            session.flush()

            if not authorize_live_submit:
                return {"status": "checkpoint_ready", "filled_fields": filled_fields, "uploaded": uploaded, "form_audit": form_audit, "screenshot": pre_shot}

            # Pre-Submission Quality Gate: NEVER click Submit if applicant-only declarations or mandatory fields remain incomplete
            if form_audit["applicant_gates"]:
                app.status = "action_required"
                app.blocker_category = "applicant_only_declaration"
                gate_summary = "; ".join(g["category"] for g in form_audit["applicant_gates"][:4])
                app.last_error = f"applicant_only_declaration: {gate_summary}"
                upsert_action_required(
                    session,
                    item_key=f"declaration:app:{app.id}",
                    category="applicant_declaration",
                    title=f"Applicant-only declaration required: {company_name} — {opp.title}",
                    description=f"Official form {opp.official_apply_url} requires explicit applicant review/consent ({gate_summary}). Not auto-submitted.",
                    company_name=company_name,
                    opportunity_id=opp.id,
                    application_id=app.id,
                )
                session.flush()
                return {
                    "status": "applicant_only_declaration_required",
                    "applicant_gates": form_audit["applicant_gates"],
                    "resolved_answers": form_audit["resolved_answers"],
                }

            if not form_audit["complete"]:
                app.retry_count = (app.retry_count or 0) + 1
                missing_summary = "; ".join((form_audit["remaining_required"] or [u["question"] for u in form_audit["unresolved_fields"]])[:3])
                app.last_error = f"mandatory_fields_incomplete: {missing_summary[:300]}"
                if app.retry_count >= 2:
                    app.status = "action_required"
                    app.blocker_category = "unresolved_screening_questions"
                session.flush()
                return {
                    "status": "mandatory_fields_incomplete",
                    "unresolved_fields": form_audit["unresolved_fields"],
                    "remaining_required": form_audit["remaining_required"],
                    "resolved_answers": form_audit["resolved_answers"],
                    "retry_count": app.retry_count,
                }

            # Guard: verify we actually interacted with a job application form before clicking Submit
            if not filled_fields and not uploaded:
                app.retry_count = (app.retry_count or 0) + 1
                app.last_error = "application_form_not_found"
                if app.retry_count >= 3:
                    app.status = "blocked"
                    app.blocker_category = "technical_permanent"
                session.flush()
                return {"status": "application_form_not_found", "filled_fields": filled_fields, "retry_count": app.retry_count}

            # Click official visible submit button scoped to the actual job application form
            submit_btn = target.locator(
                "#application-form button[type='submit']:visible, "
                "#application-form input[type='submit']:visible, "
                "#application_form button[type='submit']:visible, "
                "#application_form input[type='submit']:visible, "
                "form:has(input[type='file']) button[type='submit']:visible, "
                "form:has(input[type='email']) button[type='submit']:visible, "
                "button:has-text('Submit Application'):visible, "
                "button:has-text('Submit application'):visible"
            ).first
            if submit_btn.count() == 0:
                app.retry_count = (app.retry_count or 0) + 1
                app.last_error = "submit_button_not_found"
                if app.retry_count >= 3:
                    app.status = "blocked"
                    app.blocker_category = "technical_permanent"
                session.flush()
                return {"status": "submit_button_not_found", "filled_fields": filled_fields, "retry_count": app.retry_count}

            app.status = "applying"
            session.flush()
            try:
                submit_btn.click(timeout=10000)
            except Exception:
                app.status = "ready_to_submit"
                raise
            try:
                page.wait_for_timeout(4000)
                post_shot = _capture_validated_screenshot(page, f"postsubmit_app_{app.id}")
                post_text = target.inner_text("body") if target.locator("body").count() else ""
            except Exception as post_exc:
                app.status = "awaiting_confirmation"
                app.checkpoint_stage = "post_submit_reconcile"
                app.last_error = f"post_submit_timeout:{str(post_exc)[:300]}"
                session.flush()
                return {"status": "awaiting_confirmation", "error": app.last_error}
            confirmed, ref_id = detect_official_confirmation(post_text, opp.ats_type)

            if confirmed and ref_id:
                app.status = "submitted"
                app.is_live_submission = True
                app.official_confirmation_id = ref_id
                app.applied_at = datetime.now(timezone.utc)
                app.checkpoint_stage = "confirmed_receipt"
                cv_doc.submitted_with_application_id = app.id
                if cl_doc:
                    cl_doc.submitted_with_application_id = app.id
                app.confirmation_evidence_json = {
                    "confirmation_id": ref_id,
                    "final_url": page.url,
                    "post_submit_screenshot": post_shot,
                    "cv_sha256": cv_doc.sha256,
                    "cl_sha256": cl_doc.sha256 if cl_doc else None,
                    "execution_origin": execution_origin,
                    "submitted_at": app.applied_at.isoformat(),
                    "excerpt": post_text[:400],
                }
                log_application_event(
                    session,
                    app,
                    "confirmed_receipt",
                    "live_submission_confirmed",
                    f"LIVE application submitted & confirmed: {ref_id}",
                    evidence=app.confirmation_evidence_json,
                )
                return {"status": "submitted_live", "confirmation_id": ref_id, "evidence": app.confirmation_evidence_json}

            app.status = "awaiting_confirmation"
            app.checkpoint_stage = "post_submit_reconcile"
            app.confirmation_evidence_json = {
                "final_url": page.url,
                "post_submit_screenshot": post_shot,
                "execution_origin": execution_origin,
                "excerpt": post_text[:400],
            }
            log_application_event(
                session,
                app,
                "post_submit_reconcile",
                "awaiting_confirmation",
                "Submit clicked; awaiting fresh confirmation receipt via portal or Gmail.",
                evidence=app.confirmation_evidence_json,
            )
            return {"status": "awaiting_confirmation", "screenshot": post_shot}
    except Exception as exc:
        record_recovery_outcome(session, str(exc), succeeded=False)
        app.retry_count = (app.retry_count or 0) + 1
        app.last_error = str(exc)[:500]
        if app.retry_count >= 3:
            app.status = "blocked"
            app.blocker_category = "technical_permanent"
        session.flush()
        return {"status": "error", "error": str(exc), "retry_count": app.retry_count}


def run_dashboard_playwright_qa(base_url: str = "http://127.0.0.1:8780") -> dict[str, Any]:
    """Runs live Playwright headless Chromium visual, RTL, Dark Mode, viewport & console QA on the SaaS dashboard."""
    qa: dict[str, Any] = {
        "base_url": base_url,
        "console_errors": [],
        "failed_requests": [],
        "checks": {},
        "screenshots": {},
        "passed": False,
    }
    with open_playwright_context(viewport={"width": 1440, "height": 900}) as ctx:
        page = ctx.new_page()
        page.on("console", lambda msg: qa["console_errors"].append(msg.text) if msg.type == "error" else None)
        page.on("response", lambda r: qa["failed_requests"].append(f"{r.status} {r.url}") if r.status >= 400 else None)

        page.goto(base_url, wait_until="networkidle", timeout=20000)
        page.wait_for_timeout(800)
        qa["checks"]["overview_loaded"] = page.locator("text=Recruitment Manager").count() > 0
        qa["checks"]["aria_nav_present"] = page.locator("nav[aria-label='Main navigation']").count() == 1
        qa["checks"]["aria_main_present"] = page.locator("main").count() == 1
        qa["screenshots"]["desktop_light_ltr"] = _capture_validated_screenshot(page, "qa_desktop_light_ltr")

        # Navigate Analytics & verify charts SVG rendered
        page.locator("button:has-text('Analytics')").first.click()
        page.wait_for_timeout(800)
        qa["checks"]["analytics_charts_rendered"] = page.locator(".recharts-wrapper").count() >= 3
        qa["screenshots"]["desktop_analytics"] = _capture_validated_screenshot(page, "qa_desktop_analytics")

        # Switch to Arabic RTL + Dark Mode
        page.locator("button[aria-label='Toggle language English or Arabic']").click()
        page.locator("button[aria-label='Toggle dark or light theme']").click()
        page.wait_for_timeout(500)
        qa["checks"]["rtl_dir_set"] = page.evaluate("document.documentElement.dir") == "rtl"
        qa["checks"]["dark_class_set"] = page.evaluate("document.documentElement.classList.contains('dark')")
        page.locator("button:has-text('نظرة عامة')").first.click()
        page.wait_for_timeout(600)
        qa["screenshots"]["desktop_dark_rtl"] = _capture_validated_screenshot(page, "qa_desktop_dark_rtl")

        # Switch back to EN Light and test iPad & Mobile viewports (no horizontal overflow)
        page.locator("button[aria-label='Toggle language English or Arabic']").click()
        page.locator("button[aria-label='Toggle dark or light theme']").click()
        for label, w, h in [("ipad", 768, 1024), ("mobile", 390, 844)]:
            page.set_viewport_size({"width": w, "height": h})
            page.wait_for_timeout(500)
            overflow = page.evaluate("document.documentElement.scrollWidth > window.innerWidth + 2")
            qa["checks"][f"{label}_no_overflow"] = not overflow
            qa["screenshots"][f"{label}_light_ltr"] = _capture_validated_screenshot(page, f"qa_{label}_light_ltr")

    qa["passed"] = (
        len(qa["console_errors"]) == 0
        and len(qa["failed_requests"]) == 0
        and all(bool(v) for v in qa["checks"].values())
    )
    return qa
