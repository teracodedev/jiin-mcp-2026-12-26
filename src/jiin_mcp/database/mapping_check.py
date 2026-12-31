"""検索に必要なテーブルとカラムの存在確認。"""

from __future__ import annotations

from jiin_mcp.config import Settings
from jiin_mcp.database.query import table_columns
from jiin_mcp.database.schema_mapping import (
    CEMETERY_COLUMNS,
    CEMETERY_LOCATION_COLUMNS,
    CEMETERY_LOCATION_TABLE,
    CEMETERY_TABLE,
    COLUMNS,
    ERA_TABLE,
    FAMILY_ADDRESS_COLUMNS,
    FAMILY_ADDRESS_TABLE,
    FAMILY_SEARCH_COLUMNS,
    FAMILY_STATS_COLUMNS,
    FAMILY_TABLE,
    HOUSEHOLD_SEARCH_COLUMNS,
    HOUSEHOLD_STATS_COLUMNS,
    HOUSEHOLD_TABLE,
    LEDGER_CLASS_TABLE,
    TRANSACTION_CATEGORY_COLUMNS,
    TRANSACTION_CATEGORY_TABLE,
    TRANSACTION_COLUMNS,
    TRANSACTION_TABLE,
)
from jiin_mcp.errors import app_error

_CHECKED: set[str] = set()


def reset_mapping_cache() -> None:
    _CHECKED.clear()


def _verify_tables(
    settings: Settings, required: dict[str, tuple[str, ...]], cache_suffix: str
) -> None:
    cache_key = f"{settings.db_path}:{cache_suffix}"
    if cache_key in _CHECKED:
        return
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


def verify_finance_mapping(settings: Settings) -> None:
    _verify_tables(
        settings,
        {
            TRANSACTION_TABLE: TRANSACTION_COLUMNS,
            TRANSACTION_CATEGORY_TABLE: TRANSACTION_CATEGORY_COLUMNS,
            HOUSEHOLD_TABLE: (COLUMNS.household_id, COLUMNS.name),
        },
        "finance",
    )


def verify_cemetery_mapping(settings: Settings) -> None:
    _verify_tables(
        settings,
        {
            CEMETERY_TABLE: CEMETERY_COLUMNS,
            CEMETERY_LOCATION_TABLE: CEMETERY_LOCATION_COLUMNS,
            HOUSEHOLD_TABLE: (COLUMNS.household_id, COLUMNS.name),
        },
        "cemetery",
    )


def verify_statistics_mapping(settings: Settings) -> None:
    _verify_tables(
        settings,
        {
            HOUSEHOLD_TABLE: HOUSEHOLD_STATS_COLUMNS,
            FAMILY_TABLE: FAMILY_STATS_COLUMNS,
            LEDGER_CLASS_TABLE: (COLUMNS.ledger_class, COLUMNS.ledger_class_name),
        },
        "statistics",
    )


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
