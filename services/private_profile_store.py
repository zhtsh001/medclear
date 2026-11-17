from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

from cryptography.fernet import Fernet, InvalidToken

ROOT_DIR = Path(__file__).resolve().parents[1]
PRIVATE_PROFILE_PATH = ROOT_DIR / "data" / "private" / "student_profiles.enc"
PROFILE_KEY_ENV = "MEDCLEAR_PROFILE_KEY"


class PrivateProfileStoreError(RuntimeError):
    pass


def _cipher() -> Fernet:
    raw_key = os.getenv(PROFILE_KEY_ENV)
    if not raw_key:
        raise PrivateProfileStoreError(
            f"{PROFILE_KEY_ENV} is not configured. Student DOB cannot be stored safely."
        )

    try:
        return Fernet(raw_key.encode("utf-8"))
    except (TypeError, ValueError) as exc:
        raise PrivateProfileStoreError(f"{PROFILE_KEY_ENV} is invalid.") from exc


def _read_profiles() -> dict[str, Any]:
    if not PRIVATE_PROFILE_PATH.exists():
        return {"profiles": {}}

    try:
        encrypted = PRIVATE_PROFILE_PATH.read_bytes()
        decrypted = _cipher().decrypt(encrypted)
        data = json.loads(decrypted.decode("utf-8"))
    except (InvalidToken, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise PrivateProfileStoreError("The private student profile store cannot be decrypted.") from exc

    data.setdefault("profiles", {})
    return data


def _write_profiles(data: dict[str, Any]) -> None:
    PRIVATE_PROFILE_PATH.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    payload = json.dumps(data, separators=(",", ":")).encode("utf-8")
    PRIVATE_PROFILE_PATH.write_bytes(_cipher().encrypt(payload))
    PRIVATE_PROFILE_PATH.chmod(0o600)


def save_private_profile(record_id: int, date_of_birth: str) -> None:
    data = _read_profiles()
    data["profiles"][str(record_id)] = {"date_of_birth": date_of_birth}
    _write_profiles(data)


def load_private_profile(record_id: int) -> dict[str, str] | None:
    return _read_profiles()["profiles"].get(str(record_id))
