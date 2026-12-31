"""Accessデータベースの読み取り専用MCPツール。"""

from __future__ import annotations

import logging
from collections.abc import Callable
from typing import Annotated, Any, TypedDict

from fastmcp import FastMCP
from mcp_types import ToolAnnotations
from pydantic import Field

from jiin_mcp.config import ConfigError, Settings
from jiin_mcp.database.connection import check_connection
from jiin_mcp.database.diagnostics import diagnose_environment
from jiin_mcp.database.exceptions import DatabaseError, database_error
from jiin_mcp.database.metadata import DEFAULT_LIMIT, MAX_LIMIT, get_overview
from jiin_mcp.database.metadata import describe_table as describe_table_metadata
from jiin_mcp.database.metadata import get_indexes as get_indexes_metadata
from jiin_mcp.database.metadata import get_primary_keys as get_primary_keys_metadata
from jiin_mcp.database.metadata import get_relationships as get_relationships_metadata
from jiin_mcp.database.metadata import get_table_count as get_table_count_metadata
from jiin_mcp.database.metadata import list_tables as list_tables_metadata

logger = logging.getLogger("jiin_mcp.tools")

_READ_ONLY = ToolAnnotations(read_only_hint=True, idempotent_hint=True, open_world_hint=False)

LimitArg = Annotated[
    int | None,
    Field(
        description=f"取得件数の上限。既定は{DEFAULT_LIMIT}、最大は{MAX_LIMIT}。",
        ge=1,
        le=MAX_LIMIT,
    ),
]
OffsetArg = Annotated[
    int | None,
    Field(description="取得開始位置。0から始まります。", ge=0),
]
NameFilterArg = Annotated[
    str | None,
    Field(description="テーブル名の部分一致検索。省略時は絞り込みません。", max_length=100),
]
TableNameArg = Annotated[
    str,
    Field(
        description="対象テーブル名。一覧で確認した名前を指定してください。",
        min_length=1,
        max_length=64,
    ),
]
OptionalTableNameArg = Annotated[
    str | None,
    Field(
        description="指定した場合、そのテーブルに関係するリレーションのみ返します。", max_length=64
    ),
]


class ToolErrorResult(TypedDict):
    status: str
    error_code: str
    message: str


def _settings() -> Settings:
    try:
        return Settings.from_env()
    except ConfigError:
        raise database_error("INTERNAL_ERROR", "データベース設定が不正です。") from None


def _ok(data: dict[str, Any] | None = None, **extra: Any) -> dict[str, Any]:
    payload: dict[str, Any] = {"status": "ok"}
    if data is not None:
        payload["data"] = data
    payload.update(extra)
    return payload


def _error(exc: DatabaseError) -> ToolErrorResult:
    logger.warning("データベースツール失敗 error_code=%s", exc.error_code)
    return {"status": "error", "error_code": exc.error_code, "message": exc.message}


def _run(handler: Callable[[], dict[str, Any]]) -> dict[str, Any]:
    try:
        return handler()
    except DatabaseError as exc:
        return _error(exc)
    except Exception as exc:
        logger.error("データベースツール内部エラー error=%s", type(exc).__name__)
        err = database_error("INTERNAL_ERROR")
        return _error(err)


def check_access_environment() -> dict[str, Any]:
    """Accessデータベースに接続するための実行環境を確認します。

    Pythonのビット数、pyodbc、利用可能なAccess ODBCドライバー、.mdbへの対応状況を返します。
    環境変数、ユーザー名、Access以外のODBCドライバー情報は返しません。
    """

    def handler() -> dict[str, Any]:
        settings = _settings()
        diagnosis = diagnose_environment(settings)
        return _ok(
            {
                "python_version": diagnosis["python_version"],
                "python_bits": diagnosis["python_bits"],
                "pyodbc_version": diagnosis["pyodbc_version"],
                "available_access_drivers": diagnosis["available_access_drivers"],
                "selected_driver": diagnosis["selected_driver"],
                "required_driver_present": diagnosis["required_driver_present"],
                "mdb_supported": diagnosis["mdb_supported"],
                "ready": diagnosis["ready"],
                "issues": diagnosis["issues"],
            }
        )

    return _run(handler)


def check_database_connection() -> dict[str, Any]:
    """Accessデータベースとの読み取り専用の検索接続を確認します。

    ここで返す read_only は検索接続の状態です。
    登録・更新の可否は get_write_capabilities で確認します。
    読み取り専用であることを確認できない場合は、確認済みとして返しません。
    フルパス、接続文字列、パスワードは返しません。
    """

    def handler() -> dict[str, Any]:
        result = check_connection(_settings())
        return {
            "status": "ok",
            "connected": result["connected"],
            "database_type": result["database_type"],
            "file_format": result["file_format"],
            "read_only": result["read_only"],
            "driver": result["driver"],
        }

    return _run(handler)


def get_database_overview() -> dict[str, Any]:
    """データベース全体の概要を取得します。実際のレコード内容は取得しません。

    取得できない項目はゼロではなく null または未対応として返します。
    """

    def handler() -> dict[str, Any]:
        return _ok(get_overview(_settings()))

    return _run(handler)


def list_tables(
    name_filter: NameFilterArg = None,
    limit: LimitArg = None,
    offset: OffsetArg = None,
) -> dict[str, Any]:
    """データベース内のテーブル一覧を取得します。

    システムテーブルと一時テーブルは除外します。リンクテーブルの接続先は返しません。
    """

    def handler() -> dict[str, Any]:
        return _ok(list_tables_metadata(_settings(), name_filter, limit, offset))

    return _run(handler)


def describe_table(table_name: TableNameArg) -> dict[str, Any]:
    """指定したテーブルの構造を取得します。格納データのサンプルは返しません。

    リンクテーブルや保存クエリなど、安全にメタデータを取得できない対象は除外します。
    """

    def handler() -> dict[str, Any]:
        return _ok(describe_table_metadata(_settings(), table_name))

    return _run(handler)


def get_primary_keys(table_name: TableNameArg) -> dict[str, Any]:
    """指定したテーブルの主キー情報を取得します。

    主キーが存在しない場合と、主キー情報の取得に対応していない場合を区別します。
    """

    def handler() -> dict[str, Any]:
        return _ok(get_primary_keys_metadata(_settings(), table_name))

    return _run(handler)


def get_indexes(table_name: TableNameArg) -> dict[str, Any]:
    """指定したテーブルのインデックス情報を取得します。インデックスの変更は行いません。"""

    def handler() -> dict[str, Any]:
        return _ok(get_indexes_metadata(_settings(), table_name))

    return _run(handler)


def get_relationships(
    table_name: OptionalTableNameArg = None,
    limit: LimitArg = None,
    offset: OffsetArg = None,
) -> dict[str, Any]:
    """データベース内のテーブル間リレーションを取得します。

    確認できたリレーションのみを返し、カラム名からの推測は行いません。
    """

    def handler() -> dict[str, Any]:
        return _ok(get_relationships_metadata(_settings(), table_name, limit, offset))

    return _run(handler)


def get_table_count(table_name: TableNameArg) -> dict[str, Any]:
    """指定したテーブルのレコード件数だけを取得します。

    JIIN_DB_ALLOW_COUNTS=true の場合にのみ利用できます。実際のレコード内容は取得しません。
    """

    def handler() -> dict[str, Any]:
        return _ok(get_table_count_metadata(_settings(), table_name))

    return _run(handler)


def register(mcp: FastMCP) -> None:
    mcp.tool(check_access_environment, title="Access接続環境の確認", annotations=_READ_ONLY)
    mcp.tool(check_database_connection, title="データベース接続確認", annotations=_READ_ONLY)
    mcp.tool(get_database_overview, title="データベース概要の取得", annotations=_READ_ONLY)
    mcp.tool(list_tables, title="テーブル一覧の取得", annotations=_READ_ONLY)
    mcp.tool(describe_table, title="テーブル構造の取得", annotations=_READ_ONLY)
    mcp.tool(get_primary_keys, title="主キー情報の取得", annotations=_READ_ONLY)
    mcp.tool(get_indexes, title="インデックス情報の取得", annotations=_READ_ONLY)
    mcp.tool(get_relationships, title="リレーション情報の取得", annotations=_READ_ONLY)
    mcp.tool(get_table_count, title="レコード件数の取得", annotations=_READ_ONLY)
