"""検索条件の検証。上限は環境変数側で固定する。"""

from __future__ import annotations

from jiin_mcp.config import Settings
from jiin_mcp.errors import app_error
from jiin_mcp.utils.dates import parse_iso_date, parse_year
from jiin_mcp.utils.normalization import strip_text

MATCH_TYPES = ("exact", "prefix", "partial")
MAX_TEXT = 100


def require_search_enabled(settings: Settings) -> None:
    if not settings.search_enabled:
        raise app_error("SEARCH_DISABLED")


def require_member_search(settings: Settings) -> None:
    require_search_enabled(settings)
    if not settings.member_search_enabled:
        raise app_error("MEMBER_SEARCH_DISABLED")


def require_deceased_search(settings: Settings) -> None:
    require_search_enabled(settings)
    if not settings.deceased_search_enabled:
        raise app_error("DECEASED_SEARCH_DISABLED")


def require_memorial_search(settings: Settings) -> None:
    require_search_enabled(settings)
    if not settings.memorial_search_enabled:
        raise app_error("MEMORIAL_SEARCH_DISABLED")
    if not settings.deceased_search_enabled:
        raise app_error("DECEASED_SEARCH_DISABLED")


def normalize_limit(settings: Settings, limit: int | None) -> int:
    if limit is None:
        return settings.search_default_limit
    if not isinstance(limit, int) or isinstance(limit, bool) or limit < 1:
        raise app_error("INVALID_LIMIT")
    if limit > settings.search_max_limit:
        raise app_error("INVALID_LIMIT", "取得件数が上限を超えています。")
    return limit


def normalize_offset(settings: Settings, offset: int | None) -> int:
    if offset is None:
        return 0
    if not isinstance(offset, int) or isinstance(offset, bool) or offset < 0:
        raise app_error("INVALID_SEARCH_CONDITION", "offset が不正です。")
    if offset > settings.search_max_offset:
        raise app_error("INVALID_SEARCH_CONDITION", "取得開始位置が上限を超えています。")
    return offset


def normalize_match_type(match_type: str | None) -> str:
    value = (match_type or "partial").strip().lower()
    aliases = {
        "exact": "exact",
        "完全一致": "exact",
        "prefix": "prefix",
        "前方一致": "prefix",
        "partial": "partial",
        "部分一致": "partial",
    }
    if value not in aliases:
        raise app_error("INVALID_SEARCH_CONDITION", "match_type が不正です。")
    return aliases[value]


def optional_text(value: str | None, field: str) -> str | None:
    if value is None:
        return None
    text = strip_text(value)
    if not text:
        return None
    if len(text) > MAX_TEXT:
        raise app_error("INVALID_SEARCH_CONDITION", f"{field} が長すぎます。")
    return text


def optional_int_id(value: str | int | None, field: str) -> int | None:
    if value is None or value == "":
        return None
    if isinstance(value, bool):
        raise app_error("INVALID_SEARCH_CONDITION", f"{field} が不正です。")
    try:
        number = int(str(value).strip())
    except ValueError:
        raise app_error("INVALID_SEARCH_CONDITION", f"{field} が不正です。") from None
    if number < 1:
        raise app_error("INVALID_SEARCH_CONDITION", f"{field} が不正です。")
    return number


def optional_date(value: str | None) -> object:
    if value is None or not str(value).strip():
        return None
    return parse_iso_date(str(value))


def optional_year(value: int | None) -> int | None:
    if value is None:
        return None
    return parse_year(value)


def optional_month(value: int | None) -> int | None:
    if value is None:
        return None
    if not isinstance(value, int) or isinstance(value, bool) or not 1 <= value <= 12:
        raise app_error("INVALID_DATE", "月の指定が不正です。")
    return value


def optional_day(value: int | None) -> int | None:
    if value is None:
        return None
    if not isinstance(value, int) or isinstance(value, bool) or not 1 <= value <= 31:
        raise app_error("INVALID_DATE", "日の指定が不正です。")
    return value


def require_finance(settings: Settings) -> None:
    if not settings.finance_enabled:
        raise app_error("FINANCE_DISABLED")


def require_transaction_details(settings: Settings) -> None:
    require_finance(settings)
    if not settings.transaction_details_enabled:
        raise app_error("TRANSACTION_DETAILS_DISABLED")


def require_membership_fees(settings: Settings) -> None:
    if not settings.membership_fees_enabled:
        raise app_error("MEMBERSHIP_FEES_DISABLED")


def require_cemetery(settings: Settings) -> None:
    if not settings.cemetery_enabled:
        raise app_error("CEMETERY_DISABLED")


def require_cemetery_fees(settings: Settings) -> None:
    if not settings.cemetery_fees_enabled:
        raise app_error("CEMETERY_FEES_DISABLED")


def require_statistics(settings: Settings) -> None:
    if not settings.statistics_enabled:
        raise app_error("STATISTICS_DISABLED")


def require_financial_statistics(settings: Settings) -> None:
    require_statistics(settings)
    require_finance(settings)


def require_individual_payment(settings: Settings) -> None:
    if not settings.individual_payment_status_enabled:
        raise app_error("PAYMENT_DETAILS_DISABLED")


def require_unpaid_details(settings: Settings) -> None:
    if not settings.unpaid_details_enabled:
        raise app_error("UNPAID_DETAILS_DISABLED")


def require_membership_categories(settings: Settings) -> tuple[int, ...]:
    if not settings.membership_fee_category_ids:
        raise app_error("FEE_CATEGORY_NOT_CONFIGURED", "護持会費の費目が設定されていません。")
    return settings.membership_fee_category_ids


def require_cemetery_fee_categories(settings: Settings) -> tuple[int, ...]:
    if not settings.cemetery_fee_category_ids:
        raise app_error("FEE_CATEGORY_NOT_CONFIGURED", "墓地管理費の費目が設定されていません。")
    return settings.cemetery_fee_category_ids


def parse_cursor_id(cursor: str | None) -> int | None:
    text = optional_text(cursor, "cursor")
    if text is None:
        return None
    try:
        number = int(text)
    except ValueError:
        raise app_error("INVALID_SEARCH_CONDITION", "cursor が不正です。") from None
    if number < 1:
        raise app_error("INVALID_SEARCH_CONDITION", "cursor が不正です。")
    return number


def require_contact_permission(settings: Settings, requested: bool) -> bool:
    if not requested:
        return False
    if not settings.allow_contact_details:
        raise app_error("CONTACT_ACCESS_DENIED")
    return True
