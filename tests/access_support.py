"""架空データの一時 Access .mdb を作るテスト補助。"""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest

from jiin_mcp.config import Settings
from jiin_mcp.database.diagnostics import select_driver
from jiin_mcp.database.mapping_check import verify_search_mapping

DAO_BUILDER = """
import json, sys
import win32com.client
spec = json.load(sys.stdin)
try:
    engine = win32com.client.Dispatch("DAO.DBEngine.120")
except Exception:
    sys.exit(3)
# 64 = dbVersion40 (.mdb)
database = engine.CreateDatabase(spec["path"], ";LANGID=0x0411;CP=932;COUNTRY=0", 64)
for statement in spec["statements"]:
    database.Execute(statement)
database.Close()
"""

BASE_SCHEMA = [
    "CREATE TABLE [UTB001_戸主] ([台帳ID] INTEGER, [氏名] TEXT(50), [ﾌﾘｶﾞﾅ] TEXT(50), "
    "[台帳区分] INTEGER, [続柄] TEXT(20), [〒] TEXT(10), [住所1] TEXT(50), "
    "[住所2] TEXT(50), [住所3] TEXT(50), [電話] TEXT(20), [携帯] TEXT(20))",
    "CREATE TABLE [UTB002_家族] ([家族ID] INTEGER, [台帳ID] INTEGER, [氏名] TEXT(50), "
    "[ﾌﾘｶﾞﾅ] TEXT(50), [家族区分] INTEGER, [続柄] TEXT(20), [戒名] TEXT(50), "
    "[戒名ｶﾅ] TEXT(50), [命日] DATETIME, [元号ID] INTEGER, [命日年] INTEGER, "
    "[命日月] INTEGER, [命日日] INTEGER, [享年] INTEGER, [享年単位] TEXT(10), "
    "[年回案内不要] BIT)",
    "CREATE TABLE [UTB003_家族住所] ([家族ID] INTEGER, [〒] TEXT(10), [住所1] TEXT(50), "
    "[住所2] TEXT(50), [住所3] TEXT(50), [電話] TEXT(20), [携帯] TEXT(20))",
    "CREATE TABLE [MTB001_台帳区分] ([台帳区分] INTEGER, [台帳区分名] TEXT(20))",
    "CREATE TABLE [MTB021_元号] ([元号ID] INTEGER, [西暦開始年] INTEGER)",
    "INSERT INTO [MTB001_台帳区分] VALUES (1, '門信徒')",
    "INSERT INTO [MTB021_元号] VALUES (100, 1926)",
    "INSERT INTO [MTB021_元号] VALUES (200, 1989)",
    "INSERT INTO [MTB021_元号] VALUES (261, 2019)",
]


def build_mdb(path: Path, statements: list[str]) -> None:
    pytest.importorskip("win32com.client")
    completed = subprocess.run(
        [sys.executable, "-c", DAO_BUILDER],
        input=json.dumps({"path": str(path), "statements": statements}),
        text=True,
        capture_output=True,
        timeout=180,
        check=False,
    )
    if completed.returncode == 3:
        pytest.skip("DAO を利用できません。")
    assert completed.returncode == 0, completed.stderr


def make_settings(path: Path, **overrides: object) -> Settings:
    values: dict[str, object] = {
        "db_enabled": True,
        "db_path": str(path),
        "search_enabled": True,
        "member_search_enabled": True,
        "deceased_search_enabled": True,
        "memorial_search_enabled": True,
        "allow_contact_details": True,
    }
    values.update(overrides)
    settings = Settings(**values)  # type: ignore[arg-type]
    if select_driver(settings) is None:
        pytest.skip("Access ODBC ドライバーがありません。")
    return settings


def prepare_access_db(
    tmp_path_factory: pytest.TempPathFactory,
    name: str,
    statements: list[str],
    **overrides: object,
) -> Settings:
    path: Path = tmp_path_factory.mktemp(name) / f"{name}.mdb"
    settings = make_settings(path, **overrides)
    build_mdb(path, statements)
    verify_search_mapping(settings)
    return settings
