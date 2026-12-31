"""書き込み管理領域のパス。MCP引数からは変更できない。"""

from __future__ import annotations

import os
from pathlib import Path

from jiin_mcp.config import Settings


def default_store_root() -> Path:
    local = os.environ.get("LOCALAPPDATA", "").strip()
    if local:
        return Path(local) / "jiin-mcp"
    return Path.home() / ".jiin-mcp"


def store_root(settings: Settings) -> Path:
    raw = settings.write_store_directory.strip()
    root = Path(raw).expanduser() if raw else default_store_root()
    root.mkdir(parents=True, exist_ok=True)
    return root.resolve()


def request_db_path(settings: Settings) -> Path:
    return store_root(settings) / "change_requests.sqlite"


def lock_path(settings: Settings) -> Path:
    return store_root(settings) / "write.lock"


def audit_directory(settings: Settings) -> Path:
    raw = settings.audit_directory.strip()
    path = Path(raw).expanduser() if raw else store_root(settings) / "audit"
    path.mkdir(parents=True, exist_ok=True)
    return path.resolve()
