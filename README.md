# jiin-mcp-2026-12-26

Jiin MCP Server v0.5.0

## プロジェクトの目的

安心寺務サービス株式会社の寺院管理ソフトを、ChatGPTから検索・参照できるようにするためのMCPサーバーです。

v0.5.0 では、許可した場合に入出金、護持会費、墓地、墓地管理費、統計を読み取り専用で参照できます。加えて、変更案の作成とローカル承認による登録・更新を実装しています。`.env.example` は本番 `.mdb` の読み取りと、`production` モードの承認付き書き込みを有効にした例です。入金記録がないことだけで未納とは判定しません。対応するファイル形式は `.mdb` のみです。検索接続は読み取り専用のままです。

## システム構成

```text
ChatGPT（Web）
  ↓
OpenAI Secure MCP Tunnel
  ↑ tunnel-client からの外向きHTTPS通信
tunnel-client（Windows PC）
  ↓ http://127.0.0.1:8000/mcp
Jiin MCP Server（同じWindows PC上のFastMCP）
  ↓
Accessデータベース（.mdb。検索は読み取り専用、書き込みは承認後の専用接続）
```

MCPサーバーは `127.0.0.1` で待ち受けます。`tunnel-client` がOpenAIへ外向きに接続するため、ルーターのポート開放や固定IPアドレスは不要です。

### 提供するツール

| ツール | 引数 | 内容 |
| --- | --- | --- |
| `ping` | なし | 疎通確認。`status: ok`、`message: pong` を返します。 |
| `get_server_info` | なし | サーバー名、バージョン、稼働状態、タイムゾーン付きの現在日時を返します。 |
| `echo` | `message`（最大1000文字） | 受け取った文字列をそのまま返します。 |
| `check_access_environment` | なし | Access接続に必要なPython、pyodbc、ODBCドライバーを確認します。 |
| `check_database_connection` | なし | 設定された `.mdb` へ読み取り専用で接続できるか確認します。 |
| `get_database_overview` | なし | テーブル数、ビュー数、リレーション数などの概要を返します。 |
| `list_tables` | `name_filter`、`limit`、`offset` | ユーザーテーブル一覧を返します。 |
| `describe_table` | `table_name` | 指定テーブルのカラム構造を返します。 |
| `get_primary_keys` | `table_name` | 指定テーブルの主キーを返します。 |
| `get_indexes` | `table_name` | 指定テーブルのインデックスを返します。 |
| `get_relationships` | `table_name`、`limit`、`offset` | 確認できたリレーションのみを返します。 |
| `get_table_count` | `table_name` | レコード件数のみを返します。既定では無効です。 |
| `search_members` | 氏名、フリガナ、門徒ID、世帯ID など | 門徒を検索します。既定では無効です。 |
| `get_member` | `member_id`、`include_contact_details` | 門徒の詳細を取得します。 |
| `get_household` | `household_id`、`include_contact_details` | 世帯情報を取得します。 |
| `list_household_members` | `household_id`、`include_deceased` | 家族構成を取得します。 |
| `search_deceased` | 俗名、法名、命日、没年 など | 過去帳を検索します。既定では無効です。 |
| `get_deceased` | `deceased_id` | 故人の詳細を取得します。 |
| `search_memorial_services` | `target_year` など | 年忌法要対象者を命日から計算して検索します。 |
| `get_memorial_schedule` | `deceased_id` | 故人の年忌法要一覧を計算します。 |
| `list_transaction_categories` | `name_filter`、`limit`、`offset` | 入出金の費目マスターを返します。説明欄は返しません。 |
| `search_transactions` | 世帯ID、費目、期間、会計年度など | 入出金履歴を検索します。条件必須です。 |
| `get_household_transactions` | `household_id` 必須 | 世帯の入出金履歴と条件全体の合計を返します。 |
| `get_membership_fee_status` | `household_id` | 世帯の護持会費の入金状況を返します。請求不明なら未納にしません。 |
| `search_membership_fee_status` | `fiscal_year` 必須 | 護持会費の入金状況を検索します。 |
| `get_membership_fee_summary` | `fiscal_year` など | 護持会費の入金を集計します。分母不明なら収納率を出しません。 |
| `search_cemetery_plots` | 墓地ID、世帯ID、墓場所など | 墓地を検索します。備考欄は返しません。 |
| `get_cemetery_plot` | `cemetery_id` | 墓地の詳細を返します。単位不明なら単位を決めつけません。 |
| `get_cemetery_fee_status` | 世帯IDまたは墓地ID | 墓地管理費を世帯単位で返します。 |
| `get_cemetery_fee_summary` | `fiscal_year` など | 墓地管理費を集計します。区画数と世帯数を区別します。 |
| `get_member_statistics` | `metric` | 門徒・世帯の統計を返します。氏名は含みません。 |
| `get_deceased_statistics` | `metric` | 過去帳の統計を返します。享年不明を0歳にしません。 |
| `get_cemetery_statistics` | `metric` | 墓地の統計を返します。空き区画数は推測しません。 |
| `get_financial_statistics` | `year_from`、`year_to` | 入出金を集計します。宗教法人全体の決算ではありません。 |
| `get_write_capabilities` | なし | 書き込みモードと利用可能な変更操作を返します。 |
| `get_change_request` | `request_id` | 変更要求の状態とプレビューを返します。 |
| `list_change_requests` | `status`、`operation_type`、`limit`、`cursor` | 変更要求一覧を返します。個人情報は最小限です。 |
| `cancel_change_request` | `request_id` | 承認待ちの変更要求を取り消します。 |
| `prepare_create_household` | 氏名など | 世帯登録案を作成します。Accessは変更しません。 |
| `prepare_update_household` | `household_id` と更新項目 | 世帯変更案を作成します。 |
| `prepare_create_family_member` | `household_id`、氏名など | 家族追加案を作成します。 |
| `prepare_update_family_member` | `member_id` と更新項目 | 家族変更案を作成します。 |
| `prepare_register_deceased` | 世帯ID、俗名、命日など | 過去帳登録案を作成します。 |
| `prepare_update_deceased` | `deceased_id` と修正項目 | 過去帳修正案を作成します。命日変更時は年忌影響を表示します。 |
| `prepare_register_payment` | 世帯ID、費目、入金日、金額、年度 | 入金登録案を作成します。 |
| `prepare_correct_payment` | `transaction_id` | 入金訂正のプレビューのみ作成します。 |
| `prepare_create_cemetery_plot` | 世帯ID、墓場所IDなど | 墓地登録案を作成します。 |
| `prepare_update_cemetery_plot` | `cemetery_id` と更新項目 | 墓地変更案を作成します。 |

各ツールの詳細は [docs/access-setup.md](docs/access-setup.md)、[docs/search-guide.md](docs/search-guide.md)、[docs/memorial-calculation.md](docs/memorial-calculation.md)、[docs/security.md](docs/security.md)、[docs/financial-guide.md](docs/financial-guide.md)、[docs/membership-fees.md](docs/membership-fees.md)、[docs/cemetery.md](docs/cemetery.md)、[docs/statistics.md](docs/statistics.md)、[docs/payment-rules.md](docs/payment-rules.md)、[docs/write-guide.md](docs/write-guide.md)、[docs/approval-guide.md](docs/approval-guide.md)、[docs/backup-and-restore.md](docs/backup-and-restore.md)、[docs/transaction-management.md](docs/transaction-management.md)、[docs/write-compatibility.md](docs/write-compatibility.md)、[docs/recovery-guide.md](docs/recovery-guide.md) を参照してください。

### ディレクトリ構成

```text
src/jiin_mcp/
  __init__.py           サーバー名とバージョン
  config.py             環境変数による設定
  logging_config.py     ログ設定とツール呼び出しの記録
  server.py             サーバーの構築と起動
  database/             Accessへの読み取り専用接続とメタデータ取得
  tools/system.py       接続確認用ツール
  tools/database.py     Access構造解析用ツール
  tools/members.py      門徒・世帯検索ツール
  tools/deceased.py     過去帳検索ツール
  tools/memorials.py    年忌法要検索ツール
  tools/transactions.py 入出金検索ツール
  tools/membership_fees.py 護持会費ツール
  tools/cemetery.py     墓地・墓地管理費ツール
  tools/statistics.py   統計ツール
  tools/change_requests.py 変更要求管理ツール
  tools/household_changes.py 世帯変更案ツール
  tools/family_changes.py 家族変更案ツール
  tools/deceased_changes.py 過去帳変更案ツール
  tools/payment_changes.py 入金変更案ツール
  tools/cemetery_changes.py 墓地変更案ツール
  cli/approve.py        ローカル承認CLI
  database/write_connection.py 書き込み専用接続
  services/             検索条件の処理、納付判定、統計集計
  repositories/         門徒・世帯・過去帳・入出金・墓地のデータ取得
  utils/money.py        金額計算
  utils/fiscal_year.py  暦年と会計年度の計算
  database/schema_mapping.py  テーブルとカラムの対応付け
tests/                  単体テスト、セキュリティテスト、MCPプロトコル経由のテスト
scripts/start.ps1       PowerShell用の起動スクリプト
scripts/check_access.ps1 Access接続環境の診断
docs/access-setup.md    Access接続の設定と運用手順
```

新しいツールを追加する場合は、`src/jiin_mcp/tools/` にモジュールを作成し、`tools/__init__.py` の `register_tools` から登録します。

## 必要なソフトウェア

- Windows 11
- Git
- [uv](https://docs.astral.sh/uv/)
- Python 3.15（uvが自動で取得します）
- OpenAI `tunnel-client`（ChatGPTと接続する場合）
- Node.js（MCP Inspectorを使う場合のみ）

## Windowsでのセットアップ方法

1. uvをインストールします。

   ```powershell
   winget install --id astral-sh.uv -e
   ```

   インストール後、PowerShellを開き直してください。

2. プロジェクトのディレクトリに移動し、依存関係をインストールします。

   ```powershell
   cd C:\teracode\jiin-mcp-2026-12-26
   uv sync
   ```

3. 設定を変更する場合は `.env` を作成して編集します。既定値のままであれば不要です。

   ```powershell
   Copy-Item .env.example .env
   ```

   Windows のパスは `JIIN_DB_PATH` や `JIIN_BACKUP_DIRECTORY` のように単一引用符で囲んでください。引用しないと `.env` の読み込みが途中で止まり、後半の書き込みフラグが無効のままになります。

| 環境変数 | 既定値 | 説明 |
| --- | --- | --- |
| `JIIN_MCP_HOST` | `127.0.0.1` | 待ち受けホスト。`127.0.0.1`、`localhost`、`::1` 以外は起動しません |
| `JIIN_MCP_PORT` | `8000` | 待ち受けポート |
| `JIIN_MCP_PATH` | `/mcp` | MCPエンドポイントのパス |
| `JIIN_MCP_LOG_LEVEL` | `INFO` | ログレベル |
| `JIIN_DB_ENABLED` | `false` | Access接続を有効にするか |
| `JIIN_DB_PATH` | 空 | 参照する `.mdb` のローカルパス |
| `JIIN_DB_DRIVER` | `auto` | Access ODBCドライバー。`auto` で自動検出 |
| `JIIN_DB_TIMEOUT` | `10` | 接続・処理のタイムアウト秒数 |
| `JIIN_DB_ALLOW_COUNTS` | `false` | レコード件数取得を許可するか |
| `JIIN_SEARCH_ENABLED` | `false` | レコード検索全体を有効にするか |
| `JIIN_MEMBER_SEARCH_ENABLED` | `false` | 門徒・世帯検索を有効にするか |
| `JIIN_DECEASED_SEARCH_ENABLED` | `false` | 過去帳検索を有効にするか |
| `JIIN_MEMORIAL_SEARCH_ENABLED` | `false` | 年忌法要検索を有効にするか |
| `JIIN_ALLOW_CONTACT_DETAILS` | `false` | 住所・電話番号の取得を許可するか |
| `JIIN_SEARCH_DEFAULT_LIMIT` | `10` | 検索の既定取得件数 |
| `JIIN_SEARCH_MAX_LIMIT` | `50` | 検索の最大取得件数 |
| `JIIN_QUERY_TIMEOUT` | `10` | 検索クエリのタイムアウト秒数 |
| `JIIN_TIMEZONE` | `Asia/Tokyo` | 日付解釈の基準タイムゾーン |
| `JIIN_MEMORIAL_YEARS` | `1,3,7,13,17,25,33,50` | 年忌法要の回忌一覧 |
| `JIIN_MEMORIAL_LEAP_DAY` | `review` | 2月29日命日の平年の扱い |
| `JIIN_FINANCE_ENABLED` | `false` | 金銭情報の検索を有効にするか |
| `JIIN_TRANSACTION_DETAILS_ENABLED` | `false` | 世帯別の入出金明細を許可するか |
| `JIIN_MEMBERSHIP_FEES_ENABLED` | `false` | 護持会費の検索を有効にするか |
| `JIIN_CEMETERY_ENABLED` | `false` | 墓地情報の検索を有効にするか |
| `JIIN_CEMETERY_FEES_ENABLED` | `false` | 墓地管理費の検索を有効にするか |
| `JIIN_STATISTICS_ENABLED` | `false` | 統計機能を有効にするか |
| `JIIN_INDIVIDUAL_PAYMENT_STATUS_ENABLED` | `false` | 世帯別の納付状況を許可するか |
| `JIIN_UNPAID_DETAILS_ENABLED` | `false` | 未納の個別情報を許可するか |
| `JIIN_FISCAL_YEAR_START_MONTH` | 空 | 会計年度の開始月。未設定なら会計年度を確定しません |
| `JIIN_MEMBERSHIP_FEE_CATEGORY_IDS` | 空 | 護持会費の費目ID。カンマ区切り |
| `JIIN_CEMETERY_FEE_CATEGORY_IDS` | 空 | 墓地管理費の費目ID。カンマ区切り |
| `JIIN_STATISTICS_MAX_YEARS` | `30` | 統計の最大対象年数 |
| `JIIN_WRITE_ENABLED` | `false` | 書き込み機能全体 |
| `JIIN_WRITE_MODE` | `disabled` | `disabled` / `preview` / `test` / `production` |
| `JIIN_TEST_DB_PATH` | 空 | 検証用 `.mdb`。本番ファイルと同一であってはなりません |
| `JIIN_WRITE_APPROVAL_MODE` | `local` | 承認方式。現在は local のみ |
| `JIIN_WRITE_REQUEST_TTL_SECONDS` | `600` | 変更要求の有効期限秒 |
| `JIIN_BACKUP_ENABLED` | `true` | 書き込み前バックアップ |
| `JIIN_BACKUP_DIRECTORY` | 空 | バックアップ保存先 |
| `JIIN_AUDIT_ENABLED` | `true` | 監査ログ |
| `JIIN_AUDIT_DIRECTORY` | 空 | 監査ログ保存先 |
| `JIIN_HOUSEHOLD_UPDATE_ENABLED` など | `false` | 個別の登録・更新機能 |

## uvの使用方法

```powershell
uv sync                 # uv.lock に従って依存関係をインストール
uv run <コマンド>       # プロジェクトの仮想環境で実行
uv add <パッケージ>     # 依存関係を追加
uv add --dev <パッケージ>  # 開発用の依存関係を追加
uv lock --upgrade       # 依存関係を更新
```

`uv.lock` はGitで管理します。

## MCPサーバーの起動方法

```powershell
.\scripts\start.ps1
```

実行ポリシーで拒否される場合は、次のように実行します。

```powershell
powershell -ExecutionPolicy Bypass -File .\scripts\start.ps1
```

スクリプトは `.env` があれば読み込みます。PowerShellで設定済みの環境変数は `.env` より優先されます。

uvから直接起動することもできます。

```powershell
uv run jiin-mcp
uv run --env-file .env jiin-mcp
```

起動すると `サーバー起動 name=Jiin MCP Server version=0.5.0` と表示され、`http://127.0.0.1:8000/mcp` で待ち受けます。Access接続や検索が無効でもサーバーは起動します。`JIIN_MCP_HOST` がループバック以外の場合は起動を中止します。

## MCPサーバーの停止方法

起動したPowerShellで `Ctrl+C` を押します。

## テストの実行方法

```powershell
uv run pytest
uv run ruff check .
uv run ruff format --check .
```

コードを整形する場合は `uv run ruff format .` を実行します。

テストには、ツールの単体テスト、インプロセスのMCP接続テスト、実際にサーバーを起動してStreamable HTTPで接続するテストが含まれます。

## ローカル接続確認方法

MCPサーバーを起動したまま、別のPowerShellで確認します。

### FastMCP CLI

```powershell
uv run fastmcp list http://127.0.0.1:8000/mcp --auth none
uv run fastmcp call http://127.0.0.1:8000/mcp ping --auth none
uv run fastmcp call http://127.0.0.1:8000/mcp get_server_info --auth none
uv run fastmcp call http://127.0.0.1:8000/mcp echo "message=こんにちは、善法寺です" --auth none
uv run fastmcp call http://127.0.0.1:8000/mcp check_access_environment --auth none
uv run fastmcp call http://127.0.0.1:8000/mcp check_database_connection --auth none
uv run fastmcp call http://127.0.0.1:8000/mcp list_tables --auth none
```

### MCP Inspector

Web画面で確認する場合は、次のコマンドを実行します。

```powershell
npx @modelcontextprotocol/inspector@latest
```

開いた画面でトランスポートにStreamable HTTPを選び、URLに `http://127.0.0.1:8000/mcp` を指定して接続します。

コマンドラインでも確認できます。

```powershell
npx @modelcontextprotocol/inspector@latest --cli http://127.0.0.1:8000/mcp --method tools/list
npx @modelcontextprotocol/inspector@latest --cli http://127.0.0.1:8000/mcp --method tools/call --tool-name ping
```

MCP Inspectorの最新版は新しいNode.jsを必要とします。`EBADENGINE` の警告が出る場合はNode.jsを更新してください。

## Secure MCP Tunnelの設定方法

以下は2026年12月29日時点の公式ドキュメントに基づく手順です。

- [Secure MCP Tunnel](https://developers.openai.com/api/docs/guides/secure-mcp-tunnels)
- [tunnel-client オンボーディング](https://github.com/openai/tunnel-client/blob/master/docs/onboarding.md)
- [tunnel-client 権限](https://github.com/openai/tunnel-client/blob/master/docs/permissions.md)

### 仕組みと前提

`tunnel-client` はOpenAIの `api.openai.com:443` へ外向きのHTTPSで接続し、ランタイムAPIキーで認証します。OpenAI側に届いたMCPリクエストを取得してローカルのMCPサーバーへ転送し、応答を同じ経路で返します。

必要なものは次の3つです。

- OpenAI Platformで作成した `tunnel_id`
- `tunnel-client` 用のランタイムAPIキー
- `tunnel-client` から到達できるMCPサーバー

必要な権限はOpenAI Platformの組織単位で設定されます。

- トンネルの作成・編集: Tunnels **Read + Manage**
- `tunnel-client` の実行、ChatGPTでのトンネル選択: Tunnels **Read + Use**

個人アカウントの場合は、そのアカウントに属する個人用のPlatform組織を使います。

### 1. トンネルを作成する

1. [Platform の Tunnels 設定](https://platform.openai.com/settings/organization/tunnels)を開きます。
2. トンネルを作成し、管理するPlatform組織と、利用するChatGPTワークスペースの両方を関連付けます。
3. 発行された `tunnel_id`（`tunnel_...`）を控えます。作成後、有効になるまで25〜30秒ほど待ちます。

### 2. ランタイムAPIキーを作成する

1. [Platform の API keys](https://platform.openai.com/settings/organization/api-keys)を開きます。
2. **Restricted** のキーを作成し、Tunnels の **Read + Use** だけを付与します。

**All** 権限のキーやAdmin APIキーは使わないでください。

### 3. tunnel-client を入手する

Tunnels設定画面のダウンロードリンク、または[最新リリース](https://github.com/openai/tunnel-client/releases/latest)から、Windows用の `tunnel-client-vX.Y.Z-windows-amd64.zip`（ARM機は `windows-arm64`）を取得します。`tunnel-client-runtime-*` は実行専用で、初期設定用のコマンドが含まれません。

同じリリースの `SHA256SUMS.txt` と照合してから、リポジトリ外のフォルダーに展開します。

```powershell
Get-FileHash .\tunnel-client-vX.Y.Z-windows-amd64.zip -Algorithm SHA256
Expand-Archive .\tunnel-client-vX.Y.Z-windows-amd64.zip C:\tools\tunnel-client
cd C:\tools\tunnel-client
.\tunnel-client.exe --version
.\tunnel-client.exe help quickstart
```

同梱の `cloudflared.exe` は管理型Cloudflare構成用です。この手順では使いません。

### 4. プロファイルを作成する

```powershell
.\tunnel-client.exe init `
  --sample sample_mcp_remote_no_auth `
  --profile jiin-mcp `
  --tunnel-id tunnel_xxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx `
  --mcp-server-url http://127.0.0.1:8000/mcp
```

プロファイルは既定で `%USERPROFILE%\.config\tunnel-client\jiin-mcp.yaml` に保存されます。APIキー自体は保存されず、`env:CONTROL_PLANE_API_KEY` という参照だけが記録されます。

### 5. APIキーを設定して起動する

Jiin MCP Serverを起動した状態で、別のPowerShellから実行します。キーを履歴に残さないよう、マスク入力で受け取ります。

```powershell
cd C:\tools\tunnel-client
$secure = Read-Host "CONTROL_PLANE_API_KEY" -AsSecureString
$env:CONTROL_PLANE_API_KEY = [System.Net.NetworkCredential]::new("", $secure).Password

.\tunnel-client.exe doctor --profile jiin-mcp --explain
.\tunnel-client.exe run --profile jiin-mcp
```

この環境変数は、そのPowerShellのウィンドウを閉じるまで有効です。

### 6. 状態を確認する

```powershell
Invoke-WebRequest -UseBasicParsing http://127.0.0.1:8080/healthz
Invoke-WebRequest -UseBasicParsing http://127.0.0.1:8080/readyz
```

管理画面を使う場合は `run --profile jiin-mcp --admin-ui.enabled` で起動し、`http://127.0.0.1:8080/ui` を開きます。

ChatGPTで登録・利用している間は、Jiin MCP Serverと `tunnel-client` の両方を起動したままにしてください。停止するときは `Ctrl+C` を押します。

## ChatGPTへのカスタムMCPサーバーの登録方法

参考: [Add custom MCP server](https://developers.openai.com/api/docs/guides/custom-mcp-server)、[Connecting custom MCP servers in ChatGPT](https://help.openai.com/en/articles/12584461-connecting-custom-mcp-servers-in-chatgpt)

1. Web版ChatGPTで [Plugins](https://chatgpt.com/plugins) を開きます。
2. プラスボタンから **Add custom MCP server**（カスタムMCPサーバーを追加）を選びます。
3. 名前に `Jiin MCP Server` を入力します。
4. **Connection** で **Tunnel**（トンネル）を選び、作成したトンネルを選択するか `tunnel_id` を入力します。
5. 認証は **No authentication** を選びます。MCPサーバー自体には認証を設けておらず、外部からの経路はトンネルの認証と組織・ワークスペースの権限で保護します。
6. リスク警告を確認し、**I understand and want to continue** を選びます。
7. **Create as a plugin** を選び、`ping`、`get_server_info`、`echo` に加えて Access 用ツールと検索ツールが検出されたことを確認します。
8. 作成されたプラグインをインストールします。

現在のPlugins画面では、事前にDeveloper Modeを有効にする必要はありません。

### 利用条件に関する注意

OpenAIのヘルプ記事では、カスタムMCPサーバー接続の提供対象としてChatGPT BusinessとEnterprise/Eduが記載されており、Plusへの言及はありません。また、接続はWeb版のみとされています。Plusアカウントで実際に利用できるかは、上記の手順で確認してください。

## ChatGPTからの動作確認方法

1. 新しい会話を開きます。
2. 入力欄で `@` を入力し、`Jiin MCP Server` を選びます。
3. 次の指示を1つずつ送ります。

| 指示 | 期待するツール | 期待する結果 |
| --- | --- | --- |
| Jiin MCP Serverとの接続を確認してください | `ping` | `status: ok`、`message: pong` |
| Jiin MCP Serverのバージョンを教えてください | `get_server_info` | `version: 0.5.0` |
| 現在利用できる登録機能を教えてください | `get_write_capabilities` | 書き込みモードと制限事項 |
| こんにちは、善法寺です、という文字列をMCPサーバーに送信してください | `echo` | 送信した文字列 |
| Accessに接続するための環境が整っているか確認してください | `check_access_environment` | ドライバーと準備状況 |
| Accessデータベースに接続できるか確認してください | `check_database_connection` | `connected: true` かつ `read_only: true` |
| テーブルの一覧を表示してください | `list_tables` | テーブル名の一覧 |

ツール呼び出しの詳細を展開すると、入出力のJSONを確認できます。サーバー側のPowerShellにも `ツール呼び出し` と `ツール成功` のログが表示されます。

プラグインの選択はそのメッセージにだけ適用されます。続けて別のツールを呼ぶ場合は、再度 `@` で選択してください。意図したツールが選ばれない場合は、「Jiin MCP Server の ping ツールを使ってください」のようにツール名を明示します。

ツールの定義を変更した場合は、サーバーを再起動し、ChatGPTのPluginsで **Refresh** を実行してください。

## トラブルシューティング

| 症状 | 対処 |
| --- | --- |
| `uv` が見つからない | uvのインストール後にPowerShellを開き直します。 |
| `start.ps1` が実行できない | `powershell -ExecutionPolicy Bypass -File .\scripts\start.ps1` を使います。 |
| サーバーがすぐに終了する | ポート8000が使用中でないか確認します。必要なら `JIIN_MCP_PORT` を変更し、`tunnel-client` のURLも合わせます。 |
| 設定エラーが表示される | `.env` と環境変数の値を確認します。 |
| ループバック以外のホストで起動できない | `JIIN_MCP_HOST` を `127.0.0.1` に戻してください。`0.0.0.0` などでは起動しません。 |
| 金銭ツールが無効と返る | 対応する環境変数を `true` にし、サーバーを再起動してください。費目IDが空なら集計できません。 |
| 未納と判定されない | 請求額、納付対象年度、免除、納期限が確認できない場合は未納にしません。 |
| 日本語が文字化けする | `start.ps1` を使うか、`$env:PYTHONUTF8 = "1"` を設定します。 |
| Platformで「Tunnels access required」 | 対象のPlatform組織を選び、Tunnelsの権限を付与します。反映には最大15分かかることがあります。 |
| ChatGPTにトンネルが表示されない | トンネルにChatGPTワークスペースが関連付けられているか、操作者にTunnels Read + Useがあるか確認します。 |
| ツールの検出や呼び出しに失敗する | Jiin MCP Serverと `tunnel-client` が起動中か確認し、`doctor --profile jiin-mcp --explain` を再実行します。 |
| `tunnel_runtime_key_scope_required` | ランタイムAPIキーにTunnels Useが付いているか確認します。 |
| `tunnel_use_forbidden` | 有効な組織またはワークスペースが、そのトンネルのUse権限を持つか確認します。 |
| `tunnel-client` のヘルスポートが競合する | プロファイル作成時に `--health-listen-addr 127.0.0.1:8081` などを指定します。 |
| ChatGPTで登録できない | アカウントやワークスペースのポリシー、Lockdownなどの制限を確認します。 |
| Accessドライバーが見つからない | `.\scripts\check_access.ps1` を実行し、Pythonとドライバーの32bit/64bitを確認します。 |
| データベースに接続できない | `.env` の `JIIN_DB_ENABLED` と `JIIN_DB_PATH` を確認します。 |
| 読み取り専用を確認できない | 書き込み可能な接続へは切り替えません。ドライバーと接続設定を確認します。 |
| リレーションが取得できない | Access ODBC は外部キー取得に対応していないため、DAO を使います。Office/ACE のビット数を確認します。 |

## セキュリティ上の注意事項

- `JIIN_MCP_HOST` は `127.0.0.1`、`localhost`、`::1` のいずれかにしてください。それ以外は起動しません。
- ループバックで起動した場合、FastMCPのHost/Origin検証が有効になり、ブラウザ経由のDNSリバインディングを防ぎます。
- MCPサーバー自体には独自のBearer認証を追加していません。ChatGPTからの経路は Secure MCP Tunnel とワークスペース権限で保護します。
- 同じPC上の他のプログラムからは `127.0.0.1:8000` に接続できます。信頼できるPCで運用してください。
- ランタイムAPIキーは最小権限にし、`.env`、ソースコード、チャット、ログに書かないでください。漏えいした場合はPlatformで無効化します。
- トンネルに関連付ける組織とワークスペースは必要なものだけにしてください。
- `tunnel-client` の `--log.http-raw-unsafe` は機密情報を記録するおそれがあるため、通常は使わないでください。
- ログにはツール名、成否、処理時間、例外の種類だけを記録し、入力内容や戻り値は記録しません。
- 予期しない例外の詳細はクライアントに返しません。
- `.env` と `*.mdb` はGitの管理対象外です。
- 読み取り専用接続は維持しています。任意SQLは提供しません。
- コード上の既定値では書き込みは無効です。`.env.example` は本番読み書きを有効にした例です。
- 変更案の作成だけではデータベースを更新しません。
- 確定はローカル承認CLIでのみ行います。MCP引数の確認フラグだけでは承認しません。
- `production` モードでは `JIIN_DB_PATH` へ書き込みます。既存ソフトとの整合性は未確認です。
- 検索結果は ChatGPT に返されると、ローカルPCの外部へ送信されます。データベース本体がローカルでも同じです。
- 個人情報検索は既定で無効です。有効化する前に、トンネル認証とワークスペース制限を確認してください。
- MCPツールからデータベースパスを指定することはできません。接続先は環境変数だけで決まります。
- 本番へ書き込む場合は、寺院管理ソフトとの同時更新とバックアップを確認してください。
- 読み取り専用接続でも `.ldb` ロックファイルが作成されることがあります。詳細は [docs/access-setup.md](docs/access-setup.md) を参照してください。
- 連絡先を返さない場合、サーバーは住所・電話番号をデータベースから取得しません。
- 金銭情報を ChatGPT に返すと、ローカルPCの外部へ送信されます。個人別の納付情報は初期状態で無効のままにしてください。
- MCPサーバー自体に利用者認証はありません。ループバックであることだけを理由に、利用者本人と判断しないでください。

## v0.4.0 からの更新

1. 稼働中のサーバーを止める必要がある場合は、利用者が停止します。
2. ソースを v0.5.0 に更新し、`uv sync` を実行します。
3. `.env` は自動では上書きしません。本番の読み書きを使う場合は `.env.example` を確認し、必要な値を `.env` に反映します。
4. `.\scripts\start.ps1` で再起動します。
5. ChatGPT の Plugins で Refresh し、`get_server_info` が `0.5.0` を返すことを確認します。
6. 書き込みは変更案の作成と `jiin-approve` のローカル承認のあとで実行されます。

既存の読み取り専用ツール、引数、読み取り専用接続は維持しています。

## ローカル承認

プロジェクトのディレクトリで実行します。CLI はカレントディレクトリの `.env` を読み込みます。`request-id` は `list` で表示された値に置き換えてください。

```powershell
uv run jiin-approve list
uv run jiin-approve show request-id
uv run jiin-approve approve request-id
uv run jiin-approve reject request-id
```

## v0.3.1 からの更新

1. 稼働中のサーバーを止める必要がある場合は、利用者が停止します。
2. ソースを v0.4.0 に更新し、`uv sync` を実行します。
3. `.env` は上書きしません。必要な金銭・統計フラグだけを追記します。
4. `.\scripts\start.ps1` で再起動します。
5. ChatGPT の Plugins で Refresh し、`get_server_info` が `0.4.0` を返すことを確認します。新しいツールを使うには Refresh が必要です。
6. Secure MCP Tunnel の再起動は、トンネル設定を変えていない限り不要です。

既存の20ツール、引数、環境変数、読み取り専用接続は維持しています。

## v0.4.0 へのロールバック

```powershell
git checkout e8c3c90
uv sync
```

プログラムを戻しても、データベースの内容は戻りません。データ復旧はバックアップからの独立作業です。

## v0.3.1 へのロールバック

```powershell
git checkout 75b2b4c
uv sync
```

作業ツリーに未コミットの変更がある場合は、先に退避してください。ロールバック後はサーバーを再起動し、ChatGPT の Plugins で Refresh してください。金銭機能を止めるだけであれば、`.env` の金銭・統計フラグを `false` に戻してサーバーを再起動してください。
