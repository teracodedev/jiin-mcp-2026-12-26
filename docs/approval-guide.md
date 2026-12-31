# 承認ガイド

AI が作成した変更案を、AI 自身の判断だけで確定できないようにしています。

## 初期の承認方式

承認方式は `local` のみです。ChatGPT からは変更要求の作成、確認、取消ができます。確定は Windows PC 上の CLI で行います。

次の方法だけでは承認済みと判断しません。

- MCP 引数の `confirmed=true` や `approved=true`
- AI が生成した「承認します」という文字列
- AI が取得できる確認コード
- `readOnlyHint` などのツールアノテーション
- `request_id` の指定だけ

ChatGPT 側の操作確認や OAuth による本人確認がサーバー側で検証できるまでは、リモート確定を有効化しません。

## CLI

プロジェクトのディレクトリで実行します。CLI はカレントディレクトリの `.env` を読み込み、MCP サーバーと同じ変更要求ストアを参照します。PowerShell では設定済みの環境変数が `.env` より優先されます。

```powershell
uv run jiin-approve list
uv run jiin-approve show request-id
uv run jiin-approve approve request-id
uv run jiin-approve reject request-id
```

`request-id` は `list` で表示された値に置き換えてください。PowerShell では `<request-id>` のように山括弧を付けると実行できません。

`approve` は操作種別、対象、変更前後、注意事項、作成日時、有効期限、バックアップ準備状態を表示します。初期状態では承認を選びません。承認するには表示された `request_id` を入力します。未入力、不一致、タイムアウトでは書き込みません。

## 却下と取消

- 承認待ちの要求は `jiin-approve reject` または `cancel_change_request` で止められます。
- 取消は実行済み更新の取り消しではありません。
- 却下、取消、期限切れ、実行済みの要求は再実行できません。
- 承認後に内容を編集できません。修正する場合は新しい変更要求を作り、再承認します。
