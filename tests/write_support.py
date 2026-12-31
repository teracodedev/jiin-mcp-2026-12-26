"""架空データの書き込み検証用 .mdb。"""

from __future__ import annotations

from pathlib import Path

import pytest
from access_support import build_mdb, make_settings

from jiin_mcp.config import Settings

WRITE_SCHEMA = [
    "CREATE TABLE [UTB001_戸主] ([台帳ID] COUNTER PRIMARY KEY, [氏名] TEXT(22), "
    "[ﾌﾘｶﾞﾅ] TEXT(50), [台帳区分] INTEGER, [続柄] TEXT(50), [〒] TEXT(8), "
    "[住所1] TEXT(40), [住所2] TEXT(40), [住所3] TEXT(40), [電話] TEXT(14), [携帯] TEXT(14), "
    "[地区ID] INTEGER, [新規登録日] DATETIME, [ｶﾅ行] TEXT(2), [住所履歴] LONGTEXT)",
    "CREATE TABLE [UTB002_家族] ([家族ID] COUNTER PRIMARY KEY, [台帳ID] INTEGER, "
    "[行番号] INTEGER, [氏名] TEXT(22), [ﾌﾘｶﾞﾅ] TEXT(50), [家族区分] INTEGER, "
    "[続柄] TEXT(50), [戒名] TEXT(44), [戒名ｶﾅ] TEXT(60), [命日] DATETIME, "
    "[元号ID] INTEGER, [命日年] INTEGER, [命日月] INTEGER, [命日日] INTEGER, "
    "[享年] INTEGER, [享年単位] TEXT(4), [年回案内不要] BIT, [生年月日] DATETIME)",
    "CREATE TABLE [UTB003_家族住所] ([家族住所ID] COUNTER PRIMARY KEY, [家族ID] INTEGER, "
    "[〒] TEXT(8), [住所1] TEXT(40), [住所2] TEXT(40), [住所3] TEXT(40), "
    "[電話] TEXT(14), [携帯] TEXT(14))",
    "CREATE TABLE [MTB001_台帳区分] ([台帳区分] INTEGER, [台帳区分名] TEXT(20))",
    "CREATE TABLE [MTB021_元号] ([元号ID] INTEGER, [西暦開始年] INTEGER)",
    "CREATE TABLE [MTB010_入出金名] ([入出金名ID] INTEGER, [入出金名] TEXT(18), "
    "[説明] TEXT(50), [表示順] INTEGER)",
    "CREATE TABLE [MTB012_墓場所] ([墓場所ID] INTEGER, [墓場所名] TEXT(10), "
    "[説明] TEXT(50), [表示順] INTEGER)",
    "CREATE TABLE [UTB005_入出金] ([入出金ID] COUNTER PRIMARY KEY, [台帳ID] INTEGER, "
    "[行番号] INTEGER, [入出金名ID] INTEGER, [日付] DATETIME, [入出金記号] TEXT(12), "
    "[入金額] CURRENCY, [出金額] CURRENCY, [備考] TEXT(76), [会計連動FLG] INTEGER, "
    "[入金予定額] CURRENCY, [入出金計] CURRENCY, [CTLID] INTEGER, [N1] INTEGER, [N2] INTEGER)",
    "CREATE TABLE [UTB004_墓地] ([墓地ID] COUNTER PRIMARY KEY, [台帳ID] INTEGER, "
    "[墓場所ID] INTEGER, [行番号] INTEGER, [墓場所補助] TEXT(14), [墓地名称] TEXT(16), "
    "[管理費] INTEGER, [墓地備考] TEXT(80), [墓地備考補助] TEXT(255), [CTLID] INTEGER, "
    "[墓縦] REAL, [墓横] REAL, [墓面積] REAL)",
    "CREATE TABLE [MTA000_CTL] ([CTLID] INTEGER, [CTL墓地面積単位] TEXT(10))",
    "INSERT INTO [MTB001_台帳区分] VALUES (1, '門信徒')",
    "INSERT INTO [MTB021_元号] VALUES (200, 1989)",
    "INSERT INTO [MTB021_元号] VALUES (261, 2019)",
    "INSERT INTO [MTB010_入出金名] VALUES (1, '護持会費', '説明は返さない', 1)",
    "INSERT INTO [MTB010_入出金名] VALUES (2, '墓地管理費', '説明は返さない', 2)",
    "INSERT INTO [MTB012_墓場所] VALUES (1, '北', NULL, 1)",
    "INSERT INTO [MTA000_CTL] VALUES (1, NULL)",
    "INSERT INTO [UTB001_戸主] ([氏名],[ﾌﾘｶﾞﾅ],[台帳区分],[〒],[住所1],[電話],[携帯]) "
    "VALUES ('山田太郎', 'ヤマダタロウ', 1, '1000001', 'テスト住所A', '0311112222', '09011112222')",
    "INSERT INTO [UTB002_家族] ([台帳ID],[行番号],[氏名],[ﾌﾘｶﾞﾅ],[家族区分],[続柄]) "
    "VALUES (1, 1, '山田花子', 'ヤマダハナコ', 0, '妻')",
    "INSERT INTO [UTB002_家族] ([台帳ID],[行番号],[氏名],[家族区分],[命日],[享年],[戒名]) "
    "VALUES (1, 2, '山田先代', 1, #2016-08-01#, 80, '釋テスト')",
    "INSERT INTO [UTB004_墓地] ([台帳ID],[墓場所ID],[行番号],[墓地名称],[管理費]) "
    "VALUES (1, 1, 1, '架空区画', 3000)",
]


def write_settings(tmp_path: Path, **overrides: object) -> Settings:
    read_path = tmp_path / "read-copy.mdb"
    test_path = tmp_path / "write-test.mdb"
    store = tmp_path / "store"
    backup = tmp_path / "backup"
    audit = tmp_path / "audit"
    store.mkdir()
    backup.mkdir()
    audit.mkdir()
    build_mdb(test_path, WRITE_SCHEMA)
    read_path.write_bytes(test_path.read_bytes())
    values: dict[str, object] = {
        "db_enabled": True,
        "db_path": str(read_path),
        "search_enabled": True,
        "member_search_enabled": True,
        "allow_contact_details": True,
        "write_enabled": True,
        "write_mode": "test",
        "test_db_path": str(test_path),
        "write_store_directory": str(store),
        "backup_directory": str(backup),
        "audit_directory": str(audit),
        "backup_enabled": True,
        "audit_enabled": True,
        "household_create_enabled": True,
        "household_update_enabled": True,
        "family_create_enabled": True,
        "family_update_enabled": True,
        "member_create_enabled": True,
        "member_update_enabled": True,
        "deceased_create_enabled": True,
        "deceased_update_enabled": True,
        "payment_create_enabled": True,
        "payment_correction_enabled": True,
        "cemetery_create_enabled": True,
        "cemetery_update_enabled": True,
        "finance_enabled": True,
        "cemetery_enabled": True,
    }
    values.update(overrides)
    settings = Settings(**values)  # type: ignore[arg-type]
    make_settings(test_path)
    return settings


def skip_without_access() -> None:
    pytest.importorskip("win32com.client")
    pytest.importorskip("pyodbc")
