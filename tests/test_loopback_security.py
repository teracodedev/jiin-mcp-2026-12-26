"""待ち受けホストとループバック制限のテスト。"""

from __future__ import annotations

import os
import socket
import subprocess
import sys
import time

import pytest

from jiin_mcp.config import ConfigError, Settings


@pytest.mark.parametrize("host", ["127.0.0.1", "localhost", "::1"])
def test_loopback_hosts_are_accepted(host: str) -> None:
    settings = Settings.from_env({"JIIN_MCP_HOST": host})
    assert settings.is_loopback


@pytest.mark.parametrize(
    "host",
    [
        "0.0.0.0",
        "::",
        "192.168.1.10",
        "10.0.0.1",
        "8.8.8.8",
        "example.com",
        "localhost.example.com",
        "127.0.0.2",
    ],
)
def test_non_loopback_hosts_are_rejected(host: str) -> None:
    with pytest.raises(ConfigError):
        Settings.from_env({"JIIN_MCP_HOST": host})


def test_empty_host_is_rejected() -> None:
    with pytest.raises(ConfigError):
        Settings.from_env({"JIIN_MCP_HOST": "  "})


def test_server_process_refuses_unspecified_host() -> None:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    env = {
        **os.environ,
        "JIIN_MCP_HOST": "0.0.0.0",
        "JIIN_MCP_PORT": str(port),
        "JIIN_DB_ENABLED": "false",
        "PYTHONUTF8": "1",
    }
    completed = subprocess.run(
        [sys.executable, "-m", "jiin_mcp.server"],
        env=env,
        capture_output=True,
        text=True,
        timeout=15,
        check=False,
    )
    assert completed.returncode != 0
    combined = f"{completed.stdout}\n{completed.stderr}"
    assert "0.0.0.0" not in combined or "起動" in combined or "ホスト" in combined
    with (
        pytest.raises(OSError),
        socket.create_connection(("127.0.0.1", port), timeout=0.3),
    ):
        pass


def test_server_starts_on_loopback() -> None:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    env = {
        **os.environ,
        "JIIN_MCP_HOST": "127.0.0.1",
        "JIIN_MCP_PORT": str(port),
        "JIIN_MCP_PATH": "/mcp",
        "JIIN_DB_ENABLED": "false",
        "PYTHONUTF8": "1",
    }
    process = subprocess.Popen(
        [sys.executable, "-m", "jiin_mcp.server"],
        env=env,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    try:
        deadline = time.monotonic() + 30
        while True:
            assert process.poll() is None
            try:
                with socket.create_connection(("127.0.0.1", port), timeout=0.5):
                    break
            except OSError:
                assert time.monotonic() < deadline
                time.sleep(0.2)
    finally:
        process.terminate()
        process.wait(timeout=10)
