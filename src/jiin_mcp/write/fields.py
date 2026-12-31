"""更新可能な項目の許可リスト。主キーや未確認カラムは含めない。"""

from __future__ import annotations

HOUSEHOLD_UPDATE_FIELDS: dict[str, tuple[str, str, int]] = {
    "name": ("氏名", "氏名", 22),
    "name_kana": ("ﾌﾘｶﾞﾅ", "フリガナ", 50),
    "postal_code": ("〒", "郵便番号", 8),
    "address1": ("住所1", "住所1", 40),
    "address2": ("住所2", "住所2", 40),
    "address3": ("住所3", "住所3", 40),
    "phone": ("電話", "電話番号", 14),
    "mobile": ("携帯", "携帯電話番号", 14),
}

FAMILY_UPDATE_FIELDS: dict[str, tuple[str, str, int]] = {
    "name": ("氏名", "氏名", 22),
    "name_kana": ("ﾌﾘｶﾞﾅ", "フリガナ", 50),
    "relationship": ("続柄", "続柄", 50),
    "birth_date": ("生年月日", "生年月日", 10),
}

FAMILY_ADDRESS_FIELDS: dict[str, tuple[str, str, int]] = {
    "postal_code": ("〒", "個別郵便番号", 8),
    "address1": ("住所1", "個別住所1", 40),
    "address2": ("住所2", "個別住所2", 40),
    "address3": ("住所3", "個別住所3", 40),
    "phone": ("電話", "個別電話番号", 14),
    "mobile": ("携帯", "個別携帯電話番号", 14),
}

DECEASED_UPDATE_FIELDS: dict[str, tuple[str, str, int]] = {
    "secular_name": ("氏名", "俗名", 22),
    "secular_name_kana": ("ﾌﾘｶﾞﾅ", "俗名のフリガナ", 50),
    "dharma_name": ("戒名", "法名", 44),
    "dharma_name_kana": ("戒名ｶﾅ", "法名のフリガナ", 60),
    "death_date": ("命日", "命日", 10),
    "age_at_death": ("享年", "享年", 3),
    "relationship": ("続柄", "続柄", 50),
}

CEMETERY_UPDATE_FIELDS: dict[str, tuple[str, str, int]] = {
    "plot_name": ("墓地名称", "墓地名称", 16),
    "location_aux": ("墓場所補助", "墓場所補助", 14),
    "fee": ("管理費", "管理費", 10),
    "height": ("墓縦", "墓縦", 20),
    "width": ("墓横", "墓横", 20),
    "area": ("墓面積", "墓面積", 20),
}

HOUSEHOLD_REQUIRED_ON_CREATE = ("name",)
FAMILY_REQUIRED_ON_CREATE = ("household_id", "name")
