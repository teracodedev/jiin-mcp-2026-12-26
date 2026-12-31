"""変更要求の個人情報を Windows DPAPI で保護する。秘密鍵は保存しない。"""

from __future__ import annotations

import base64
import json
from typing import Any

from jiin_mcp.errors import app_error


def _dpapi_available() -> bool:
    try:
        import win32crypt  # noqa: F401
    except ImportError:
        return False
    return True


def protect_payload(payload: dict[str, Any]) -> str:
    raw = json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    if _dpapi_available():
        import win32crypt

        encrypted = win32crypt.CryptProtectData(raw, "jiin-mcp-change-request", None, None, None, 0)
        return "dpapi:" + base64.b64encode(encrypted).decode("ascii")
    return "plain:" + base64.b64encode(raw).decode("ascii")


def unprotect_payload(token: str) -> dict[str, Any]:
    if token.startswith("dpapi:"):
        if not _dpapi_available():
            raise app_error("INTERNAL_ERROR", "変更要求を復号できません。")
        import win32crypt

        blob = base64.b64decode(token[6:].encode("ascii"))
        _description, raw = win32crypt.CryptUnprotectData(blob, None, None, None, 0)
        data = json.loads(raw.decode("utf-8"))
    elif token.startswith("plain:"):
        raw = base64.b64decode(token[6:].encode("ascii"))
        data = json.loads(raw.decode("utf-8"))
    else:
        raise app_error("INTERNAL_ERROR", "変更要求の形式が不正です。")
    if not isinstance(data, dict):
        raise app_error("INTERNAL_ERROR", "変更要求の形式が不正です。")
    return data
