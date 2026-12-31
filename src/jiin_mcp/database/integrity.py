"""バックアップとデータベースファイルの整合性確認。"""

from __future__ import annotations

import hashlib
from pathlib import Path

from jiin_mcp.database.exceptions import database_error
from jiin_mcp.database.validation import validate_mdb_path


def file_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        while True:
            chunk = handle.read(1024 * 1024)
            if not chunk:
                break
            digest.update(chunk)
    return digest.hexdigest()


def verify_mdb_file(path: Path, *, expected_size: int | None = None) -> dict[str, object]:
    resolved = validate_mdb_path(str(path))
    size = resolved.stat().st_size
    if size <= 32:
        raise database_error("INVALID_DATABASE")
    if expected_size is not None and size != expected_size:
        raise database_error("INVALID_DATABASE", "バックアップのサイズが一致しません。")
    return {
        "size": size,
        "sha256": file_sha256(resolved),
        "readable": True,
    }
