"""架空データの一時 .mdb に対して、検索SQLを実際に実行するテスト。"""

import json
import subprocess
import sys
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

import pytest

from jiin_mcp.config import Settings
from jiin_mcp.database.diagnostics import select_driver
from jiin_mcp.database.exceptions import DatabaseError, database_error
from jiin_mcp.database.mapping_check import verify_search_mapping
from jiin_mcp.database.query import fetch_all, table_columns
from jiin_mcp.errors import AppError, app_error
from jiin_mcp.services import deceased_service, member_service, memorial_service

_BUILDER = """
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

_SCHEMA = [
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
    "INSERT INTO [MTB021_元号] VALUES (261, 2019)",
    "INSERT INTO [UTB001_戸主] ([台帳ID],[氏名],[ﾌﾘｶﾞﾅ],[台帳区分],[住所1],[住所2],[電話]) "
    "VALUES (1, '山田　太郎', 'ﾔﾏﾀﾞ ﾀﾛｳ', 1, '架空県架空市', '１－２', '000-1234-5678')",
    "INSERT INTO [UTB001_戸主] ([台帳ID],[氏名],[台帳区分]) VALUES (2, '佐藤　次郎', 1)",
    "INSERT INTO [UTB002_家族] ([家族ID],[台帳ID],[氏名],[ﾌﾘｶﾞﾅ],[家族区分],[続柄]) "
    "VALUES (10, 1, '山田　一郎', 'ﾔﾏﾀﾞ ｲﾁﾛｳ', 0, '長男')",
    "INSERT INTO [UTB002_家族] ([家族ID],[台帳ID],[氏名],[ﾌﾘｶﾞﾅ],[家族区分],[戒名],"
    "[戒名ｶﾅ],[命日],[元号ID],[命日年],[命日月],[命日日]) "
    "VALUES (11, 1, '山田　花子', 'ﾔﾏﾀﾞ ﾊﾅｺ', 1, '釋尼善心', 'ｼｬｸﾆｾﾞﾝｼﾝ', "
    "#2021-05-20#, 261, 3, 5, 20)",
    "INSERT INTO [UTB002_家族] ([家族ID],[台帳ID],[家族区分],[元号ID],[命日年]) "
    "VALUES (12, 1, 1, 261, 3)",
]


@contextmanager
def _passthrough() -> Iterator[None]:
    yield


@pytest.mark.parametrize(
    "error", [database_error("CONNECTION_FAILED"), app_error("DATABASE_ERROR")]
)
def test_errors_propagate_through_context_manager(error: Exception) -> None:
    with pytest.raises(type(error)), _passthrough():
        raise error


def test_phone_without_digits_is_rejected() -> None:
    settings = Settings(search_enabled=True, member_search_enabled=True, allow_contact_details=True)
    with pytest.raises(AppError) as exc:
        member_service.search_members(settings, phone="--")
    assert exc.value.error_code == "INVALID_SEARCH_CONDITION"


@pytest.fixture(scope="module")
def access_settings(tmp_path_factory: pytest.TempPathFactory) -> Settings:
    pytest.importorskip("win32com.client")
    path: Path = tmp_path_factory.mktemp("access") / "search.mdb"
    settings = Settings(
        db_enabled=True,
        db_path=str(path),
        search_enabled=True,
        member_search_enabled=True,
        deceased_search_enabled=True,
        memorial_search_enabled=True,
        allow_contact_details=True,
    )
    if select_driver(settings) is None:
        pytest.skip("Access ODBC ドライバーがありません。")
    # DAO はプロセス終了までロックを保持することがあるため、別プロセスで作成する。
    completed = subprocess.run(
        [sys.executable, "-c", _BUILDER],
        input=json.dumps({"path": str(path), "statements": _SCHEMA}),
        text=True,
        capture_output=True,
        timeout=60,
        check=False,
    )
    if completed.returncode == 3:
        pytest.skip("DAO を利用できません。")
    assert completed.returncode == 0, completed.stderr
    verify_search_mapping(settings)
    return settings


def _member_ids(settings: Settings, **kwargs: object) -> list[str]:
    result = member_service.search_members(settings, **kwargs)  # type: ignore[arg-type]
    return [item["member_id"] for item in result["members"]]


def _deceased_ids(settings: Settings, **kwargs: object) -> list[str]:
    result = deceased_service.search_deceased(settings, **kwargs)  # type: ignore[arg-type]
    return [item["deceased_id"] for item in result["deceased"]]


@pytest.mark.parametrize("match_type", ["exact", "prefix", "partial"])
def test_name_search_ignores_spaces(access_settings: Settings, match_type: str) -> None:
    assert _member_ids(access_settings, name="山田太郎", match_type=match_type) == ["H1"]
    assert _member_ids(access_settings, name="山田 一郎", match_type=match_type) == ["F10"]
    assert _deceased_ids(access_settings, secular_name="山田花子", match_type=match_type) == ["F11"]


def test_match_types(access_settings: Settings) -> None:
    assert _member_ids(access_settings, name="山田", match_type="exact") == []
    assert _member_ids(access_settings, name="山田", match_type="prefix") == ["H1", "F10"]
    assert _member_ids(access_settings, name="太郎", match_type="prefix") == []
    assert _member_ids(access_settings, name="太郎") == ["H1"]
    assert _member_ids(access_settings, name="%") == []


def test_kana_and_dharma_search(access_settings: Settings) -> None:
    assert _member_ids(access_settings, name_kana="やまだたろう") == ["H1"]
    assert _member_ids(access_settings, name_kana="ヤマダタロウ", match_type="exact") == ["H1"]
    assert _deceased_ids(access_settings, secular_name_kana="ヤマダハナコ") == ["F11"]
    assert _deceased_ids(access_settings, dharma_name="善心") == ["F11"]
    assert _deceased_ids(access_settings, dharma_name_kana="ぜんしん") == ["F11"]


def test_contact_search(access_settings: Settings) -> None:
    both = ["H1", "F10"]
    assert _member_ids(access_settings, address="架空市1-2") == both
    assert _member_ids(access_settings, address="架空県架空市１－２", match_type="exact") == both
    assert _member_ids(access_settings, phone="00012345678") == both
    assert _member_ids(access_settings, phone="000-1234-5678", match_type="exact") == both


def test_date_search_and_details(access_settings: Settings) -> None:
    assert _deceased_ids(access_settings, death_date="2021-05-20") == ["F11"]
    assert _deceased_ids(
        access_settings, death_date_from="2021-05-01", death_date_to="2021-05-31"
    ) == ["F11"]
    assert _deceased_ids(access_settings, death_year=2021) == ["F11", "F12"]
    assert member_service.get_member(access_settings, "F10")["name"] == "山田　一郎"
    assert deceased_service.get_deceased(access_settings, "F11")["death_date"] == "2021-05-20"
    memorials = memorial_service.search_memorial_services(
        access_settings, target_year=2027, memorial_year=7
    )
    assert memorials["returned_count"] >= 1


def test_query_failure_raises_database_error(access_settings: Settings) -> None:
    with pytest.raises(DatabaseError):
        fetch_all(access_settings, "SELECT Nz([氏名],'') FROM [UTB001_戸主]")


def test_table_columns_reads_names_without_sqlcolumns(access_settings: Settings) -> None:
    columns = table_columns(access_settings, "UTB002_家族")
    assert {"家族ID", "氏名", "戒名", "命日"} <= columns
