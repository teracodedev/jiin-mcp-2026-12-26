# Access データベース接続の設定

この文書は、Jiin MCP Server v0.2.0 で Microsoft Access の `.mdb` を読み取り専用で参照するための手順です。

## 対応形式

- 接続対象は `.mdb` のみです。
- 拡張子の大文字・小文字は区別しません。
- `.mdb` 以外のファイルは拒否します。
- 拡張子が `.mdb` でも、ファイル先頭が Jet データベースでない場合は拒否します。
- ネットワークパス（UNC パスおよびネットワークドライブ）は対象外です。
- ローカルファイルのみを対象とします。

ODBC ドライバーの正式名称に `*.accdb` が含まれる場合でも、アプリケーションは `.mdb` だけを開きます。

## 追加した MCP ツール

| ツール | 引数 | 戻り値の要点 |
| --- | --- | --- |
| `check_access_environment` | なし | Python のビット数、pyodbc、Access ドライバー、準備状況 |
| `check_database_connection` | なし | 接続可否、`.mdb`、読み取り専用、ドライバー名 |
| `get_database_overview` | なし | ファイルサイズ、テーブル数、ビュー数、リンクテーブル数、リレーション数 |
| `list_tables` | `name_filter`、`limit`、`offset` | テーブル名、種類、ローカルかリンクか、件数、続きの取得位置 |
| `describe_table` | `table_name` | カラム名、型、桁数、NULL、主キー、オートナンバー、インデックス有無 |
| `get_primary_keys` | `table_name` | 主キー名、構成カラム、複合キーの順序。主キーなしと未対応を区別 |
| `get_indexes` | `table_name` | インデックス名、カラム、一意性、主キーとの関係、昇順・降順 |
| `get_relationships` | `table_name`、`limit`、`offset` | 確認できたリレーションのみ。推測した関連は返しません |
| `get_table_count` | `table_name` | テーブル名と件数。`JIIN_DB_ALLOW_COUNTS=true` のときだけ利用可 |

成功時は `status: ok`、失敗時は `status: error` と `error_code` を返します。フルパス、接続文字列、パスワード、レコード内容は返しません。

## `.env` の設定

```powershell
Copy-Item .env.example .env
```

検証時の例です。本番データベースは指定しないでください。

```dotenv
JIIN_DB_ENABLED=true
JIIN_DB_PATH=C:\temple-verify\検証用コピー.mdb
JIIN_DB_DRIVER=auto
JIIN_DB_TIMEOUT=10
JIIN_DB_ALLOW_COUNTS=false
```

- 既定では Access 接続は無効です。
- パスはソースコードに書きません。
- 日本語や空白を含むパスを指定できます。
- MCP ツールの引数から接続先を変えることはできません。
- 書き込み可能に切り替える設定はありません。

## Python の 32bit / 64bit の確認

```powershell
uv run python -c "import struct, sys; print(sys.version); print(struct.calcsize('P') * 8)"
```

このプロジェクトは 64bit Python 3.15 を使います。ODBC ドライバーも同じビット数である必要があります。

## Access ODBC ドライバーの確認

```powershell
.\scripts\check_access.ps1
```

または:

```powershell
Get-OdbcDriver | Where-Object { $_.Name -like '*Access*' }
uv run python -c "import pyodbc; print([d for d in pyodbc.drivers() if 'Access Driver' in d])"
```

検出対象は次の2つです。

- `Microsoft Access Driver (*.mdb)`
- `Microsoft Access Driver (*.mdb, *.accdb)`

`JIIN_DB_DRIVER=auto` のときは、この Python から見えるドライバーを上記の順で選びます。64bit Python からは、通常 64bit の ACE ドライバーだけが見えます。古い 32bit 専用ドライバーは 64bit Python からは使えません。

ドライバーが無い場合は、Microsoft の公式配布物を確認してください。

- Microsoft 365 Access Runtime: https://support.microsoft.com/access/download-and-install-microsoft-365-access-runtime
- Access Database Engine 2016 Redistributable は 2025-10-14 にサポートが終了しています。

Office や Access、既存の ODBC ドライバーを、許可なくアンインストールしたり入れ直したりしないでください。32bit Office が入っている環境へ 64bit ACE を追加すると、Office 側と競合することがあります。

## Office との互換性

- Python と ACE ドライバーのビット数を揃えてください。
- 既存の寺院管理ソフトが 32bit の場合でも、MCP サーバー側は 64bit Python と 64bit ドライバーの組み合わせで動作できます。ただし、同じ `.mdb` を同時に開く場合はロックの影響を受けます。
- Access アプリケーションを自動起動する処理は入れていません。

## 古い `.mdb` との互換性

対象は Jet 形式の `.mdb` です。ACE ドライバーは多くの `.mdb` を開けますが、非常に古い形式や破損ファイルは開けないことがあります。その場合はエラーを返し、形式変換は行いません。

## 検証用データベースの安全な準備

1. 寺院管理ソフトを終了します。
2. `.ldb` ロックファイルが残っていないことを確認します。残っている場合は、他の利用者が開いていないかを確認します。
3. 本番ファイルを、検証専用フォルダーへコピーします。稼働中のファイルはコピーしません。
4. 可能であれば、検証用 `.mdb` 自体を読み取り専用属性にします。ただし、共有利用ではフォルダーに書き込み権限が必要になることがあります。
5. `.env` の `JIIN_DB_PATH` に、そのコピーのパスだけを書きます。
6. PC 内の全ドライブを検索して本番ファイルを探すことはしません。

このリポジトリの `data/` は Git 管理外です。検証用ファイルを置く場合も Git に登録しないでください。

## 読み取り専用接続の仕組みと限界

接続時には次を同時に使います。

- 接続文字列の `READONLY=1`
- 接続文字列の `EXCLUSIVE=0`（寺院管理ソフトを排他ロックしない）
- pyodbc の `readonly=True`
- 接続後の `SQL_DATA_SOURCE_READ_ONLY` による確認

確認できない場合はエラーにし、書き込み可能な接続へは切り替えません。

限界:

- ODBC の読み取り専用設定だけを、完全な安全性の保証とはみなしません。
- Microsoft の古い Access ドライバー資料では、`SQL_ATTR_ACCESS_MODE` だけでは更新を防げない場合があるとされています。そのため、ドライバー固有の `READONLY=1` と接続後確認を組み合わせています。
- Windows のファイル権限による保護も併用してください。
- 任意 SQL を実行するツールはありません。件数取得だけ、許可テーブルに対する固定処理です。

## ロックファイル

`.mdb` を共有モードで開くと、同じフォルダーに `.ldb` が作られることがあります。読み取り専用接続でも発生し得ます。最後の接続が閉じると、通常は削除されます。

接続を不必要に維持しないよう、各ツールの処理後に接続を閉じます。ODBC の接続プールは無効化しています。

フォルダーが読み取り専用だと、ロックファイルを作れず接続に失敗することがあります。

## リンクテーブル

- 一覧では、リンクテーブルかどうかを判別できる範囲で返します。
- リンク先のパスや接続文字列は返しません。
- リンク先の外部データベースは開きません。
- 構造取得と件数取得は、ローカルの通常テーブルに限定します。

## 主キーとリレーション

この環境の Access ODBC ドライバーでは、`SQLPrimaryKeys` と `SQLForeignKeys` は利用できませんでした。

- 主キーとリレーションは、DAO を読み取り専用で開いて取得します。
- Access アプリケーションは起動しません。
- DAO が使えない場合は、未対応として理由を返します。
- カラム名が同じという理由だけで、リレーションを推測しません。

## 起動と確認

```powershell
.\scripts\start.ps1
```

別の PowerShell で:

```powershell
uv run fastmcp call http://127.0.0.1:8000/mcp check_access_environment --auth none
uv run fastmcp call http://127.0.0.1:8000/mcp check_database_connection --auth none
uv run fastmcp call http://127.0.0.1:8000/mcp get_database_overview --auth none
uv run fastmcp call http://127.0.0.1:8000/mcp list_tables --auth none
```

ChatGPT 側では、サーバー再起動後に Plugins の Refresh を実行し、新しいツールを認識させてください。

## テスト

通常のテストはモックを使い、実データベースがなくても実行できます。

```powershell
uv run pytest
```

実 `.mdb` を使うテストは、検証用ファイルを明示したときだけ実行します。

```powershell
$env:JIIN_TEST_MDB_PATH = "C:\temple-verify\検証用コピー.mdb"
uv run pytest tests/test_live_mdb.py
```

本番データベースに対する書き込みテストは行いません。

## トラブルシューティング

| 症状 | 確認すること |
| --- | --- |
| `DRIVER_NOT_FOUND` | Python と同じビット数の Access ドライバーがあるか |
| `DRIVER_INCOMPATIBLE` | 32bit Python と 64bit ドライバーが混在していないか |
| `INVALID_FILE_FORMAT` | `.mdb` 以外、または中身が Jet 形式でない |
| `PASSWORD_REQUIRED` | パスワード保護されている。解析や解除は行いません |
| `DATABASE_LOCKED` | 寺院管理ソフトが排他で開いていないか、`.ldb` を作れるか |
| `READ_ONLY_NOT_VERIFIED` | 読み取り専用を確認できていない。書き込み接続へは切り替えません |
| `COUNT_DISABLED` | 件数取得は既定で無効です |

## セキュリティ

- 既存データの保護を最優先します。
- 本番データベースへ自動接続しません。
- 個人情報、フルパス、接続文字列、ODBC の原文はログや応答に出しません。
- データベースファイルを Git や外部サービスへ上げません。
