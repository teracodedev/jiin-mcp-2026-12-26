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

        if result.is_error:
            logger.warning("ツール失敗 tool=%r elapsed_ms=%.1f", name, _elapsed_ms(started))
        else:
            logger.info("ツール成功 tool=%r elapsed_ms=%.1f", name, _elapsed_ms(started))
        return result


def _elapsed_ms(started: float) -> float:
    return (time.perf_counter() - started) * 1000
