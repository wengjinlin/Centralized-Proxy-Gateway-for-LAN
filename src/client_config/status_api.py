"""
Status and health check API endpoints.
"""

import logging
import time
from typing import Any, Dict, Optional

from fastapi import APIRouter, Response

logger = logging.getLogger(__name__)


def create_status_router(
    get_status_func=None,
    get_health_func=None,
    get_pac_func=None,
) -> APIRouter:
    """
    Create status API router.

    Args:
        get_status_func: Function to get service status
        get_health_func: Function to check health
        get_pac_func: Function to get PAC content

    Returns:
        FastAPI router
    """
    router = APIRouter(tags=["status"])

    @router.get("/health")
    async def health_check() -> Dict[str, Any]:
        """Health check endpoint."""
        if get_health_func:
            try:
                health = await get_health_func() if callable(get_health_func) else get_health_func
                if health is False:
                    return {"status": "unhealthy", "timestamp": time.time()}
            except Exception as e:
                logger.error(f"Health check failed: {e}")
                return {"status": "unhealthy", "error": str(e), "timestamp": time.time()}

        return {"status": "healthy", "timestamp": time.time()}

    @router.get("/status")
    async def get_status() -> Dict[str, Any]:
        """Get service status."""
        base_status = {
            "status": "running",
            "timestamp": time.time(),
            "uptime": None,
        }

        if get_status_func:
            try:
                custom_status = await get_status_func() if callable(get_status_func) else get_status_func
                if isinstance(custom_status, dict):
                    base_status.update(custom_status)
            except Exception as e:
                logger.error(f"Status check failed: {e}")
                base_status["error"] = str(e)

        return base_status

    @router.get("/pac")
    async def get_pac_file(response: Response) -> Response:
        """Get PAC auto-config file."""
        response.headers["Content-Type"] = "application/x-ns-proxy-autoconfig"

        if get_pac_func:
            try:
                pac_content = await get_pac_func() if callable(get_pac_func) else get_pac_func
                if pac_content:
                    return Response(
                        content=pac_content,
                        media_type="application/x-ns-proxy-autoconfig",
                    )
            except Exception as e:
                logger.error(f"PAC generation failed: {e}")

        # Default minimal PAC
        default_pac = """function FindProxyForURL(url, host) {
    return "DIRECT";
}
"""
        return Response(
            content=default_pac,
            media_type="application/x-ns-proxy-autoconfig",
        )

    @router.get("/")
    async def root() -> Dict[str, str]:
        """Root endpoint with basic info."""
        return {
            "service": "Proxy Gateway",
            "version": "0.1.0",
            "docs": "/docs",
        }

    return router
