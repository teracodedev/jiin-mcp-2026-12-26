# 護持会費

この文書は架空の世帯と架空の金額だけを使います。

## 有効化

```dotenv
JIIN_MEMBERSHIP_FEES_ENABLED=true
JIIN_MEMBERSHIP_FEE_CATEGORY_IDS=1
JIIN_FISCAL_YEAR_START_MONTH=4
JIIN_STATISTICS_ENABLED=true
```

世帯別の状況を返すには、さらに次が必要です。

```dotenv
JIIN_INDIVIDUAL_PAYMENT_STATUS_ENABLED=true
```

未納や一部納付で絞り込む場合は `JIIN_UNPAID_DETAILS_ENABLED=true` も必要です。費目IDの `1` は架空の例です。実際のIDは `list_transaction_categories` で確認してください。

## 判定の方針

入金記録と納付義務は別です。現行データベースでは、次を確認できていません。

- 世帯ごとの年会費
- 納付対象世帯の条件
- 免除
- 納付対象年度
- 納期限

そのため、入金があっても `needs_review`、入金がなければ `no_payment_record` を返します。未納とは判定しません。収納率の分母が不明な場合、収納率は `null` です。

## ツール

| ツール | 内容 |
| --- | --- |
| `get_membership_fee_status` | 指定世帯の入金額、回数、最終入金日、判定根拠 |
| `search_membership_fee_status` | 年度を指定して世帯を検索。入金記録なしと未納確定を区別 |
| `get_membership_fee_summary` | 入金総額の集計。完納率・収納率は計算できる場合だけ返す |

## 使用例

- 「世帯ID 1 の今年度の護持会費の入金はありますか」
- 「2026年度の護持会費の入金記録がない世帯を調べてください」
- 「今年度の護持会費の入金総額を教えてください」
