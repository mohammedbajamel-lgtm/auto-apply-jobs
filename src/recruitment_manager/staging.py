"""Secure, ephemeral, 0700-protected CV staging for workspace-scoped browser file uploads.

Copies a verified applicant PDF from ~/.local/share/auto-apply-jobs/documents/ into a gitignored
0700 workspace staging directory only for the duration of a permitted portal upload, records its
SHA-256 hash, and removes the temporary copy immediately after upload.
"""

from __future__ import annotations

import hashlib
import os
import shutil
from pathlib import Path
from typing import Any

STAGING_DIR = Path(__file__).resolve().parents[2] / ".runtime_staging"


def stage_cv_for_portal_upload(source_pdf: str | Path) -> dict[str, Any]:
    src = Path(source_pdf).expanduser().resolve()
    if not src.exists() or not src.is_file():
        raise FileNotFoundError(f"Source PDF not found: {src}")

    STAGING_DIR.mkdir(parents=True, exist_ok=True)
    os.chmod(STAGING_DIR, 0o700)

    digest = hashlib.sha256(src.read_bytes()).hexdigest()
    staged = STAGING_DIR / src.name
    shutil.copy2(src, staged)
    os.chmod(staged, 0o600)
    return {
        "staged_path": str(staged),
        "source_path": str(src),
        "sha256": digest,
        "bytes": staged.stat().st_size,
    }


def cleanup_staged_cv(staged_path: str | Path | None = None) -> int:
    """Removes a specific staged PDF or purges all temporary files in .runtime_staging."""
    removed = 0
    if staged_path:
        p = Path(staged_path)
        if p.exists() and p.is_file() and p.resolve().parent == STAGING_DIR.resolve():
            p.unlink(missing_ok=True)
            removed += 1
        return removed

    if STAGING_DIR.exists():
        for fp in STAGING_DIR.iterdir():
            if fp.is_file():
                fp.unlink(missing_ok=True)
                removed += 1
    return removed
