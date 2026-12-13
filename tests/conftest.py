"""Pytest isolation guard: prevents any test from writing to production ~/.local/share/auto-apply-jobs/ state."""

from __future__ import annotations

from pathlib import Path
import pytest


@pytest.fixture(autouse=True)
def _isolate_production_state(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Redirect mutable state/document paths in tests so production state is never overwritten."""
    import recruitment_manager.cv_library as cv_library
    from recruitment_manager.config import settings

    test_root = tmp_path / "isolated_runtime"
    test_state = test_root / "state"
    test_docs = test_root / "documents"
    test_private = test_root / "private"
    for d in (test_state, test_docs, test_private):
        d.mkdir(parents=True, exist_ok=True)

    monkeypatch.setattr(cv_library, "CV_LIBRARY_FILE", test_state / "cv_intelligence_library.json")
    monkeypatch.setattr(type(settings), "state_dir", property(lambda self: test_state))
    monkeypatch.setattr(type(settings), "documents_dir", property(lambda self: test_docs))
    monkeypatch.setattr(type(settings), "private_dir", property(lambda self: test_private))
