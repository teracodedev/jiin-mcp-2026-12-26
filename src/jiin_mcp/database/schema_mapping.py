"""寺院管理データベースの固定マッピング。MCP引数からテーブル名は受け取らない。"""

from dataclasses import dataclass

HOUSEHOLD_TABLE = "UTB001_戸主"
FAMILY_TABLE = "UTB002_家族"
FAMILY_ADDRESS_TABLE = "UTB003_家族住所"
CEMETERY_TABLE = "UTB004_墓地"
TRANSACTION_TABLE = "UTB005_入出金"
LEDGER_CLASS_TABLE = "MTB001_台帳区分"
FAMILY_CLASS_TABLE = "MTB002_家族区分"
REGION_TABLE = "MTB003_地域"
DISTRICT_TABLE = "MTB004_地区"
TRANSACTION_CATEGORY_TABLE = "MTB010_入出金名"
CEMETERY_LOCATION_TABLE = "MTB012_墓場所"
ERA_TABLE = "MTB021_元号"
MEMORIAL_MASTER_TABLE = "MTC001_回忌"
CONTROL_TABLE = "MTA000_CTL"

FAMILY_CLASS_LIVING = 0
FAMILY_CLASS_DECEASED = 1

HOUSEHOLDER_ID_PREFIX = "H"
FAMILY_ID_PREFIX = "F"

LEDGER_STATUS_LABELS = {
    1: "門信徒",
    2: "その他",
    3: "離檀門徒",
    4: "臨時",
}


@dataclass(frozen=True)
class ColumnMap:
    household_id: str = "台帳ID"
    family_id: str = "家族ID"
    name: str = "氏名"
    name_kana: str = "ﾌﾘｶﾞﾅ"
    postal_code: str = "〒"
    address1: str = "住所1"
    address2: str = "住所2"
    address3: str = "住所3"
    phone: str = "電話"
    mobile: str = "携帯"
    relationship: str = "続柄"
    ledger_class: str = "台帳区分"
    family_class: str = "家族区分"
    dharma_name: str = "戒名"
    dharma_name_kana: str = "戒名ｶﾅ"
    death_date: str = "命日"
    era_id: str = "元号ID"
    death_year_era: str = "命日年"
    death_month: str = "命日月"
    death_day: str = "命日日"
    age_at_death: str = "享年"
    age_at_death_unit: str = "享年単位"
    memorial_notice_skip: str = "年回案内不要"
    household_memorial_flag: str = "年回要否"
    era_master_id: str = "元号ID"
    era_start_year: str = "西暦開始年"
    ledger_class_name: str = "台帳区分名"
    district_id: str = "地区ID"
    region_id: str = "地域ID"
    district_name: str = "地区名"
    region_name: str = "地域名"
    registered_on: str = "新規登録日"
    birth_date: str = "生年月日"
    cemetery_id: str = "墓地ID"
    cemetery_location_id: str = "墓場所ID"
    cemetery_location_name: str = "墓場所名"
    cemetery_location_aux: str = "墓場所補助"
    cemetery_plot_name: str = "墓地名称"
    cemetery_fee: str = "管理費"
    cemetery_row: str = "行番号"
    cemetery_height: str = "墓縦"
    cemetery_width: str = "墓横"
    cemetery_area: str = "墓面積"
    cemetery_area_unit: str = "CTL墓地面積単位"
    transaction_id: str = "入出金ID"
    transaction_category_id: str = "入出金名ID"
    transaction_date: str = "日付"
    transaction_symbol: str = "入出金記号"
    income_amount: str = "入金額"
    expense_amount: str = "出金額"
    planned_amount: str = "入金予定額"
    transaction_total: str = "入出金計"
    category_name: str = "入出金名"
    display_order: str = "表示順"
    line_number: str = "行番号"


COLUMNS = ColumnMap()

REQUIRED_TABLES = (
    HOUSEHOLD_TABLE,
    FAMILY_TABLE,
    FAMILY_ADDRESS_TABLE,
    LEDGER_CLASS_TABLE,
    ERA_TABLE,
)

HOUSEHOLD_SEARCH_COLUMNS = (
    COLUMNS.household_id,
    COLUMNS.name,
    COLUMNS.name_kana,
    COLUMNS.ledger_class,
    COLUMNS.relationship,
    COLUMNS.postal_code,
    COLUMNS.address1,
    COLUMNS.address2,
    COLUMNS.address3,
    COLUMNS.phone,
    COLUMNS.mobile,
)

FAMILY_SEARCH_COLUMNS = (
    COLUMNS.family_id,
    COLUMNS.household_id,
    COLUMNS.name,
    COLUMNS.name_kana,
    COLUMNS.family_class,
    COLUMNS.relationship,
    COLUMNS.dharma_name,
    COLUMNS.dharma_name_kana,
    COLUMNS.death_date,
    COLUMNS.era_id,
    COLUMNS.death_year_era,
    COLUMNS.death_month,
    COLUMNS.death_day,
    COLUMNS.age_at_death,
    COLUMNS.age_at_death_unit,
    COLUMNS.memorial_notice_skip,
)

FAMILY_ADDRESS_COLUMNS = (
    COLUMNS.family_id,
    COLUMNS.postal_code,
    COLUMNS.address1,
    COLUMNS.address2,
    COLUMNS.address3,
    COLUMNS.phone,
    COLUMNS.mobile,
)

TRANSACTION_COLUMNS = (
    COLUMNS.transaction_id,
    COLUMNS.household_id,
    COLUMNS.transaction_category_id,
    COLUMNS.transaction_date,
    COLUMNS.income_amount,
    COLUMNS.expense_amount,
)

TRANSACTION_CATEGORY_COLUMNS = (
    COLUMNS.transaction_category_id,
    COLUMNS.category_name,
    COLUMNS.display_order,
)

CEMETERY_COLUMNS = (
    COLUMNS.cemetery_id,
    COLUMNS.household_id,
    COLUMNS.cemetery_location_id,
    COLUMNS.cemetery_plot_name,
    COLUMNS.cemetery_location_aux,
    COLUMNS.cemetery_fee,
    COLUMNS.cemetery_height,
    COLUMNS.cemetery_width,
    COLUMNS.cemetery_area,
)

CEMETERY_LOCATION_COLUMNS = (
    COLUMNS.cemetery_location_id,
    COLUMNS.cemetery_location_name,
    COLUMNS.display_order,
)

HOUSEHOLD_STATS_COLUMNS = (
    COLUMNS.household_id,
    COLUMNS.ledger_class,
)

FAMILY_STATS_COLUMNS = (
    COLUMNS.family_id,
    COLUMNS.household_id,
    COLUMNS.family_class,
    COLUMNS.death_date,
    COLUMNS.age_at_death,
)

ALLOWED_METADATA_TABLES = frozenset(
    {
        FAMILY_CLASS_TABLE,
        MEMORIAL_MASTER_TABLE,
        CEMETERY_TABLE,
        TRANSACTION_TABLE,
        TRANSACTION_CATEGORY_TABLE,
        CEMETERY_LOCATION_TABLE,
        REGION_TABLE,
        DISTRICT_TABLE,
        CONTROL_TABLE,
        LEDGER_CLASS_TABLE,
        ERA_TABLE,
        HOUSEHOLD_TABLE,
        FAMILY_TABLE,
        FAMILY_ADDRESS_TABLE,
    }
)
