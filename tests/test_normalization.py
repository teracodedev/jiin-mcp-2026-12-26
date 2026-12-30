"""日本語検索の正規化テスト。架空の文字列だけを使う。"""

from jiin_mcp.utils.normalization import (
    collapse_spaces,
    escape_access_like,
    like_pattern,
    normalize_kana_for_search,
    normalize_name_for_search,
    normalize_phone,
    normalize_postal_code,
)


def test_spaces_are_folded_for_partial_search() -> None:
    assert normalize_name_for_search("山田　太郎", fold_variants=True) == "山田太郎"
    assert normalize_name_for_search("山田 太郎", fold_variants=True) == "山田太郎"
    assert collapse_spaces("山田　 太郎") == "山田太郎"


def test_exact_keeps_original_spacing() -> None:
    assert normalize_name_for_search("山田　太郎", fold_variants=False) == "山田　太郎"


def test_kana_variants_become_halfwidth() -> None:
    assert normalize_kana_for_search("やまだ", fold_variants=True) == "ﾔﾏﾀﾞ"
    assert normalize_kana_for_search("ヤマダ", fold_variants=True) == "ﾔﾏﾀﾞ"
    assert normalize_kana_for_search("ﾔﾏﾀﾞ", fold_variants=True) == "ﾔﾏﾀﾞ"


def test_digits_and_phone_hyphen() -> None:
    assert normalize_phone("０８２－１２３－４５６７") == "0821234567"
    assert normalize_phone("082-123-4567") == "0821234567"
    assert normalize_postal_code("730-0000") == "7300000"


def test_old_and_variant_characters_are_not_unified() -> None:
    assert normalize_name_for_search("高橋", fold_variants=True) != normalize_name_for_search(
        "髙橋", fold_variants=True
    )
    assert normalize_name_for_search("渡辺", fold_variants=True) != normalize_name_for_search(
        "渡邊", fold_variants=True
    )


def test_like_wildcards_are_escaped() -> None:
    assert escape_access_like("100%") == "100[%]"
    assert escape_access_like("a_b") == "a[_]b"
    assert like_pattern("山田", "partial") == "%山田%"
    assert like_pattern("山%", "prefix") == "山[%]%"
