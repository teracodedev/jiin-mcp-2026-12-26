"""Access接続環境の診断。個人情報や環境変数の値は返さない。"""

from __future__ import annotations

import platform
import struct
import sys
from typing import Any

from jiin_mcp.config import ALLOWED_DB_DRIVERS, Settings

PREFERRED_DRIVERS = (
    "Microsoft Access Driver (*.mdb, *.accdb)",
    "Microsoft Access Driver (*.mdb)",
)


def python_bitness() -> int:
    return struct.calcsize("P") * 8


def list_odbc_drivers() -> list[str]:
    try:
        import pyodbc
    except ImportError:
        return []
    try:
        return list(pyodbc.drivers())
    except Exception:
        return []


def access_drivers(available: list[str] | None = None) -> list[str]:
    drivers = available if available is not None else list_odbc_drivers()
    return [name for name in PREFERRED_DRIVERS if name in drivers]


def select_driver(settings: Settings, available: list[str] | None = None) -> str | None:
    found = access_drivers(available)
    if settings.db_driver != "auto":
        drivers = available if available is not None else list_odbc_drivers()
        return settings.db_driver if settings.db_driver in drivers else None
    for name in PREFERRED_DRIVERS:
        if name in found:
            return name
    return None


def pyodbc_status() -> dict[str, Any]:
    try:
        import pyodbc
    except ImportError:
        return {"installed": False, "version": None}
    return {"installed": True, "version": getattr(pyodbc, "version", None)}


def diagnose_environment(settings: Settings) -> dict[str, Any]:
    """check_access_environment 用の診断結果。"""
    pyodbc_info = pyodbc_status()
    available_all = list_odbc_drivers() if pyodbc_info["installed"] else []
    found = access_drivers(available_all)
    selected = select_driver(settings, available_all)
    bits = python_bitness()
    issues: list[str] = []

    if sys.platform != "win32":
        issues.append("Windows以外の環境ではAccess ODBCドライバーを利用できません。")
    if not pyodbc_info["installed"]:
        issues.append("pyodbcがインストールされていません。")
    if pyodbc_info["installed"] and not found:
        issues.append(
            "このPythonから利用できるAccess ODBCドライバーがありません。"
            "Pythonとドライバーの32bit/64bitを合わせてください。"
        )
    if selected is None and found:
        issues.append("指定されたODBCドライバーはこのPythonから利用できません。")
    if bits == 64 and "Microsoft Access Driver (*.mdb)" not in found and not found:
        issues.append(
            "64bit Pythonでは、古い32bit専用の Microsoft Access Driver (*.mdb) は利用できません。"
        )

    mdb_supported = selected is not None
    ready = (
        sys.platform == "win32" and bool(pyodbc_info["installed"]) and mdb_supported and not issues
    )
    if settings.db_driver != "auto" and settings.db_driver not in ALLOWED_DB_DRIVERS:
        ready = False

    return {
        "python_version": platform.python_version(),
        "python_bits": bits,
        "windows_architecture": platform.machine(),
        "pyodbc_installed": pyodbc_info["installed"],
        "pyodbc_version": pyodbc_info["version"],
        "available_access_drivers": found,
        "selected_driver": selected,
        "required_driver_present": bool(found),
        "mdb_supported": mdb_supported,
        "architecture_compatible": bool(found),
        "ready": ready,
        "issues": issues,
    }
