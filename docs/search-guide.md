# 検索機能の使い方

この文書は Jiin MCP Server v0.3.0 の読み取り専用検索について説明します。例に出す氏名・法名・住所・電話番号はすべて架空です。

## 用語

- 命日: 故人が亡くなった年月日
- 没年: 故人が亡くなった年
- 法名: 故人の仏教上の名前
- 俗名: 生前の氏名
- 享年: 亡くなったときの年齢

データベース上のカラム名が `戒名` でも、応答では法名として扱います。

## 有効化

検索は既定で無効です。`.env` に次を設定し、サーバーを再起動します。

```dotenv
JIIN_SEARCH_ENABLED=true
JIIN_MEMBER_SEARCH_ENABLED=true
JIIN_DECEASED_SEARCH_ENABLED=true
JIIN_MEMORIAL_SEARCH_ENABLED=true
```

住所や電話番号を扱う場合だけ、追加で次を有効にします。

```dotenv
JIIN_ALLOW_CONTACT_DETAILS=true
```

検索結果は ChatGPT 側へ渡るため、トンネルの認証とワークスペース制限を確認してから有効化してください。

## 門徒ID

- 戸主: `H` + 台帳ID（例: `H12`）
- 家族: `F` + 家族ID（例: `F34`）
- 世帯ID: 台帳ID
- 故人ID: 家族ID、または `F` + 家族ID

同姓同名は氏名だけで決めず、IDで区別します。

## 追加したツール

| ツール | 主な引数 | 内容 |
| --- | --- | --- |
| `search_members` | `name`, `name_kana`, `member_id`, `household_id`, `address`, `phone`, `match_type`, `limit`, `offset` | 門徒検索。条件必須 |
| `get_member` | `member_id`, `include_contact_details` | 門徒詳細 |
| `get_household` | `household_id`, `include_contact_details` | 世帯情報 |
| `list_household_members` | `household_id`, `include_deceased`, `limit`, `offset` | 家族構成 |
| `search_deceased` | 俗名、法名、命日、没年、月、日、期間など | 過去帳検索。条件必須 |
| `get_deceased` | `deceased_id` | 故人詳細 |
| `search_memorial_services` | `target_year` 必須。月、日、回忌、世帯ID、故人ID | 年忌法要対象者 |
| `get_memorial_schedule` | `deceased_id`, `from_year`, `to_year` | 年忌法要一覧 |

一覧検索では住所と電話番号の全文を返しません。詳細で連絡先を返すには、`JIIN_ALLOW_CONTACT_DETAILS=true` かつ `include_contact_details=true` が必要です。

## 使用例

- 門徒検索: 「山田太郎さんを検索してください」
- 過去帳検索: 「山田花子さんの法名を教えてください」
- 命日検索: 「2026年8月に亡くなられた方を検索してください」
- 月命日検索: 「毎月20日が月命日の方を探してください」
- 年忌法要: 「2027年の七回忌の対象者を教えてください」

自然言語の解釈は ChatGPT 側で行い、日付は `YYYY-MM-DD`、年は西暦でツールへ渡します。

## 日本語検索

前後の空白と姓名間の空白は、完全一致を含むすべての一致方法で無視します。データベース上で「山田　太郎」と登録されている場合も、「山田太郎」で検索できます。

部分一致と前方一致では、全角数字、ひらがな、全角カタカナ、電話番号や郵便番号のハイフンも吸収します。完全一致では、空白以外の表記揺れは広げません。

異体字や旧字体（高と髙、渡辺と渡邊など）は同一人物として扱いません。

フリガナはデータベース上半角カタカナで格納されているため、検索時に合わせて変換します。戻り値は登録されている原文です。

## 制約

- 無条件の全件検索はできません。
- 1回の最大取得件数は 50 件です。
- 任意SQLは実行できません。
- 書き込みはできません。
- 享年は登録値を返し、生年月日と命日から再計算しません。
