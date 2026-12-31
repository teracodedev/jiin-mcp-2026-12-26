"""書き込みのプロセス間直列化。"""

from __future__ import annotations

import os
import time
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

from jiin_mcp.config import Settings
from jiin_mcp.errors import app_error
from jiin_mcp.storage.paths import lock_path


@contextmanager
def exclusive_write_lock(settings: Settings, timeout: float = 10.0) -> Iterator[None]:
    path = lock_path(settings)
    path.parent.mkdir(parents=True, exist_ok=True)
    handle = path.open("a+b")
    started = time.monotonic()
    locked = False
    try:
        while True:
            try:
                if os.name == "nt":
                    import msvcrt

                    handle.seek(0)
                    msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
                else:
                    import fcntl

                    fcntl.flock(handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
                locked = True
                break
            except OSError:
                if time.monotonic() - started >= timeout:
                    raise app_error(
                        "TRANSACTION_FAILED",
                        "他の書き込み処理が実行中です。",
                    ) from None
                time.sleep(0.1)
        yield
    finally:
        if locked:
            try:
                if os.name == "nt":
                    import msvcrt

                    handle.seek(0)
                    msvcrt.locking(handle.fileno(), msvcrt.LK_UNLCK, 1)
                else:
                    import fcntl

                    fcntl.flock(handle.fileno(), fcntl.LOCK_UN)
            except OSError:
                pass
        handle.close()


def lock_file(settings: Settings) -> Path:
    return lock_path(settings)
