# 墓地と墓地管理費

例の区画名と金額は架空です。

## 有効化

```dotenv
JIIN_CEMETERY_ENABLED=true
JIIN_CEMETERY_FEES_ENABLED=true
JIIN_INDIVIDUAL_PAYMENT_STATUS_ENABLED=true
```

墓地管理費の入金を集計する場合は、費目IDと金銭情報も必要です。

```dotenv
JIIN_FINANCE_ENABLED=true
JIIN_CEMETERY_FEE_CATEGORY_IDS=
JIIN_STATISTICS_ENABLED=true
```

## 確認できたこと

- 墓地は `UTB004_墓地` にあり、主キーは墓地IDです。
- 台帳IDで戸主テーブルと関連します。
- 同一世帯が複数区画を持つことがあります。
- 管理費は整数です。NULL と 0 は区別します。
- 墓地面積単位の設定値は空でした。単位を平方メートルなどと決めつけません。

## 未確認のこと

- 管理費が年額か、現在の設定額か、過去の請求額か
- 区画番号の管理方法。墓地IDと区画番号は別です
- 使用者、返還、承継、使用状態
- 入出金と墓地IDの対応。入出金テーブルに墓地IDはありません

このため、区画ごとの納付状況は推測しません。世帯単位で返します。現在の管理費設定額を過去年度の請求額としては使いません。

## ツール

| ツール | 内容 |
| --- | --- |
| `search_cemetery_plots` | 墓地検索。備考欄は返しません |
| `get_cemetery_plot` | 墓地詳細。単位不明なら単位を付けません |
| `get_cemetery_fee_status` | 世帯単位の管理費設定と入金状況 |
| `get_cemetery_fee_summary` | 区画数、世帯数、設定総額、入金総額を区別して集計 |

別ファイルの墓地管理ソフト用データベースは、現行サーバーの単一 `JIIN_DB_PATH` では開きません。

## 使用例

- 「世帯ID 1 が使用している墓地を調べてください」
- 「墓地は全部で何区画登録されていますか」
- 「複数の墓地区画を使用している世帯は何世帯ですか」
