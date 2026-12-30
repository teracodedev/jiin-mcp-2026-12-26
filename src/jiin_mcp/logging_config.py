"""ログ設定とMCPツール呼び出しの記録。"""

import logging
import time

from fastmcp.exceptions import NotFoundError, ToolError, ValidationError
from fastmcp.server.middleware import CallNext, Middleware, MiddlewareContext
from fastmcp.tools import ToolResult
from mcp_types import CallToolRequestParams

logger = logging.getLogger("jiin_mcp.tools")

_EXPECTED_ERRORS = (ToolError, ValidationError, NotFoundError)


def configure_logging(level: str) -> None:
    app_logger = logging.getLogger("jiin_mcp")
    app_logger.setLevel(level)
    if not app_logger.handlers:
        handler = logging.StreamHandler()
        handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s"))
        app_logger.addHandler(handler)


class ToolLoggingMiddleware(Middleware):
    """ツールの呼び出しと成否を記録する。引数・戻り値・例外メッセージは記録しない。"""

    async def on_call_tool(
        self,
        context: MiddlewareContext[CallToolRequestParams],
        call_next: CallNext[CallToolRequestParams, ToolResult],
    ) -> ToolResult:
        name = context.message.name[:100]
        started = time.perf_counter()
        logger.info("ツール呼び出し tool=%r", name)
        try:
            result = await call_next(context)
        except Exception as exc:
            level = logging.WARNING if isinstance(exc, _EXPECTED_ERRORS) else logging.ERROR
            logger.log(
                level,
                "ツール失敗 tool=%r error=%s elapsed_ms=%.1f",
                name,
                type(exc).__name__,
                _elapsed_ms(started),
            )
            raise

        error_code = _result_error_code(result)
        returned_count = _result_returned_count(result)
        if result.is_error or error_code:
            logger.warning(
                "ツール失敗 tool=%r error_code=%s elapsed_ms=%.1f",
                name,
                error_code or "TOOL_ERROR",
                _elapsed_ms(started),
            )
        else:
            logger.info(
                "ツール成功 tool=%r returned_count=%s elapsed_ms=%.1f",
                name,
                returned_count if returned_count is not None else "-",
                _elapsed_ms(started),
            )
        return result


def _result_error_code(result: ToolResult) -> str | None:
    content = result.structured_content
    if isinstance(content, dict) and content.get("status") == "error":
        code = content.get("error_code")
        if isinstance(code, str) and code:
            return code[:64]
    return None


def _result_returned_count(result: ToolResult) -> int | None:
    content = result.structured_content
    if not isinstance(content, dict) or content.get("status") != "ok":
        return None
    data = content.get("data")
    if isinstance(data, dict):
        count = data.get("returned_count")
        if isinstance(count, int):
            return count
    return None


def _elapsed_ms(started: float) -> float:
    return (time.perf_counter() - started) * 1000
