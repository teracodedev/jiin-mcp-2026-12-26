"""環境変数から読み込むサーバー設定。"""

import ipaddress
import os
from collections.abc import Mapping
from dataclasses import dataclass

LOG_LEVELS = ("DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL")


class ConfigError(ValueError):
    """設定値が不正な場合のエラー。"""


@dataclass(frozen=True)
class Settings:
    host: str = "127.0.0.1"
    port: int = 8000
    path: str = "/mcp"
    log_level: str = "INFO"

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

        return cls(host=host, port=port, path=path, log_level=log_level)
