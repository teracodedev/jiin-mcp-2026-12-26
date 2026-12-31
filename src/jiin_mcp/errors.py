"""検索処理向けの安全なエラー。個人情報やSQLは保持しない。"""

from dataclasses import dataclass

from jiin_mcp.database.exceptions import DatabaseError


# contextmanager が __traceback__ を設定するため frozen にしない。
@dataclass(eq=False)
class AppError(Exception):
    """MCP応答へ変換するアプリケーションエラー。"""

    error_code: str
    message: str

    def __str__(self) -> str:
        return self.message


ERROR_MESSAGES: dict[str, str] = {
    "SEARCH_DISABLED": "検索機能は現在無効です。",
    "MEMBER_SEARCH_DISABLED": "門徒情報の検索機能は現在無効です。",
    "DECEASED_SEARCH_DISABLED": "過去帳の検索機能は現在無効です。",
    "MEMORIAL_SEARCH_DISABLED": "年忌法要の検索機能は現在無効です。",
    "CONTACT_ACCESS_DENIED": "住所や電話番号へのアクセスは許可されていません。",
    "AUTHORIZATION_REQUIRED": "この操作には追加の権限が必要です。",
    "INVALID_SEARCH_CONDITION": "検索条件が不正です。",
    "SEARCH_CONDITION_REQUIRED": "検索条件を1つ以上指定してください。",
    "INVALID_DATE": "日付の形式が不正です。YYYY-MM-DD で指定してください。",
    "INVALID_YEAR": "年の指定が不正です。",
    "INVALID_MEMORIAL_YEAR": "回忌の指定が不正です。",
    "INVALID_LIMIT": "取得件数の指定が不正です。",
    "MEMBER_NOT_FOUND": "指定された門徒が見つかりません。",
    "HOUSEHOLD_NOT_FOUND": "指定された世帯が見つかりません。",
    "DECEASED_NOT_FOUND": "指定された故人が見つかりません。",
    "SCHEMA_MAPPING_ERROR": "データベース構造の対応付けを確認できません。",
    "UNSUPPORTED_FIELD": "この検索条件は現在のデータベースでは利用できません。",
    "DATABASE_ERROR": "データベース処理に失敗しました。",
    "QUERY_TIMEOUT": "検索処理がタイムアウトしました。",
    "INTERNAL_ERROR": "内部エラーが発生しました。",
    "FINANCE_DISABLED": "金銭情報の検索機能は現在無効です。",
    "TRANSACTION_DETAILS_DISABLED": "世帯別の入出金明細は現在無効です。",
    "MEMBERSHIP_FEES_DISABLED": "護持会費の検索機能は現在無効です。",
    "CEMETERY_DISABLED": "墓地情報の検索機能は現在無効です。",
    "CEMETERY_FEES_DISABLED": "墓地管理費の検索機能は現在無効です。",
    "STATISTICS_DISABLED": "統計機能は現在無効です。",
    "PAYMENT_DETAILS_DISABLED": "個人・世帯別の納付状況は現在無効です。",
    "UNPAID_DETAILS_DISABLED": "未納者の個別情報は現在無効です。",
    "FEE_CATEGORY_NOT_CONFIGURED": "費目が設定されていません。",
    "FISCAL_YEAR_NOT_CONFIGURED": "会計年度の開始月が設定されていません。",
    "INVALID_FISCAL_YEAR": "会計年度の指定が不正です。",
    "INVALID_DATE_RANGE": "日付の範囲が不正です。",
    "INVALID_STATISTICS_METRIC": "統計項目の指定が不正です。",
    "CEMETERY_NOT_FOUND": "指定された墓地が見つかりません。",
    "CATEGORY_NOT_FOUND": "指定された費目が見つかりません。",
    "INSUFFICIENT_INFORMATION": "判定に必要な情報が不足しています。",
    "UNSUPPORTED_FEATURE": "この機能は現在のデータベースでは利用できません。",
    "WRITE_DISABLED": "書き込み機能は現在無効です。",
    "WRITE_MODE_INVALID": "書き込みモードが不正です。",
    "OPERATION_DISABLED": "この登録・更新機能は現在無効です。",
    "OPERATION_NOT_VERIFIED": "この機能は既存ソフトとの整合性が未確認のため実行できません。",
    "PRODUCTION_WRITE_NOT_ALLOWED": "本番データベースへの書き込みは許可されていません。",
    "APPROVAL_REQUIRED": "この変更要求はまだ承認されていません。",
    "APPROVAL_REJECTED": "この変更要求は却下されています。",
    "REQUEST_NOT_FOUND": "指定された変更要求が見つかりません。",
    "REQUEST_EXPIRED": "変更要求の有効期限が切れています。",
    "REQUEST_ALREADY_EXECUTED": "この変更要求は既に処理済みです。",
    "REQUEST_CANCELLED": "この変更要求は取り消されています。",
    "WRITE_CONFLICT": (
        "変更要求の作成後に対象データが更新されています。最新の情報を確認してください。"
    ),
    "DUPLICATE_CANDIDATE": "重複の可能性があるため、内容を確認してください。",
    "INVALID_INPUT": "入力内容が不正です。",
    "INVALID_TARGET": "指定された対象が見つからないか、操作できません。",
    "INVALID_MASTER_ID": "指定されたマスターIDは存在しません。",
    "REQUIRED_FIELD_MISSING": "必須項目が不足しています。",
    "FIELD_TOO_LONG": "入力値が最大文字数を超えています。",
    "UNSUPPORTED_CHARACTER": "保存できない文字が含まれています。",
    "INVALID_AMOUNT": "金額の指定が不正です。",
    "INVALID_PAYMENT_YEAR": "納付対象年度の指定が不正です。",
    "BACKUP_REQUIRED": "書き込み前のバックアップが必要です。",
    "BACKUP_FAILED": "バックアップの作成に失敗しました。",
    "BACKUP_VERIFICATION_FAILED": "バックアップの整合性を確認できませんでした。",
    "TRANSACTION_FAILED": "登録・更新処理に失敗しました。",
    "ROLLBACK_FAILED": "ロールバックに失敗しました。変更内容を確認してください。",
    "VERIFICATION_FAILED": "登録・更新後の確認に失敗しました。",
    "COMMIT_STATUS_UNKNOWN": (
        "登録結果を確定できません。再実行せず、既存データを確認してください。"
    ),
    "AUDIT_LOG_FAILED": "監査ログを保存できないため、書き込みを開始できません。",
    "PREVIEW_ONLY": "この機能はプレビューのみ利用できます。",
    "RATE_LIMITED": "変更要求の作成が集中しています。しばらくしてから再試行してください。",
    "DATABASE_LOCKED": "データベースがロックされているため処理できません。",
}


def app_error(error_code: str, message: str | None = None) -> AppError:
    return AppError(error_code, message or ERROR_MESSAGES[error_code])


def from_database_error(exc: DatabaseError) -> AppError:
    mapping = {
        "TIMEOUT": "QUERY_TIMEOUT",
        "DATABASE_DISABLED": "DATABASE_ERROR",
        "DATABASE_NOT_CONFIGURED": "DATABASE_ERROR",
        "CONNECTION_FAILED": "DATABASE_ERROR",
        "READ_ONLY_NOT_VERIFIED": "DATABASE_ERROR",
        "DATABASE_LOCKED": "DATABASE_LOCKED",
        "DRIVER_NOT_FOUND": "DATABASE_ERROR",
        "DRIVER_INCOMPATIBLE": "DATABASE_ERROR",
        "PERMISSION_DENIED": "DATABASE_ERROR",
        "PASSWORD_REQUIRED": "DATABASE_ERROR",
        "INVALID_DATABASE": "DATABASE_ERROR",
        "INVALID_FILE_FORMAT": "DATABASE_ERROR",
        "DATABASE_NOT_FOUND": "DATABASE_ERROR",
        "NETWORK_PATH_NOT_ALLOWED": "DATABASE_ERROR",
        "UNSUPPORTED_FEATURE": "SCHEMA_MAPPING_ERROR",
        "TABLE_NOT_FOUND": "SCHEMA_MAPPING_ERROR",
        "INTERNAL_ERROR": "INTERNAL_ERROR",
    }
    code = mapping.get(exc.error_code, "DATABASE_ERROR")
    if code == "QUERY_TIMEOUT":
        return app_error("QUERY_TIMEOUT")
    if code == "SCHEMA_MAPPING_ERROR":
        return app_error("SCHEMA_MAPPING_ERROR")
    if code == "INTERNAL_ERROR":
        return app_error("INTERNAL_ERROR")
    if code == "DATABASE_LOCKED":
        return AppError("DATABASE_LOCKED", "データベースがロックされているため処理できません。")
    return app_error("DATABASE_ERROR")
