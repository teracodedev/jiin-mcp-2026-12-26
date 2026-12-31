# 入出金の検索

この文書は Jiin MCP Server v0.4.0 の入出金参照について説明します。例の世帯・氏名・金額はすべて架空です。

## 有効化

```dotenv
JIIN_FINANCE_ENABLED=true
JIIN_TRANSACTION_DETAILS_ENABLED=true
```

費目一覧だけを使う場合でも `JIIN_FINANCE_ENABLED=true` が必要です。世帯別明細には追加で `JIIN_TRANSACTION_DETAILS_ENABLED=true` が必要です。

金銭情報を ChatGPT に返すと、ローカルPCの外部へ送信されます。トンネル認証とワークスペース制限を確認してから有効化してください。

## 費目IDの確認

1. `JIIN_FINANCE_ENABLED=true` にしてサーバーを再起動します。
2. ChatGPT から「入出金の費目一覧を表示してください」と依頼します。
3. `list_transaction_categories` が返す `category_id` と `category_name` を確認します。
4. 護持会費に使うIDを `JIIN_MEMBERSHIP_FEE_CATEGORY_IDS` に設定します。
5. 墓地管理費に使うIDを `JIIN_CEMETERY_FEE_CATEGORY_IDS` に設定します。

費目IDは寺院ごとに異なります。コードへ固定しません。データベース上の名称が「護寺会費」でも、寺務上の表示は護持会費として扱います。

## ツール

| ツール | 主な引数 | 内容 |
| --- | --- | --- |
| `list_transaction_categories` | `name_filter`, `limit`, `offset` | 費目一覧。説明欄は返しません |
| `search_transactions` | 世帯ID、費目ID、入金/出金、期間、会計年度、`cursor` | 条件付き検索。無条件の全件取得はできません |
| `get_household_transactions` | `household_id` 必須 | 世帯履歴。合計は表示ページではなく条件全体です |

銀行口座、振込口座、備考欄は返しません。納付対象年度のカラムは現行データベースでは確認できないため、`payment_year` を指定するとエラーになります。

会計年度を使う場合は `JIIN_FISCAL_YEAR_START_MONTH` が必要です。会計年度の集計は入金日をその年度の期間に変換したものであり、納付対象年度ではありません。

## 使用例

- 「入出金の費目一覧を表示してください」
- 「2026年8月1日から8月31日までの入金を調べてください」
- 「世帯ID 1 の過去の護持会費の入金履歴を教えてください」

氏名から世帯を探す場合は、既存の `search_members` を使います。
