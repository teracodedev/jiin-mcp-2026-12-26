"""楽観的排他。スナップショットと現在値を比較する。"""

from __future__ import annotations

from typing import Any

from jiin_mcp.errors import app_error


def values_equal(left: object, right: object) -> bool:
    if left is None and (right is None or right == ""):
        return True
    if right is None and (left is None or left == ""):
        return True
    if left is None or right is None:
        return False
    return str(left) == str(right)


def detect_conflict(snapshot: dict[str, Any], current: dict[str, Any] | None) -> None:
    if current is None:
        raise app_error("WRITE_CONFLICT")
    watched = snapshot.get("watched") or snapshot
    current_watched = current.get("watched") or current
    if not isinstance(watched, dict) or not isinstance(current_watched, dict):
        raise app_error("WRITE_CONFLICT")
    for key, before in watched.items():
        if key not in current_watched or not values_equal(before, current_watched.get(key)):
            raise app_error("WRITE_CONFLICT")
