"""架空の入出金・墓地データを持つ一時 .mdb。"""

from __future__ import annotations

import pytest
from access_support import BASE_SCHEMA, prepare_access_db

from jiin_mcp.config import Settings

FINANCE_SCHEMA = [
    *BASE_SCHEMA,
    "ALTER TABLE [UTB001_戸主] ADD COLUMN [地区ID] INTEGER",
    "ALTER TABLE [UTB001_戸主] ADD COLUMN [新規登録日] DATETIME",
    "ALTER TABLE [UTB001_戸主] ADD COLUMN [生年月日] DATETIME",
    "ALTER TABLE [UTB002_家族] ADD COLUMN [生年月日] DATETIME",
    "CREATE TABLE [MTB003_地域] ([地域ID] INTEGER, [地域名] TEXT(20), [表示順] INTEGER)",
    "CREATE TABLE [MTB004_地区] ([地区ID] INTEGER, [地域ID] INTEGER, "
    "[地区名] TEXT(20), [表示順] INTEGER)",
    "CREATE TABLE [MTB010_入出金名] ([入出金名ID] INTEGER, [入出金名] TEXT(18), "
    "[説明] TEXT(50), [表示順] INTEGER)",
    "CREATE TABLE [MTB012_墓場所] ([墓場所ID] INTEGER, [墓場所名] TEXT(10), "
    "[説明] TEXT(50), [表示順] INTEGER)",
    "CREATE TABLE [UTB005_入出金] ([入出金ID] INTEGER, [台帳ID] INTEGER, [行番号] INTEGER, "
    "[入出金名ID] INTEGER, [日付] DATETIME, [入出金記号] TEXT(12), [入金額] CURRENCY, "
    "[出金額] CURRENCY, [備考] TEXT(76), [会計連動FLG] INTEGER, [入金予定額] CURRENCY, "
    "[入出金計] CURRENCY, [CTLID] INTEGER, [N1] INTEGER, [N2] INTEGER)",
    "CREATE TABLE [UTB004_墓地] ([墓地ID] INTEGER, [台帳ID] INTEGER, [墓場所ID] INTEGER, "
    "[行番号] INTEGER, [墓場所補助] TEXT(14), [墓地名称] TEXT(16), [管理費] INTEGER, "
    "[墓地備考] TEXT(80), [墓地備考補助] TEXT(255), [CTLID] INTEGER, [墓縦] REAL, "
    "[墓横] REAL, [墓面積] REAL)",
    "CREATE TABLE [MTA000_CTL] ([CTLID] INTEGER, [CTL墓地面積単位] TEXT(10))",
    "INSERT INTO [MTB010_入出金名] VALUES (1, '護寺会費', '説明は返さない', 1)",
    "INSERT INTO [MTB010_入出金名] VALUES (2, '広島別院懇志', '説明は返さない', 2)",
    "INSERT INTO [MTB012_墓場所] VALUES (1, '北', NULL, 1)",
    "INSERT INTO [MTA000_CTL] VALUES (1, NULL)",
    "INSERT INTO [UTB001_戸主] ([台帳ID],[氏名],[ﾌﾘｶﾞﾅ],[台帳区分],[地区ID],[新規登録日]) "
    "VALUES (1, '山田　太郎', 'ﾔﾏﾀﾞ ﾀﾛｳ', 1, 1, #2020-04-01#)",
    "INSERT INTO [UTB001_戸主] ([台帳ID],[氏名],[台帳区分],[新規登録日]) "
    "VALUES (2, '佐藤　次郎', 1, #2024-05-01#)",
    "INSERT INTO [UTB001_戸主] ([台帳ID],[氏名],[台帳区分]) VALUES (3, '鈴木　三郎', 3)",
    "INSERT INTO [UTB002_家族] ([家族ID],[台帳ID],[氏名],[家族区分],[命日],[享年]) "
    "VALUES (21, 1, '山田　故人', 1, #2016-08-01#, 80)",
    "INSERT INTO [UTB002_家族] ([家族ID],[台帳ID],[氏名],[家族区分],[命日],[享年]) "
    "VALUES (22, 2, '佐藤　故人', 1, #2018-02-01#, NULL)",
    "INSERT INTO [UTB005_入出金] ([入出金ID],[台帳ID],[入出金名ID],[日付],[入金額],[入出金計]) "
    "VALUES (1, 1, 1, #2026-07-15#, 10000, 10000)",
    "INSERT INTO [UTB005_入出金] ([入出金ID],[台帳ID],[入出金名ID],[日付],[入金額],[入出金計]) "
    "VALUES (2, 1, 1, #2025-07-15#, 10000, 10000)",
    "INSERT INTO [UTB005_入出金] ([入出金ID],[台帳ID],[入出金名ID],[日付],[入金額],[入出金計]) "
    "VALUES (3, 2, 2, #2026-08-01#, 5000, 5000)",
    "INSERT INTO [UTB004_墓地] ([墓地ID],[台帳ID],[墓場所ID],[墓地名称],[管理費]) "
    "VALUES (10, 1, 1, '架空区画', 3000)",
    "INSERT INTO [UTB004_墓地] ([墓地ID],[台帳ID],[墓場所ID],[墓地名称],[管理費]) "
    "VALUES (11, 1, 1, NULL, NULL)",
    "INSERT INTO [UTB004_墓地] ([墓地ID],[台帳ID],[墓場所ID],[管理費]) VALUES (12, 2, 1, 0)",
]


def finance_settings(tmp_path_factory: pytest.TempPathFactory, name: str = "finance") -> Settings:
    return prepare_access_db(
        tmp_path_factory,
        name,
        FINANCE_SCHEMA,
        finance_enabled=True,
        transaction_details_enabled=True,
        membership_fees_enabled=True,
        cemetery_enabled=True,
        cemetery_fees_enabled=True,
        statistics_enabled=True,
        individual_payment_status_enabled=True,
        unpaid_details_enabled=True,
        fiscal_year_start_month=4,
        membership_fee_category_ids=(1,),
        cemetery_fee_category_ids=(),
        member_search_enabled=True,
        search_enabled=True,
    )
