"""寺院管理データベースの固定マッピング。MCP引数からテーブル名は受け取らない。"""

from dataclasses import dataclass

HOUSEHOLD_TABLE = "UTB001_戸主"
FAMILY_TABLE = "UTB002_家族"
FAMILY_ADDRESS_TABLE = "UTB003_家族住所"
LEDGER_CLASS_TABLE = "MTB001_台帳区分"
FAMILY_CLASS_TABLE = "MTB002_家族区分"
ERA_TABLE = "MTB021_元号"
MEMORIAL_MASTER_TABLE = "MTC001_回忌"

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
