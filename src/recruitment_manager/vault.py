"""Owner-only Fernet encrypted local vault for applicant profile, credentials, and OAuth."""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

from cryptography.fernet import Fernet

from recruitment_manager.config import settings


class LocalVault:
    """Manages encrypted local JSON blobs outside the repository tree."""

    def __init__(self, vault_dir: Path | None = None) -> None:
        self.vault_dir = vault_dir or settings.vault_dir
        self.vault_dir.mkdir(parents=True, exist_ok=True)
        try:
            os.chmod(self.vault_dir, 0o700)
        except OSError:
            pass
        self._key_path = self.vault_dir / ".vault.key"
        self._fernet = Fernet(self._load_or_create_key())

    def _load_or_create_key(self) -> bytes:
        if self._key_path.exists():
            return self._key_path.read_bytes().strip()
        key = Fernet.generate_key()
        self._key_path.write_bytes(key)
        try:
            os.chmod(self._key_path, 0o600)
        except OSError:
            pass
        return key

    def _blob_path(self, name: str) -> Path:
        safe = "".join(c for c in name if c.isalnum() or c in ("-", "_"))
        if not safe:
            raise ValueError("Invalid vault blob name")
        return self.vault_dir / f"{safe}.enc"

    def write_json(self, name: str, payload: dict[str, Any]) -> Path:
        raw = json.dumps(payload, ensure_ascii=False, indent=2).encode("utf-8")
        encrypted = self._fernet.encrypt(raw)
        path = self._blob_path(name)
        tmp = path.with_suffix(".enc.tmp")
        tmp.write_bytes(encrypted)
        try:
            os.chmod(tmp, 0o600)
        except OSError:
            pass
        os.replace(tmp, path)
        return path

    def read_json(self, name: str) -> dict[str, Any] | None:
        path = self._blob_path(name)
        if not path.exists():
            return None
        decrypted = self._fernet.decrypt(path.read_bytes())
        return json.loads(decrypted.decode("utf-8"))

    def exists(self, name: str) -> bool:
        return self._blob_path(name).exists()

    def store_account_credential(
        self, ref: str, portal_domain: str, email: str, password: str, notes: str = ""
    ) -> str:
        creds = self.read_json("recruitment_credentials") or {}
        creds[ref] = {
            "portal_domain": portal_domain,
            "email": email,
            "password": password,
            "notes": notes,
        }
        self.write_json("recruitment_credentials", creds)
        return ref

    def has_account_credential(self, ref: str) -> bool:
        creds = self.read_json("recruitment_credentials") or {}
        return ref in creds


def get_vault() -> LocalVault:
    return LocalVault()
