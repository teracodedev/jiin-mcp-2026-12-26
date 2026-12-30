"""検索用の日本語正規化。データベース上の原文は変更しない。"""

from __future__ import annotations

import re
import unicodedata

_SPACE_RE = re.compile(r"[\s\u3000]+")
_HYPHEN_RE = re.compile(r"[-ー−‐–—―ｰ]+")

_HALFWIDTH_KANA = {
    "｡": "。",
    "｢": "「",
    "｣": "」",
    "､": "、",
    "･": "・",
    "ｦ": "ヲ",
    "ｧ": "ァ",
    "ｨ": "ィ",
    "ｩ": "ゥ",
    "ｪ": "ェ",
    "ｫ": "ォ",
    "ｬ": "ャ",
    "ｭ": "ュ",
    "ｮ": "ョ",
    "ｯ": "ッ",
    "ｰ": "ー",
    "ｱ": "ア",
    "ｲ": "イ",
    "ｳ": "ウ",
    "ｴ": "エ",
    "ｵ": "オ",
    "ｶ": "カ",
    "ｷ": "キ",
    "ｸ": "ク",
    "ｹ": "ケ",
    "ｺ": "コ",
    "ｻ": "サ",
    "ｼ": "シ",
    "ｽ": "ス",
    "ｾ": "セ",
    "ｿ": "ソ",
    "ﾀ": "タ",
    "ﾁ": "チ",
    "ﾂ": "ツ",
    "ﾃ": "テ",
    "ﾄ": "ト",
    "ﾅ": "ナ",
    "ﾆ": "ニ",
    "ﾇ": "ヌ",
    "ﾈ": "ネ",
    "ﾉ": "ノ",
    "ﾊ": "ハ",
    "ﾋ": "ヒ",
    "ﾌ": "フ",
    "ﾍ": "ヘ",
    "ﾎ": "ホ",
    "ﾏ": "マ",
    "ﾐ": "ミ",
    "ﾑ": "ム",
    "ﾒ": "メ",
    "ﾓ": "モ",
    "ﾔ": "ヤ",
    "ﾕ": "ユ",
    "ﾖ": "ヨ",
    "ﾗ": "ラ",
    "ﾘ": "リ",
    "ﾙ": "ル",
    "ﾚ": "レ",
    "ﾛ": "ロ",
    "ﾜ": "ワ",
    "ﾝ": "ン",
}
_DAKUTEN = {
    "カ": "ガ",
    "キ": "ギ",
    "ク": "グ",
    "ケ": "ゲ",
    "コ": "ゴ",
    "サ": "ザ",
    "シ": "ジ",
    "ス": "ズ",
    "セ": "ゼ",
    "ソ": "ゾ",
    "タ": "ダ",
    "チ": "ヂ",
    "ツ": "ヅ",
    "テ": "デ",
    "ト": "ド",
    "ハ": "バ",
    "ヒ": "ビ",
    "フ": "ブ",
    "ヘ": "ベ",
    "ホ": "ボ",
    "ウ": "ヴ",
}
_HANDAKUTEN = {
    "ハ": "パ",
    "ヒ": "ピ",
    "フ": "プ",
    "ヘ": "ペ",
    "ホ": "ポ",
}
_FULLWIDTH_TO_HALFWIDTH_KANA = {
    "ア": "ｱ",
    "イ": "ｲ",
    "ウ": "ｳ",
    "エ": "ｴ",
    "オ": "ｵ",
    "カ": "ｶ",
    "キ": "ｷ",
    "ク": "ｸ",
    "ケ": "ｹ",
    "コ": "ｺ",
    "サ": "ｻ",
    "シ": "ｼ",
    "ス": "ｽ",
    "セ": "ｾ",
    "ソ": "ｿ",
    "タ": "ﾀ",
    "チ": "ﾁ",
    "ツ": "ﾂ",
    "テ": "ﾃ",
    "ト": "ﾄ",
    "ナ": "ﾅ",
    "ニ": "ﾆ",
    "ヌ": "ﾇ",
    "ネ": "ﾈ",
    "ノ": "ﾉ",
    "ハ": "ﾊ",
    "ヒ": "ﾋ",
    "フ": "ﾌ",
    "ヘ": "ﾍ",
    "ホ": "ﾎ",
    "マ": "ﾏ",
    "ミ": "ﾐ",
    "ム": "ﾑ",
    "メ": "ﾒ",
    "モ": "ﾓ",
    "ヤ": "ﾔ",
    "ユ": "ﾕ",
    "ヨ": "ﾖ",
    "ラ": "ﾗ",
    "リ": "ﾘ",
    "ル": "ﾙ",
    "レ": "ﾚ",
    "ロ": "ﾛ",
    "ワ": "ﾜ",
    "ヲ": "ｦ",
    "ン": "ﾝ",
    "ァ": "ｧ",
    "ィ": "ｨ",
    "ゥ": "ｩ",
    "ェ": "ｪ",
    "ォ": "ｫ",
    "ャ": "ｬ",
    "ュ": "ｭ",
    "ョ": "ｮ",
    "ッ": "ｯ",
    "ー": "ｰ",
    "ガ": "ｶﾞ",
    "ギ": "ｷﾞ",
    "グ": "ｸﾞ",
    "ゲ": "ｹﾞ",
    "ゴ": "ｺﾞ",
    "ザ": "ｻﾞ",
    "ジ": "ｼﾞ",
    "ズ": "ｽﾞ",
    "ゼ": "ｾﾞ",
    "ゾ": "ｿﾞ",
    "ダ": "ﾀﾞ",
    "ヂ": "ﾁﾞ",
    "ヅ": "ﾂﾞ",
    "デ": "ﾃﾞ",
    "ド": "ﾄﾞ",
    "バ": "ﾊﾞ",
    "ビ": "ﾋﾞ",
    "ブ": "ﾌﾞ",
    "ベ": "ﾍﾞ",
    "ボ": "ﾎﾞ",
    "パ": "ﾊﾟ",
    "ピ": "ﾋﾟ",
    "プ": "ﾌﾟ",
    "ペ": "ﾍﾟ",
    "ポ": "ﾎﾟ",
    "ヴ": "ｳﾞ",
}


def strip_text(value: str | None) -> str:
    if value is None:
        return ""
    return value.strip().strip("\u3000")


def collapse_spaces(value: str) -> str:
    return _SPACE_RE.sub("", value)


def nfkc(value: str) -> str:
    return unicodedata.normalize("NFKC", value)


def hiragana_to_katakana(value: str) -> str:
    chars: list[str] = []
    for char in value:
        code = ord(char)
        if 0x3041 <= code <= 0x3096:
            chars.append(chr(code + 0x60))
        else:
            chars.append(char)
    return "".join(chars)


def halfwidth_kana_to_fullwidth(value: str) -> str:
    chars: list[str] = []
    index = 0
    while index < len(value):
        current = value[index]
        nxt = value[index + 1] if index + 1 < len(value) else ""
        base = _HALFWIDTH_KANA.get(current, current)
        if nxt in {"ﾞ", "゛"} and base in _DAKUTEN:
            chars.append(_DAKUTEN[base])
            index += 2
            continue
        if nxt in {"ﾟ", "゜"} and base in _HANDAKUTEN:
            chars.append(_HANDAKUTEN[base])
            index += 2
            continue
        chars.append(base)
        index += 1
    return "".join(chars)


def fullwidth_katakana_to_halfwidth(value: str) -> str:
    return "".join(_FULLWIDTH_TO_HALFWIDTH_KANA.get(char, char) for char in value)


def normalize_digits(value: str) -> str:
    return nfkc(value)


def normalize_name_for_search(value: str, *, fold_variants: bool) -> str:
    text = strip_text(value)
    if not fold_variants:
        return text
    text = nfkc(text)
    return collapse_spaces(text)


def normalize_kana_for_search(value: str, *, fold_variants: bool) -> str:
    text = strip_text(value)
    if not fold_variants:
        return fullwidth_katakana_to_halfwidth(
            hiragana_to_katakana(halfwidth_kana_to_fullwidth(text))
        )
    text = nfkc(text)
    text = hiragana_to_katakana(text)
    text = collapse_spaces(text)
    return fullwidth_katakana_to_halfwidth(text)


def normalize_phone(value: str) -> str:
    text = normalize_digits(strip_text(value))
    return _HYPHEN_RE.sub("", text)


def normalize_postal_code(value: str) -> str:
    return normalize_phone(value)


def escape_access_like(value: str) -> str:
    """Access ODBC の LIKE で %, _, [ を文字として扱う。"""
    escaped = value.replace("[", "[[]")
    escaped = escaped.replace("%", "[%]")
    escaped = escaped.replace("_", "[_]")
    return escaped


def like_pattern(value: str, match_type: str) -> str:
    escaped = escape_access_like(value)
    if match_type == "exact":
        return escaped
    if match_type == "prefix":
        return escaped + "%"
    return "%" + escaped + "%"
