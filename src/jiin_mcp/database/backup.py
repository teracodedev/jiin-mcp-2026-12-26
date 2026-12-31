"""書き込み前の .mdb バックアップ。自動復元は行わない。"""

from __future__ import annotations

import logging
import os
import shutil
from datetime import datetime
from pathlib import Path

from jiin_mcp.config import Settings
from jiin_mcp.database.exceptions import database_error
from jiin_mcp.database.file_identity import same_file
from jiin_mcp.database.integrity import verify_mdb_file
from jiin_mcp.errors import app_error
from jiin_mcp.utils.dates import now_in_timezone

logger = logging.getLogger("jiin_mcp.database")


def backup_directory(settings: Settings) -> Path:
    raw = settings.backup_directory.strip()
    if not raw:
        raise app_error("BACKUP_REQUIRED", "バックアップ先が設定されていません。")
    path = Path(raw).expanduser()
    try:
        resolved = path.resolve()
    except OSError:
        raise app_error("BACKUP_FAILED") from None
    return resolved


def ensure_backup_ready(settings: Settings) -> Path:
    if not settings.backup_enabled:
        raise app_error("BACKUP_REQUIRED", "バックアップが無効のため書き込みできません。")
    directory = backup_directory(settings)
    try:
        directory.mkdir(parents=True, exist_ok=True)
    except OSError:
        raise app_error("BACKUP_FAILED", "バックアップ先を作成できません。") from None
    if not os.access(directory, os.W_OK):
        raise app_error("BACKUP_FAILED", "バックアップ先に書き込めません。")
    usage = shutil.disk_usage(directory)
    if usage.free < 10 * 1024 * 1024:
        raise app_error("BACKUP_FAILED", "バックアップ先の空き容量が不足しています。")
    return directory


def create_backup(settings: Settings, source: Path) -> dict[str, object]:
    directory = ensure_backup_ready(settings)
    if not source.exists():
        raise database_error("DATABASE_NOT_FOUND")
    source_size = source.stat().st_size
    if shutil.disk_usage(directory).free < source_size + 1024 * 1024:
        raise app_error("BACKUP_FAILED", "バックアップ先の空き容量が不足しています。")

    stamp = now_in_timezone(settings.timezone)
    filename = f"jiin_backup_{stamp.strftime('%Y%m%d_%H%M%S_%f')}.mdb"
    destination = directory / filename
    if destination.exists():
        raise app_error("BACKUP_FAILED", "同名のバックアップが既に存在します。")
    if same_file(source, destination) if destination.exists() else False:
        raise app_error("BACKUP_FAILED")

    try:
        shutil.copy2(source, destination)
    except OSError:
        logger.warning("バックアップコピー失敗")
        raise app_error("BACKUP_FAILED") from None

    if not destination.exists():
        raise app_error("BACKUP_FAILED")
    try:
        verified = verify_mdb_file(destination, expected_size=source_size)
        source_hash = verify_mdb_file(source)["sha256"]
    except Exception:
        raise app_error("BACKUP_VERIFICATION_FAILED") from None
    if verified["sha256"] != source_hash:
        raise app_error("BACKUP_VERIFICATION_FAILED")
    logger.info("バックアップ作成 backup_id=%s", destination.stem)
    return {
        "backup_id": destination.stem,
        "created_at": stamp.isoformat(timespec="seconds"),
        "size": verified["size"],
        "sha256": verified["sha256"],
    }


def restore_backup_for_test(backup_path: Path, destination: Path) -> None:
    """検証用データベースへの復元試験専用。本番復元には使わない。"""
    verify_mdb_file(backup_path)
    if destination.exists() and same_file(backup_path, destination):
        raise app_error("BACKUP_FAILED")
    shutil.copy2(backup_path, destination)
    verify_mdb_file(destination, expected_size=backup_path.stat().st_size)


def backup_ready_status(settings: Settings) -> dict[str, object]:
    try:
        ensure_backup_ready(settings)
        return {"ready": True, "enabled": settings.backup_enabled}
    except Exception:
        return {"ready": False, "enabled": settings.backup_enabled}


def utc_stamp() -> str:
    return datetime.now().strftime("%Y%m%d_%H%M%S_%f")
