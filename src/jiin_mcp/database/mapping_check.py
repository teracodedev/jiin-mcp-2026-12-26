"""検索に必要なテーブルとカラムの存在確認。"""

from __future__ import annotations

from jiin_mcp.config import Settings
from jiin_mcp.database.query import table_columns
from jiin_mcp.database.schema_mapping import (
    COLUMNS,
    ERA_TABLE,
    FAMILY_ADDRESS_COLUMNS,
    FAMILY_ADDRESS_TABLE,
    FAMILY_SEARCH_COLUMNS,
    FAMILY_TABLE,
    HOUSEHOLD_SEARCH_COLUMNS,
    HOUSEHOLD_TABLE,
    LEDGER_CLASS_TABLE,
)
from jiin_mcp.errors import app_error

_CHECKED: set[str] = set()


def reset_mapping_cache() -> None:
    _CHECKED.clear()


def verify_search_mapping(settings: Settings) -> None:
    cache_key = settings.db_path
    if cache_key in _CHECKED:
        return
    required = {
        HOUSEHOLD_TABLE: HOUSEHOLD_SEARCH_COLUMNS,
        FAMILY_TABLE: FAMILY_SEARCH_COLUMNS,
        FAMILY_ADDRESS_TABLE: FAMILY_ADDRESS_COLUMNS,
        LEDGER_CLASS_TABLE: (COLUMNS.ledger_class, COLUMNS.ledger_class_name),
        ERA_TABLE: (COLUMNS.era_master_id, COLUMNS.era_start_year),
    }
    try:
        for table, columns in required.items():
            existing = table_columns(settings, table)
            missing = [column for column in columns if column not in existing]
            if missing:
                raise app_error("SCHEMA_MAPPING_ERROR")
    except Exception as exc:
        from jiin_mcp.database.exceptions import DatabaseError
        from jiin_mcp.errors import AppError, from_database_error

        if isinstance(exc, AppError):
            raise
        if isinstance(exc, DatabaseError):
            raise from_database_error(exc) from None
        raise app_error("SCHEMA_MAPPING_ERROR") from None
    _CHECKED.add(cache_key)
