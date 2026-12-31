# 統計分析

統計はサーバー側で集計します。氏名、住所、電話番号は返しません。

## 有効化

```dotenv
JIIN_STATISTICS_ENABLED=true
```

門徒統計と過去帳統計はこれで使えます。墓地統計には `JIIN_CEMETERY_ENABLED=true` も必要です。入出金統計には `JIIN_FINANCE_ENABLED=true` も必要です。

## ツールと主な metric

`get_member_statistics`

- `household_count` 登録世帯数
- `member_household_count` 門徒世帯数
- `registered_people` 登録人数
- `households_by_district` / `households_by_region` / `households_by_ledger`
- `new_households` 新規登録日による集計。加入日とは限りません
- `left_households` 現在の離檀世帯数
- `household_size_distribution` 登録人数が1人でも、一人暮らしとは限りません
- `average_household_size`
- `age_bands` 生年月日から算出できる場合のみ

`get_deceased_statistics`

- `record_count` 過去帳登録件数。葬儀件数ではありません
- `deaths_by_year` / `deaths_by_fiscal_year` / `deaths_by_month`
- `average_age` 平均享年。平均寿命ではありません
- `median_age` / `age_distribution` / `age_bands`
- `year_over_year` / `moving_average`

享年不明は 0 歳にしません。未来の命日は除外します。

`get_cemetery_statistics`

- `plot_count` 登録区画数
- `assigned_plot_count` 台帳IDがある区画数。使用中の確定ではありません
- `returned_plot_count` / `unused_plot_count` 判定できないため算出しません
- `multi_plot_households`
- `fee_setting_total` 管理費設定総額。実際の収入ではありません
- `area_total` 単位が確認できないため算出しません

`get_financial_statistics`

- 入金総額、出金総額、差引
- 年別、月別、費目別
- 護持会費収入、墓地管理費収入（費目IDが設定されている場合）
- 前年度との差額、前年度比、移動平均

前年度が 0 のとき、前年度比は算出しません。寺院管理ソフト内の集計であり、宗教法人全体の正式な決算ではありません。

## 使用例

- 「現在の門徒世帯数を教えてください」
- 「地区別の門徒世帯数を集計してください」
- 「過去10年間の死亡者数の推移を教えてください」
- 「過去10年間の護持会費収入を年度別に比較してください」
