"""Unified server manager for HTTP, stdio, and unified (HTTP+MCP) transports."""

from __future__ import annotations

import os
from contextlib import AsyncExitStack, asynccontextmanager
from typing import TYPE_CHECKING, Any

import uvicorn

if TYPE_CHECKING:
    from collections.abc import AsyncIterator

    from fastapi import FastAPI
    from structlog.typing import FilteringBoundLogger


def create_unified_app() -> FastAPI:
    """Create the shared FastAPI host with a strictly guarded MCP mount."""
    from fastmcp.server.http import HostOriginGuardMiddleware
    from genefoundry_core.http_security import add_data_version_header

    from gencc_link.app import create_app
    from gencc_link.config import settings
    from gencc_link.mcp.facade import create_gencc_mcp

    fastapi_app = create_app()
    add_data_version_header(fastapi_app, lambda: settings.immutable_data.release_tag)
    fastapi_app.add_middleware(
        HostOriginGuardMiddleware,
        allowed_hosts=settings.allowed_hosts,
        allowed_origins=settings.allowed_origins,
        mode="strict",
    )
    mcp = create_gencc_mcp()
    mcp_asgi = mcp.http_app(
        path=settings.mcp_path,
        stateless_http=True,
        json_response=True,
        host_origin_protection=True,
        allowed_hosts=settings.allowed_hosts,
        allowed_origins=settings.allowed_origins,
    )

    original_lifespan = fastapi_app.router.lifespan_context

    @asynccontextmanager
    async def combined_lifespan(app: FastAPI) -> AsyncIterator[None]:
        async with AsyncExitStack() as stack:
            await stack.enter_async_context(original_lifespan(app))
            await stack.enter_async_context(mcp_asgi.router.lifespan_context(app))
            yield

    fastapi_app.router.lifespan_context = combined_lifespan
    fastapi_app.mount("/", mcp_asgi)
    return fastapi_app


class UnifiedServerManager:
    """Orchestrate startup of GenCC-Link in any transport mode."""

    def __init__(self, logger: FilteringBoundLogger | None = None) -> None:
        self.logger = logger
        self._uvicorn_server: uvicorn.Server | None = None

    # --- Transports -----------------------------------------------------

    async def start_unified_server(self, host: str, port: int) -> None:
        """Start FastAPI + MCP (streamable-http) on the same port.

        Uses ``mcp.http_app(path=...)`` (fastmcp 3.x) and composes its lifespan
        with the FastAPI lifespan so the MCP session manager starts and stops
        cleanly. See https://gofastmcp.com/integrations/fastapi.
        """
        if self.logger:
            self.logger.info("Starting unified server", host=host, port=port, mcp_path="/mcp")

        fastapi_app = create_unified_app()

        config = uvicorn.Config(
            app=fastapi_app, host=host, port=port, log_config=None, lifespan="on"
        )
        self._uvicorn_server = uvicorn.Server(config)
        await self._uvicorn_server.serve()

    async def start_http_only_server(self, host: str, port: int) -> None:
        """Start FastAPI only (no MCP)."""
        if self.logger:
            self.logger.info("Starting HTTP-only server", host=host, port=port)
        from gencc_link.app import app as fastapi_app

        config = uvicorn.Config(
            app=fastapi_app, host=host, port=port, log_config=None, lifespan="on"
        )
        self._uvicorn_server = uvicorn.Server(config)
        await self._uvicorn_server.serve()

    async def start_stdio_server(self) -> None:
        """Start the FastMCP stdio transport (for Claude Desktop)."""
        self._configure_stdio_environment()
        if self.logger:
            self.logger.info("Starting stdio MCP server")
        from gencc_link.mcp.facade import create_gencc_mcp

        mcp = create_gencc_mcp()
        # show_banner=False is critical: non-JSON bytes on stdout corrupt framing.
        await mcp.run_async(transport="stdio", show_banner=False)

    # --- Lifecycle ------------------------------------------------------

    async def shutdown(self) -> None:
        """Gracefully stop any running server."""
        if self._uvicorn_server is not None:
            self._uvicorn_server.should_exit = True
        if self.logger:
            self.logger.info("Shutdown complete")

    # --- Helpers --------------------------------------------------------

    @staticmethod
    def _configure_stdio_environment() -> None:
        """Suppress non-JSON output that would corrupt stdio MCP framing."""
        env_defaults: dict[str, Any] = {
            "PYTHONUNBUFFERED": "1",
            "GENCC_LINK_TRANSPORT": "stdio",
            "FASTMCP_DISABLE_BANNER": "1",
            "FASTMCP_NO_BANNER": "1",
            "FASTMCP_QUIET": "1",
            "NO_COLOR": "1",
            "FORCE_COLOR": "0",
            "TERM": "dumb",
            "PYTHONWARNINGS": "ignore",
        }
        for key, value in env_defaults.items():
            os.environ.setdefault(key, value)
