"""環境変数から読み込むサーバー設定。"""

import ipaddress
import os
import socket
from collections.abc import Mapping
from dataclasses import dataclass
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

LOG_LEVELS = ("DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL")
TRUE_VALUES = frozenset({"1", "true", "yes", "on"})
FALSE_VALUES = frozenset({"0", "false", "no", "off"})
ALLOWED_DB_DRIVERS = (
    "Microsoft Access Driver (*.mdb)",
    "Microsoft Access Driver (*.mdb, *.accdb)",
)
DEFAULT_DB_TIMEOUT = 10
MIN_DB_TIMEOUT = 1
MAX_DB_TIMEOUT = 120
DEFAULT_SEARCH_LIMIT = 10
DEFAULT_SEARCH_MAX_LIMIT = 50
HARD_SEARCH_MAX_LIMIT = 50
DEFAULT_SEARCH_MAX_OFFSET = 500
DEFAULT_QUERY_TIMEOUT = 10
DEFAULT_MEMORIAL_YEARS = (1, 3, 7, 13, 17, 25, 33, 50)
LEAP_DAY_POLICIES = ("review", "feb28", "mar01")
DEFAULT_TIMEZONE = "Asia/Tokyo"
ALLOWED_BIND_HOSTS = frozenset({"127.0.0.1", "localhost", "::1"})
INTERNAL_MEMORIAL_BATCH_SIZE = 100


class ConfigError(ValueError):
    """設定値が不正な場合のエラー。"""


def parse_bool(value: str, name: str) -> bool:
    normalized = value.strip().lower()
    if normalized in TRUE_VALUES:
        return True
    if normalized in FALSE_VALUES:
        return False
    raise ConfigError(f"{name} には true または false を指定してください。")


def parse_int(value: str, name: str, minimum: int, maximum: int) -> int:
    try:
        parsed = int(value.strip())
    except ValueError:
        raise ConfigError(f"{name} には整数を指定してください。") from None
    if not minimum <= parsed <= maximum:
        raise ConfigError(f"{name} には {minimum}〜{maximum} の値を指定してください。")
    return parsed


def validate_bind_host(host: str) -> str:
    """ループバック以外の待ち受けを拒否する。名前解決で外部へ向かう設定も拒否する。"""
    normalized = host.strip()
    if not normalized:
        raise ConfigError("JIIN_MCP_HOST を空にすることはできません。")
    lowered = normalized.lower()
    if lowered == "localhost":
        _assert_localhost_is_loopback()
        return "localhost"
    candidate = (
        normalized[1:-1] if normalized.startswith("[") and normalized.endswith("]") else normalized
    )
    try:
        address = ipaddress.ip_address(candidate)
    except ValueError:
        raise ConfigError(
            "JIIN_MCP_HOST には 127.0.0.1、localhost、::1 のいずれかを指定してください。"
        ) from None
    if address == ipaddress.ip_address("127.0.0.1"):
        return "127.0.0.1"
    if address == ipaddress.ip_address("::1"):
        return "::1"
    raise ConfigError("JIIN_MCP_HOST には 127.0.0.1、localhost、::1 のいずれかを指定してください。")


def _assert_localhost_is_loopback() -> None:
    try:
        results = socket.getaddrinfo("localhost", None)
    except OSError:
        raise ConfigError("localhost の名前解決に失敗したため起動を中止しました。") from None
    if not results:
        raise ConfigError("localhost の名前解決に失敗したため起動を中止しました。")
    for item in results:
        resolved = item[4][0]
        try:
            address = ipaddress.ip_address(resolved)
        except ValueError:
            raise ConfigError(
                "localhost がループバック以外を指しているため起動を中止しました。"
            ) from None
        if not address.is_loopback:
            raise ConfigError("localhost がループバック以外を指しているため起動を中止しました。")


def parse_memorial_years(value: str) -> tuple[int, ...]:
    parts = [part.strip() for part in value.split(",") if part.strip()]
    if not parts:
        raise ConfigError("JIIN_MEMORIAL_YEARS には1つ以上の回忌を指定してください。")
    years: list[int] = []
    for part in parts:
        try:
            year = int(part)
        except ValueError:
            raise ConfigError(
                "JIIN_MEMORIAL_YEARS には整数の回忌をカンマ区切りで指定してください。"
            ) from None
        if year < 1 or year > 100:
            raise ConfigError("JIIN_MEMORIAL_YEARS の回忌は 1〜100 です。")
        if year not in years:
            years.append(year)
    return tuple(years)


@dataclass(frozen=True)
class Settings:
    host: str = "127.0.0.1"
    port: int = 8000
    path: str = "/mcp"
    log_level: str = "INFO"
    db_enabled: bool = False
    db_path: str = ""
    db_driver: str = "auto"
    db_timeout: int = DEFAULT_DB_TIMEOUT
    db_allow_counts: bool = False
    search_enabled: bool = False
    member_search_enabled: bool = False
    deceased_search_enabled: bool = False
    memorial_search_enabled: bool = False
    allow_contact_details: bool = False
    search_default_limit: int = DEFAULT_SEARCH_LIMIT
    search_max_limit: int = DEFAULT_SEARCH_MAX_LIMIT
    search_max_offset: int = DEFAULT_SEARCH_MAX_OFFSET
    query_timeout: int = DEFAULT_QUERY_TIMEOUT
    timezone: str = DEFAULT_TIMEZONE
    memorial_years: tuple[int, ...] = DEFAULT_MEMORIAL_YEARS
    memorial_leap_day: str = "review"

    @property
    def is_loopback(self) -> bool:
        try:
            validate_bind_host(self.host)
        except ConfigError:
            return False
        return True

    @property
    def member_search_available(self) -> bool:
        return self.search_enabled and self.member_search_enabled

    @property
    def deceased_search_available(self) -> bool:
        return self.search_enabled and self.deceased_search_enabled

    @property
    def memorial_search_available(self) -> bool:
        return self.search_enabled and self.memorial_search_enabled

    @classmethod
    def from_env(cls, env: Mapping[str, str] | None = None) -> Settings:
        env = os.environ if env is None else env
        default = cls()

        host = validate_bind_host(env.get("JIIN_MCP_HOST", default.host))

        raw_port = env.get("JIIN_MCP_PORT", str(default.port)).strip()
        try:
            port = int(raw_port)
        except ValueError:
            raise ConfigError("JIIN_MCP_PORT には整数を指定してください。") from None
        if not 1 <= port <= 65535:
            raise ConfigError("JIIN_MCP_PORT には 1〜65535 の値を指定してください。")

        path = env.get("JIIN_MCP_PATH", default.path).strip()
        if not path.startswith("/") or any(c.isspace() for c in path):
            raise ConfigError("JIIN_MCP_PATH は / で始まる空白なしのパスを指定してください。")

        log_level = env.get("JIIN_MCP_LOG_LEVEL", default.log_level).strip().upper()
        if log_level not in LOG_LEVELS:
            raise ConfigError(f"JIIN_MCP_LOG_LEVEL は {', '.join(LOG_LEVELS)} のいずれかです。")

        db_enabled = parse_bool(env.get("JIIN_DB_ENABLED", "false"), "JIIN_DB_ENABLED")
        db_path = env.get("JIIN_DB_PATH", default.db_path).strip()
        db_driver = env.get("JIIN_DB_DRIVER", default.db_driver).strip() or "auto"
        if db_driver != "auto" and db_driver not in ALLOWED_DB_DRIVERS:
            raise ConfigError(
                "JIIN_DB_DRIVER には auto、"
                "Microsoft Access Driver (*.mdb)、"
                "Microsoft Access Driver (*.mdb, *.accdb) のいずれかを指定してください。"
            )

        raw_timeout = env.get("JIIN_DB_TIMEOUT", str(default.db_timeout)).strip()
        try:
            db_timeout = int(raw_timeout)
        except ValueError:
            raise ConfigError("JIIN_DB_TIMEOUT には整数を指定してください。") from None
        if not MIN_DB_TIMEOUT <= db_timeout <= MAX_DB_TIMEOUT:
            raise ConfigError(
                f"JIIN_DB_TIMEOUT には {MIN_DB_TIMEOUT}〜{MAX_DB_TIMEOUT} の値を指定してください。"
            )

        db_allow_counts = parse_bool(
            env.get("JIIN_DB_ALLOW_COUNTS", "false"), "JIIN_DB_ALLOW_COUNTS"
        )

        search_enabled = parse_bool(env.get("JIIN_SEARCH_ENABLED", "false"), "JIIN_SEARCH_ENABLED")
        member_search_enabled = parse_bool(
            env.get("JIIN_MEMBER_SEARCH_ENABLED", "false"), "JIIN_MEMBER_SEARCH_ENABLED"
        )
        deceased_search_enabled = parse_bool(
            env.get("JIIN_DECEASED_SEARCH_ENABLED", "false"), "JIIN_DECEASED_SEARCH_ENABLED"
        )
        memorial_search_enabled = parse_bool(
            env.get("JIIN_MEMORIAL_SEARCH_ENABLED", "false"), "JIIN_MEMORIAL_SEARCH_ENABLED"
        )
        allow_contact_details = parse_bool(
            env.get("JIIN_ALLOW_CONTACT_DETAILS", "false"), "JIIN_ALLOW_CONTACT_DETAILS"
        )
        search_default_limit = parse_int(
            env.get("JIIN_SEARCH_DEFAULT_LIMIT", str(default.search_default_limit)),
            "JIIN_SEARCH_DEFAULT_LIMIT",
            1,
            HARD_SEARCH_MAX_LIMIT,
        )
        search_max_limit = parse_int(
            env.get("JIIN_SEARCH_MAX_LIMIT", str(default.search_max_limit)),
            "JIIN_SEARCH_MAX_LIMIT",
            1,
            HARD_SEARCH_MAX_LIMIT,
        )
        if search_default_limit > search_max_limit:
            raise ConfigError(
                "JIIN_SEARCH_DEFAULT_LIMIT は JIIN_SEARCH_MAX_LIMIT 以下にしてください。"
            )
        search_max_offset = parse_int(
            env.get("JIIN_SEARCH_MAX_OFFSET", str(default.search_max_offset)),
            "JIIN_SEARCH_MAX_OFFSET",
            0,
            5000,
        )
        query_timeout = parse_int(
            env.get("JIIN_QUERY_TIMEOUT", str(default.query_timeout)),
            "JIIN_QUERY_TIMEOUT",
            MIN_DB_TIMEOUT,
            MAX_DB_TIMEOUT,
        )
        timezone = env.get("JIIN_TIMEZONE", default.timezone).strip() or DEFAULT_TIMEZONE
        try:
            ZoneInfo(timezone)
        except ZoneInfoNotFoundError:
            if timezone not in {"Asia/Tokyo", "Japan"}:
                raise ConfigError(
                    "JIIN_TIMEZONE には有効なタイムゾーンを指定してください。"
                ) from None

        memorial_years = parse_memorial_years(
            env.get("JIIN_MEMORIAL_YEARS", ",".join(str(year) for year in DEFAULT_MEMORIAL_YEARS))
        )
        memorial_leap_day = env.get("JIIN_MEMORIAL_LEAP_DAY", default.memorial_leap_day).strip()
        if memorial_leap_day not in LEAP_DAY_POLICIES:
            raise ConfigError("JIIN_MEMORIAL_LEAP_DAY は review、feb28、mar01 のいずれかです。")

        return cls(
            host=host,
            port=port,
            path=path,
            log_level=log_level,
            db_enabled=db_enabled,
            db_path=db_path,
            db_driver=db_driver,
            db_timeout=db_timeout,
            db_allow_counts=db_allow_counts,
            search_enabled=search_enabled,
            member_search_enabled=member_search_enabled,
            deceased_search_enabled=deceased_search_enabled,
            memorial_search_enabled=memorial_search_enabled,
            allow_contact_details=allow_contact_details,
            search_default_limit=search_default_limit,
            search_max_limit=search_max_limit,
            search_max_offset=search_max_offset,
            query_timeout=query_timeout,
            timezone=timezone,
            memorial_years=memorial_years,
            memorial_leap_day=memorial_leap_day,
        )
