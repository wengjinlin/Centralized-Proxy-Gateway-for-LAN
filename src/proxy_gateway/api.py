"""
FastAPI Management API with Web UI integration.
"""

import logging
from typing import Any, Dict, List, Optional

from fastapi import Depends, FastAPI, HTTPException, Request, status
from fastapi.responses import HTMLResponse
from fastapi.security import APIKeyHeader
from pydantic import BaseModel

from proxy_gateway.config import Config, get_config
from proxy_gateway.connection_manager import get_connection_manager

logger = logging.getLogger(__name__)

# API Key authentication
api_key_header = APIKeyHeader(name="X-API-Key", auto_error=False)


def create_api_app(
    config: Config,
    api_key: Optional[str] = None,
    subscription_scheduler=None,
    node_selector=None,
    traffic_collector=None,
    alert_manager=None,
    rule_matcher=None,
) -> FastAPI:
    """
    Create FastAPI application.

    Args:
        config: Configuration
        api_key: Optional API key for authentication
        subscription_scheduler: Subscription scheduler instance
        node_selector: Node selector instance
        traffic_collector: Traffic collector instance
        alert_manager: Alert manager instance
        rule_matcher: Rule matcher instance

    Returns:
        FastAPI application
    """
    app = FastAPI(
        title="Proxy Gateway API",
        description="API for managing Proxy Gateway",
        version="0.1.0",
        docs_url="/docs",
        redoc_url="/redoc",
    )

    # Authentication dependency
    async def verify_api_key(request: Request, key: str = Depends(api_key_header)) -> str:
        """Verify API key if configured."""
        if not api_key:
            return "anonymous"

        if not key or key != api_key:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid API key",
            )
        return key

    # Request models
    class UpdateSubscriptionRequest(BaseModel):
        url: Optional[str] = None

    class SelectNodeRequest(BaseModel):
        node_name: str

    class UpdateConfigRequest(BaseModel):
        config: Dict[str, Any]

    # Health endpoints (no auth required)
    @app.get("/health")
    async def health_check() -> Dict[str, str]:
        """Health check endpoint."""
        return {"status": "healthy"}

    @app.get("/")
    async def root() -> Dict[str, str]:
        """Root endpoint."""
        return {
            "service": "Proxy Gateway",
            "version": "0.1.0",
            "docs": "/docs",
        }

    # Status endpoints
    @app.get("/api/status")
    async def get_status(_: str = Depends(verify_api_key)) -> Dict[str, Any]:
        """Get service status."""
        conn_manager = get_connection_manager()
        return {
            "status": "running",
            "connections": {
                "active": conn_manager.active_count,
                "available_slots": conn_manager.available_slots,
                "max": conn_manager.max_connections,
            },
        }

    # Subscription endpoints
    @app.get("/api/subscription")
    async def get_subscription_status(
        _: str = Depends(verify_api_key),
    ) -> Dict[str, Any]:
        """Get subscription status."""
        if not subscription_scheduler:
            raise HTTPException(status_code=503, detail="Subscription service not available")

        return {
            "url": subscription_scheduler._subscription_url,
            "last_update": subscription_scheduler.last_update.isoformat() if subscription_scheduler.last_update else None,
            "node_count": len(subscription_scheduler.nodes),
            "is_running": subscription_scheduler.is_running,
        }

    @app.post("/api/subscription/update")
    async def update_subscription(
        request: UpdateSubscriptionRequest,
        _: str = Depends(verify_api_key),
    ) -> Dict[str, Any]:
        """Trigger subscription update."""
        if not subscription_scheduler:
            raise HTTPException(status_code=503, detail="Subscription service not available")

        nodes = await subscription_scheduler.update(request.url)
        return {
            "success": True,
            "node_count": len(nodes),
            "last_update": subscription_scheduler.last_update.isoformat() if subscription_scheduler.last_update else None,
        }

    # Node endpoints
    @app.get("/api/nodes")
    async def list_nodes(_: str = Depends(verify_api_key)) -> List[Dict[str, Any]]:
        """List available proxy nodes."""
        if not node_selector:
            raise HTTPException(status_code=503, detail="Node selector not available")

        nodes = []
        for node in node_selector.nodes:
            node_info = {
                "name": node.name,
                "type": node.type.value,
                "server": node.server,
                "port": node.port,
                "available": node.available,
                "latency": node.latency,
            }
            nodes.append(node_info)

        return nodes

    @app.post("/api/nodes/select")
    async def select_node(
        request: SelectNodeRequest,
        _: str = Depends(verify_api_key),
    ) -> Dict[str, Any]:
        """Select a node (for manual mode)."""
        if not node_selector:
            raise HTTPException(status_code=503, detail="Node selector not available")

        from proxy_gateway.node_selector.manual import ManualNodeSelector
        if isinstance(node_selector, ManualNodeSelector):
            node_selector.set_default_node(request.node_name)
            return {"success": True, "selected": request.node_name}
        else:
            raise HTTPException(status_code=400, detail="Node selector is not in manual mode")

    @app.post("/api/nodes/test")
    async def test_nodes(_: str = Depends(verify_api_key)) -> Dict[str, Any]:
        """Test latency for all nodes."""
        if not node_selector:
            raise HTTPException(status_code=503, detail="Node selector not available")

        from proxy_gateway.node_selector.auto import AutoNodeSelector
        if isinstance(node_selector, AutoNodeSelector):
            results = await node_selector.test_all_latencies()
            return {"success": True, "latencies": results}
        else:
            raise HTTPException(status_code=400, detail="Node selector is not in auto mode")

    # Traffic endpoints
    @app.get("/api/traffic")
    async def get_traffic_stats(
        client_ip: Optional[str] = None,
        _: str = Depends(verify_api_key),
    ) -> Dict[str, Any]:
        """Get traffic statistics."""
        if not traffic_collector:
            raise HTTPException(status_code=503, detail="Traffic collector not available")

        if client_ip:
            stats = traffic_collector.get_client_stats(client_ip)
            return {"client": client_ip, "stats": stats.to_dict() if stats else None}
        else:
            return traffic_collector.get_summary()

    @app.get("/api/traffic/hourly")
    async def get_hourly_traffic(
        hours: int = 24,
        _: str = Depends(verify_api_key),
    ) -> Dict[str, Any]:
        """Get hourly traffic stats."""
        if not traffic_collector:
            raise HTTPException(status_code=503, detail="Traffic collector not available")

        return traffic_collector.get_hourly_stats(hours)

    @app.get("/api/traffic/daily")
    async def get_daily_traffic(
        days: int = 7,
        _: str = Depends(verify_api_key),
    ) -> Dict[str, Any]:
        """Get daily traffic stats."""
        if not traffic_collector:
            raise HTTPException(status_code=503, detail="Traffic collector not available")

        return traffic_collector.get_daily_stats(days)

    # Connection endpoints
    @app.get("/api/connections")
    async def get_connections(_: str = Depends(verify_api_key)) -> List[Dict[str, Any]]:
        """Get active connections."""
        conn_manager = get_connection_manager()
        connections = conn_manager.get_all_connections()

        return [
            {
                "id": conn.id,
                "client_ip": conn.client_ip,
                "client_port": conn.client_port,
                "target_host": conn.target_host,
                "target_port": conn.target_port,
                "node": conn.node,
                "state": conn.state.value,
                "duration": conn.duration,
                "bytes_sent": conn.bytes_sent,
                "bytes_received": conn.bytes_received,
            }
            for conn in connections.values()
        ]

    # Configuration endpoints
    @app.get("/api/config")
    async def get_config_endpoint(_: str = Depends(verify_api_key)) -> Dict[str, Any]:
        """Get current configuration."""
        return config.model_dump()

    # Rules endpoints
    @app.get("/api/rules/stats")
    async def get_rules_stats(_: str = Depends(verify_api_key)) -> Dict[str, Any]:
        """Get rule statistics."""
        if not rule_matcher:
            raise HTTPException(status_code=503, detail="Rule matcher not available")

        return rule_matcher.get_stats()

    # Alert endpoints
    @app.get("/api/alerts")
    async def get_alerts(
        limit: int = 50,
        _: str = Depends(verify_api_key),
    ) -> List[Dict[str, Any]]:
        """Get alert history."""
        if not alert_manager:
            raise HTTPException(status_code=503, detail="Alert manager not available")

        alerts = alert_manager.get_history(limit)
        return [
            {
                "type": alert.alert_type.value,
                "title": alert.title,
                "message": alert.message,
                "severity": alert.severity,
                "timestamp": alert.timestamp,
            }
            for alert in alerts
        ]

    # Integrate Web UI
    _integrate_web_ui(app, config)

    return app


def _integrate_web_ui(app: FastAPI, config: Config) -> None:
    """
    Integrate Web UI into the FastAPI application.

    Args:
        app: FastAPI application
        config: Configuration
    """
    try:
        from monitoring.web.server import WebUIConfig, integrate_web_ui

        # Get web_ui config from the main config
        web_ui_config_dict = getattr(config, 'web_ui', {}) or {}

        web_ui_config = WebUIConfig(
            enabled=web_ui_config_dict.get('enabled', True),
            require_auth=web_ui_config_dict.get('require_auth', False),
            username=web_ui_config_dict.get('username'),
            password=web_ui_config_dict.get('password'),
        )

        if web_ui_config.enabled:
            integrate_web_ui(app, web_ui_config)
            logger.info("Web UI integrated successfully")
    except ImportError as e:
        logger.warning(f"Web UI module not available: {e}")
    except Exception as e:
        logger.error(f"Failed to integrate Web UI: {e}")
