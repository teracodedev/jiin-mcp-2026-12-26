"""接続対象の .mdb ファイルを検証する。拡張子だけでは判断しない。"""

from __future__ import annotations

import ctypes
import os
from pathlib import Path

from jiin_mcp.database.exceptions import database_error

JET_HEADER = b"Standard Jet DB"
ACE_HEADER = b"Standard ACE DB"
DRIVE_REMOTE = 4
MAX_HEADER_BYTES = 32


def _is_unc_path(raw: str) -> bool:
    normalized = raw.replace("/", "\\")
    return normalized.startswith("\\\\") or normalized.startswith("//")


def _drive_root(path: Path) -> str | None:
    drive = path.drive
    if not drive:
        return None
    if drive.endswith(":"):
        return drive + "\\"
    return None


def is_network_path(path: Path) -> bool:
    raw = str(path)
    if _is_unc_path(raw):
        return True
    try:
        resolved = path if path.is_absolute() else path.resolve()
    except OSError:
        resolved = path
    if _is_unc_path(str(resolved)):
        return True
    root = _drive_root(resolved)
    if root is None:
        return False
    drive_type = int(ctypes.windll.kernel32.GetDriveTypeW(root))
    return drive_type == DRIVE_REMOTE


def validate_mdb_path(raw_path: str) -> Path:
    """ローカルの .mdb ファイルであることを確認し、解決済みパスを返す。"""
    if not raw_path or not raw_path.strip():
        raise database_error("DATABASE_NOT_CONFIGURED")

    candidate = Path(raw_path.strip())
    if is_network_path(candidate):
        raise database_error("NETWORK_PATH_NOT_ALLOWED", "ネットワークパスは接続対象外です。")

    suffix = candidate.suffix
    if suffix.lower() != ".mdb":
        raise database_error("INVALID_FILE_FORMAT")

    try:
        resolved = candidate.expanduser().resolve(strict=False)
    except OSError:
        raise database_error("INVALID_DATABASE") from None

    if is_network_path(resolved):
        raise database_error("NETWORK_PATH_NOT_ALLOWED", "ネットワークパスは接続対象外です。")

    if resolved.suffix.lower() != ".mdb":
        raise database_error("INVALID_FILE_FORMAT")
    if any(ch in str(resolved) for ch in ";{}"):
        raise database_error(
            "INVALID_DATABASE", "データベースパスに使用できない文字が含まれています。"
        )

    if not resolved.exists():
        raise database_error("DATABASE_NOT_FOUND")
    if not resolved.is_file():
        raise database_error("INVALID_DATABASE")

    if not os.access(resolved, os.R_OK):
        raise database_error("PERMISSION_DENIED")

    _validate_jet_header(resolved)
    return resolved


def _validate_jet_header(path: Path) -> None:
    try:
        with path.open("rb") as handle:
            header = handle.read(MAX_HEADER_BYTES)
    except PermissionError:
        raise database_error("PERMISSION_DENIED") from None
    except OSError:
        raise database_error("INVALID_DATABASE") from None

    if len(header) < 20:
        raise database_error("INVALID_DATABASE")
    marker = header[4:19]
    if marker == ACE_HEADER:
        raise database_error("INVALID_FILE_FORMAT")
    if marker != JET_HEADER:
        raise database_error("INVALID_DATABASE")
