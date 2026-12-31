"""データベースファイルの実体識別。パス文字列だけでは同一性を判断しない。"""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from jiin_mcp.database.exceptions import database_error
from jiin_mcp.database.validation import validate_mdb_path


@dataclass(frozen=True)
class FileIdentity:
    resolved: str
    device: int
    inode: int
    size: int


def identity_of(path: Path) -> FileIdentity:
    resolved = path.resolve()
    try:
        stat = resolved.stat()
    except OSError:
        raise database_error("INVALID_DATABASE") from None
    return FileIdentity(
        resolved=str(resolved).casefold(),
        device=int(stat.st_dev),
        inode=int(stat.st_ino),
        size=int(stat.st_size),
    )


def same_file(left: Path, right: Path) -> bool:
    try:
        if left.exists() and right.exists() and os.path.samefile(left, right):
            return True
    except OSError:
        pass
    left_id = identity_of(left)
    right_id = identity_of(right)
    if left_id.resolved == right_id.resolved:
        return True
    if left_id.inode and right_id.inode:
        return left_id.device == right_id.device and left_id.inode == right_id.inode
    return False


def resolve_mdb(raw_path: str) -> Path:
    return validate_mdb_path(raw_path)


def assert_distinct_databases(primary: str, other: str) -> None:
    if not primary or not other:
        return
    left = resolve_mdb(primary)
    right = resolve_mdb(other)
    if same_file(left, right):
        raise database_error(
            "INVALID_DATABASE",
            "検証用データベースと参照用データベースが同一ファイルです。",
        )
