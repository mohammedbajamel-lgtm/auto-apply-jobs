"""Isolated configuration for Auto_apply_jobs (Antigravity Account 2)."""

from __future__ import annotations

import os
from pathlib import Path
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="AUTO_APPLY_JOBS_",
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    project_name: str = "Auto_apply_jobs"
    employee_name: str = "Recruitment Manager"
    antigravity_account: str = "Antigravity Account 2"
    host_identity: str = os.uname().nodename

    project_root: Path = Path(__file__).resolve().parent.parent.parent
    data_dir: Path = Path.home() / ".local" / "share" / "auto-apply-jobs"

    # Supports postgresql+psycopg://... or default local SQLite WAL
    database_url: str = ""

    api_host: str = "127.0.0.1"
    api_port: int = 8780
    # V3 Operating Policy: No artificial 10-app daily stopping cap; 100-200+ throughput objectives
    daily_application_target: int = 100
    stretch_daily_target: int = 200
    enforce_hard_daily_cap: bool = False
    daily_discovery_target: int = 500
    daily_evaluation_target: int = 200
    actionable_queue_buffer: int = 100
    worker_poll_interval_seconds: int = 300
    max_retries_per_task: int = 3
    zero_paid_external_apis: bool = True
    allocation_policy: dict[str, int] = {
        "application_execution_pct": 45,
        "cv_tailoring_and_qa_pct": 20,
        "recruiter_comms_and_interviews_pct": 15,
        "eligibility_and_sponsorship_pct": 10,
        "ai_discovery_judgment_pct": 5,
        "maintenance_and_reporting_pct": 5,
    }

    @property
    def private_dir(self) -> Path:
        return self.data_dir / "private"

    @property
    def vault_dir(self) -> Path:
        return self.data_dir / "vault"

    @property
    def documents_dir(self) -> Path:
        return self.data_dir / "documents"

    @property
    def backups_dir(self) -> Path:
        return self.data_dir / "backups"

    @property
    def logs_dir(self) -> Path:
        return self.data_dir / "logs"

    @property
    def state_dir(self) -> Path:
        return self.data_dir / "state"

    @property
    def effective_database_url(self) -> str:
        if self.database_url:
            return self.database_url
        db_path = self.state_dir / "recruitment.db"
        return f"sqlite:///{db_path}"

    def ensure_directories(self) -> None:
        for path in [
            self.data_dir,
            self.private_dir,
            self.vault_dir,
            self.documents_dir,
            self.backups_dir,
            self.logs_dir,
            self.state_dir,
        ]:
            path.mkdir(parents=True, exist_ok=True)
        for restricted in [self.data_dir, self.private_dir, self.vault_dir]:
            try:
                os.chmod(restricted, 0o700)
            except OSError:
                pass


settings = Settings()
settings.ensure_directories()
