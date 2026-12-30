"""データベース処理のエラー。ODBCの原文は保持しない。"""

from dataclasses import dataclass


# contextmanager が __traceback__ を設定するため frozen にしない。
@dataclass(eq=False)
class DatabaseError(Exception):
    """MCP応答へ変換する、安全なデータベースエラー。"""

    error_code: str
    message: str

    def __str__(self) -> str:
        return self.message


ERROR_MESSAGES: dict[str, str] = {
    "DATABASE_DISABLED": "Accessデータベース接続は無効です。",
    "DATABASE_NOT_CONFIGURED": "データベースパスが設定されていません。",
    "DATABASE_NOT_FOUND": "指定されたデータベースファイルが見つかりません。",
    "INVALID_FILE_FORMAT": "接続対象は .mdb 形式のみです。",
    "INVALID_DATABASE": "指定されたファイルは有効な Microsoft Access の .mdb ではありません。",
    "DRIVER_NOT_FOUND": "Access ODBCドライバーが見つかりません。",
    "DRIVER_INCOMPATIBLE": "PythonとAccess ODBCドライバーのアーキテクチャが一致しません。",
    "CONNECTION_FAILED": "Accessデータベースへの接続に失敗しました。",
    "READ_ONLY_NOT_VERIFIED": "読み取り専用接続であることを確認できませんでした。",
    "DATABASE_LOCKED": "データベースがロックされているため接続できません。",
    "PASSWORD_REQUIRED": "データベースがパスワードで保護されています。",
    "PERMISSION_DENIED": "データベースファイルへのアクセス権限がありません。",
    "TABLE_NOT_FOUND": "指定されたテーブルが見つかりません。",
    "INVALID_TABLE_NAME": "テーブル名が不正です。",
    "UNSUPPORTED_FEATURE": "この機能は現在のドライバーでは利用できません。",
    "COUNT_DISABLED": "レコード件数の取得は無効です。",
    "TIMEOUT": "データベース処理がタイムアウトしました。",
    "INTERNAL_ERROR": "内部エラーが発生しました。",
    "NETWORK_PATH_NOT_ALLOWED": "ネットワークパスは接続対象外です。",
}


def database_error(error_code: str, message: str | None = None) -> DatabaseError:
    return DatabaseError(error_code, message or ERROR_MESSAGES[error_code])
