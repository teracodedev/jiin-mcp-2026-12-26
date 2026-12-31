"""保存用文字列の検証。検索用正規化は適用しない。"""

from __future__ import annotations

from jiin_mcp.errors import app_error


def preserve_text(value: str | None) -> str | None:
    if value is None:
        return None
    return value


def validate_text(
    value: str | None,
    *,
    field_label: str,
    max_length: int,
    required: bool = False,
    allow_empty: bool = True,
) -> str | None:
    if value is None:
        if required:
            raise app_error("REQUIRED_FIELD_MISSING", f"{field_label}は必須です。")
        return None
    if not isinstance(value, str):
        raise app_error("INVALID_INPUT", f"{field_label}の形式が不正です。")
    if value == "":
        if required or not allow_empty:
            raise app_error("REQUIRED_FIELD_MISSING", f"{field_label}を空にすることはできません。")
        return ""
    if len(value) > max_length:
        raise app_error("FIELD_TOO_LONG", f"{field_label}が最大文字数を超えています。")
    try:
        value.encode("utf-16-le")
    except UnicodeEncodeError:
        raise app_error("UNSUPPORTED_CHARACTER") from None
    if "\x00" in value:
        raise app_error("UNSUPPORTED_CHARACTER")
    return value


def texts_equal(left: object, right: object) -> bool:
    if left is None and right is None:
        return True
    if left is None or right is None:
        return False
    return str(left) == str(right)
