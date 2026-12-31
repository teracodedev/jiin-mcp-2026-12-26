"""リポジトリ共通処理。"""

from __future__ import annotations

from typing import Any

from jiin_mcp.config import Settings
from jiin_mcp.database.query import fetch_all, ident
from jiin_mcp.database.schema_mapping import (
    COLUMNS,
    ERA_TABLE,
    FAMILY_ADDRESS_TABLE,
    LEDGER_CLASS_TABLE,
)
from jiin_mcp.utils.dates import reconstruct_death_date
from jiin_mcp.utils.normalization import (
    collapse_spaces,
    like_pattern,
    normalize_kana_for_search,
    normalize_name_for_search,
)


def load_era_starts(settings: Settings) -> dict[int, int]:
    sql = (
        f"SELECT {ident(COLUMNS.era_master_id)}, {ident(COLUMNS.era_start_year)} "
        f"FROM {ident(ERA_TABLE)}"
    )
    mapping: dict[int, int] = {}
    for row in fetch_all(settings, sql):
        era_id = row.get(COLUMNS.era_master_id)
        start = row.get(COLUMNS.era_start_year)
        if era_id is None or start is None:
            continue
        mapping[int(era_id)] = int(start)
    return mapping


def load_ledger_labels(settings: Settings) -> dict[int, str]:
    sql = (
        f"SELECT {ident(COLUMNS.ledger_class)}, {ident(COLUMNS.ledger_class_name)} "
        f"FROM {ident(LEDGER_CLASS_TABLE)}"
    )
    labels: dict[int, str] = {}
    for row in fetch_all(settings, sql):
        key = row.get(COLUMNS.ledger_class)
        name = row.get(COLUMNS.ledger_class_name)
        if key is None or not name:
            continue
        labels[int(key)] = str(name)
    return labels


_SPACE_TOKENS = ("' '", "'　'", "Chr(9)", "Chr(10)", "Chr(13)")
_HYPHEN_TOKENS = tuple(f"'{token}'" for token in "-ー−‐–—―ｰ")


def _non_null(column_sql: str) -> str:
    """NULL を空文字にする。Nz は Access ODBC では使えない。"""
    return f"({column_sql} & '')"


def _remove_tokens(expr: str, tokens: tuple[str, ...]) -> str:
    for token in tokens:
        expr = f"Replace({expr},{token},'')"
    return expr


def _compare(expr: str, match_type: str) -> str:
    return f"{expr} = ?" if match_type == "exact" else f"{expr} LIKE ?"


def text_clause(column_sql: str, match_type: str) -> str:
    """姓名間の空白は登録上の区切りなので、完全一致でも無視する。"""
    return _compare(_remove_tokens(_non_null(column_sql), _SPACE_TOKENS), match_type)


def bind_text(value: str, match_type: str, *, kana: bool, fold: bool) -> str:
    normalized = collapse_spaces(
        normalize_kana_for_search(value, fold_variants=fold)
        if kana
        else normalize_name_for_search(value, fold_variants=fold)
    )
    if match_type == "exact":
        return normalized
    return like_pattern(normalized, match_type)


def phone_clause(column_sql: str, match_type: str = "partial") -> str:
    expr = _remove_tokens(_non_null(column_sql), (*_HYPHEN_TOKENS, *_SPACE_TOKENS))
    return _compare(expr, match_type)


def address_clause(alias: str, match_type: str = "partial") -> str:
    parts = [
        _non_null(f"{alias}.{ident(column)}")
        for column in (COLUMNS.address1, COLUMNS.address2, COLUMNS.address3)
    ]
    joined = "(" + " & ".join(parts) + ")"
    return _compare(_remove_tokens(joined, _SPACE_TOKENS), match_type)


def postal_clause(alias: str, match_type: str = "partial") -> str:
    expr = _remove_tokens(
        _non_null(f"{alias}.{ident(COLUMNS.postal_code)}"),
        (*_HYPHEN_TOKENS, *_SPACE_TOKENS),
    )
    return _compare(expr, match_type)


def address_or_postal_clause(alias: str, match_type: str = "partial") -> str:
    return f"({address_clause(alias, match_type)} OR {postal_clause(alias, match_type)})"


def nonempty_clause(column_sql: str) -> str:
    return f"({_non_null(column_sql)} <> '')"


def family_has_address_sql() -> str:
    fields = (
        COLUMNS.postal_code,
        COLUMNS.address1,
        COLUMNS.address2,
        COLUMNS.address3,
    )
    nonempty = " OR ".join(nonempty_clause(f"fa.{ident(column)}") for column in fields)
    return (
        f"EXISTS (SELECT 1 FROM {ident(FAMILY_ADDRESS_TABLE)} AS fa "
        f"WHERE fa.{ident(COLUMNS.family_id)} = f.{ident(COLUMNS.family_id)} AND ({nonempty}))"
    )


def family_has_phone_sql() -> str:
    nonempty = " OR ".join(
        nonempty_clause(f"fa.{ident(column)}") for column in (COLUMNS.phone, COLUMNS.mobile)
    )
    return (
        f"EXISTS (SELECT 1 FROM {ident(FAMILY_ADDRESS_TABLE)} AS fa "
        f"WHERE fa.{ident(COLUMNS.family_id)} = f.{ident(COLUMNS.family_id)} AND ({nonempty}))"
    )


def family_address_match_sql(match_type: str) -> str:
    return (
        f"EXISTS (SELECT 1 FROM {ident(FAMILY_ADDRESS_TABLE)} AS fa "
        f"WHERE fa.{ident(COLUMNS.family_id)} = f.{ident(COLUMNS.family_id)} "
        f"AND {address_or_postal_clause('fa', match_type)})"
    )


def family_phone_match_sql(match_type: str) -> str:
    phone_sql = (
        f"({phone_clause('fa.' + ident(COLUMNS.phone), match_type)} OR "
        f"{phone_clause('fa.' + ident(COLUMNS.mobile), match_type)})"
    )
    return (
        f"EXISTS (SELECT 1 FROM {ident(FAMILY_ADDRESS_TABLE)} AS fa "
        f"WHERE fa.{ident(COLUMNS.family_id)} = f.{ident(COLUMNS.family_id)} AND {phone_sql})"
    )


def death_info(row: dict[str, Any], era_starts: dict[int, int]) -> dict[str, Any]:
    era_id = row.get(COLUMNS.era_id)
    start = era_starts.get(int(era_id)) if era_id is not None else None
    death, year, incomplete = reconstruct_death_date(
        row.get(COLUMNS.death_date),
        start,
        _as_int(row.get(COLUMNS.death_year_era)),
        _as_int(row.get(COLUMNS.death_month)),
        _as_int(row.get(COLUMNS.death_day)),
    )
    return {
        "death_date": death.isoformat() if death else None,
        "death_year": year,
        "death_month": death.month if death else _as_int(row.get(COLUMNS.death_month)),
        "death_day": death.day if death else _as_int(row.get(COLUMNS.death_day)),
        "death_date_incomplete": incomplete or death is None,
    }


def _as_int(value: object) -> int | None:
    if value is None or value == "":
        return None
    try:
        return int(value)
    except TypeError, ValueError:
        return None


def as_text(value: object) -> str | None:
    if value is None:
        return None
    text = str(value).strip()
    return text or None
