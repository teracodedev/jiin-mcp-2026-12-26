"""環境変数から読み込むサーバー設定。"""

import ipaddress
import os
from collections.abc import Mapping
from dataclasses import dataclass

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


class ConfigError(ValueError):
    """設定値が不正な場合のエラー。"""


def parse_bool(value: str, name: str) -> bool:
    normalized = value.strip().lower()
    if normalized in TRUE_VALUES:
        return True
    if normalized in FALSE_VALUES:
        return False
    raise ConfigError(f"{name} には true または false を指定してください。")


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

    @property
    def is_loopback(self) -> bool:
        if self.host == "localhost":
            return True
        try:
            return ipaddress.ip_address(self.host).is_loopback
        except ValueError:
            return False

    @classmethod
    def from_env(cls, env: Mapping[str, str] | None = None) -> Settings:
        env = os.environ if env is None else env
        default = cls()

        host = env.get("JIIN_MCP_HOST", default.host).strip()
        if not host:
            raise ConfigError("JIIN_MCP_HOST を空にすることはできません。")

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
        )
