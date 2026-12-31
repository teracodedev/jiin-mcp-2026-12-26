"""変更要求のローカル承認CLI。"""

from __future__ import annotations

import argparse
import json
import sys
from typing import Any

from jiin_mcp.config import ConfigError, Settings, load_env_file
from jiin_mcp.errors import AppError
from jiin_mcp.logging_config import configure_logging
from jiin_mcp.services import approval_service


def _print(payload: Any) -> None:
    print(json.dumps(payload, ensure_ascii=False, indent=2, default=str))


def _confirm(request_id: str, timeout_seconds: int) -> str | None:
    print("承認する場合は次の request_id を入力してください。")
    print(request_id)
    print(f"{timeout_seconds}秒以内に入力がない場合は承認しません。")
    if sys.stdin is None or not sys.stdin.isatty():
        line = sys.stdin.readline() if sys.stdin is not None else ""
        return line.strip() or None
    try:
        import msvcrt
        import time

        started = time.monotonic()
        chars: list[str] = []
        while True:
            if msvcrt.kbhit():
                ch = msvcrt.getwch()
                if ch in {"\r", "\n"}:
                    print()
                    return "".join(chars).strip() or None
                if ch == "\003":
                    raise KeyboardInterrupt
                chars.append(ch)
                print(ch, end="", flush=True)
            if time.monotonic() - started >= timeout_seconds:
                print()
                return None
            time.sleep(0.05)
    except Exception:
        try:
            return input("> ").strip() or None
        except EOFError:
            return None


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Jiin MCP 変更要求のローカル承認")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("list", help="承認待ちの変更要求一覧")
    show = sub.add_parser("show", help="変更要求の詳細")
    show.add_argument("request_id")
    approve = sub.add_parser("approve", help="変更要求を承認して実行")
    approve.add_argument("request_id")
    approve.add_argument("--confirm", default=None, help=argparse.SUPPRESS)
    approve.add_argument("--timeout", type=int, default=60)
    reject = sub.add_parser("reject", help="変更要求を却下")
    reject.add_argument("request_id")
    return parser


def main(argv: list[str] | None = None) -> int:
    configure_logging("INFO")
    parser = build_parser()
    args = parser.parse_args(argv)
    load_env_file()
    try:
        settings = Settings.from_env()
    except ConfigError as exc:
        print(str(exc), file=sys.stderr)
        return 2
    try:
        if args.command == "list":
            _print({"status": "ok", "data": approval_service.list_pending(settings)})
            return 0
        if args.command == "show":
            _print(
                {"status": "ok", "data": approval_service.show_request(settings, args.request_id)}
            )
            return 0
        if args.command == "reject":
            _print(
                {"status": "ok", "data": approval_service.reject_request(settings, args.request_id)}
            )
            return 0
        if args.command == "approve":
            preview = approval_service.show_request(settings, args.request_id)
            _print({"status": "ok", "data": preview})
            confirmation = args.confirm
            if confirmation is None:
                confirmation = _confirm(args.request_id, args.timeout)
            result = approval_service.approve_request(
                settings, args.request_id, confirmation, execute=True
            )
            _print({"status": "ok", "data": result})
            return 0
    except AppError as exc:
        _print({"status": "error", "error_code": exc.error_code, "message": exc.message})
        return 1
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
