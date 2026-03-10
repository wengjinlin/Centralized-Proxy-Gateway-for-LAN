"""
Clash RESTful API client.
Provides async HTTP client for interacting with Clash external controller API.
"""

import asyncio
import logging
import time
from typing import Any, Dict, List, Optional

import aiohttp

from proxy_core.base import HealthCheckResult, ProxyNode


class ClashAPIClient:
    """
    Async HTTP client for Clash external controller API.
    Supports Clash Premium and Clash Meta (mihomo) APIs.
    """

    def __init__(
        self,
        base_url: str = "http://127.0.0.1:9090",
        secret: Optional[str] = None,
        timeout: int = 10,
    ):
        """
        Initialize Clash API client.

        Args:
            base_url: Base URL of Clash external controller
            secret: API secret for authentication
            timeout: Request timeout in seconds
        """
        self.base_url = base_url.rstrip("/")
        self.secret = secret
        self.timeout = aiohttp.ClientTimeout(total=timeout)
        self._session: Optional[aiohttp.ClientSession] = None
        self.logger = logging.getLogger(__name__)

    async def _get_session(self) -> aiohttp.ClientSession:
        """Get or create HTTP session."""
        if self._session is None or self._session.closed:
            headers = {}
            if self.secret:
                headers["Authorization"] = f"Bearer {self.secret}"
            self._session = aiohttp.ClientSession(
                headers=headers,
                timeout=self.timeout,
            )
        return self._session

    async def close(self) -> None:
        """Close HTTP session."""
        if self._session and not self._session.closed:
            await self._session.close()

    async def _request(
        self,
        method: str,
        endpoint: str,
        **kwargs,
    ) -> Any:
        """
        Make HTTP request to Clash API.

        Args:
            method: HTTP method
            endpoint: API endpoint
            **kwargs: Additional request parameters

        Returns:
            Response data

        Raises:
            aiohttp.ClientError: On request failure
        """
        session = await self._get_session()
        url = f"{self.base_url}{endpoint}"

        try:
            async with session.request(method, url, **kwargs) as response:
                if response.status == 204:
                    return None
                response.raise_for_status()
                return await response.json()
        except aiohttp.ClientError as e:
            self.logger.error(f"API request failed: {method} {endpoint} - {e}")
            raise

    async def _get(self, endpoint: str) -> Any:
        """Make GET request."""
        return await self._request("GET", endpoint)

    async def _post(self, endpoint: str, data: Any = None) -> Any:
        """Make POST request."""
        return await self._request("POST", endpoint, json=data)

    async def _put(self, endpoint: str, data: Any = None) -> Any:
        """Make PUT request."""
        return await self._request("PUT", endpoint, json=data)

    async def _patch(self, endpoint: str, data: Any = None) -> Any:
        """Make PATCH request."""
        return await self._request("PATCH", endpoint, json=data)

    async def _delete(self, endpoint: str) -> Any:
        """Make DELETE request."""
        return await self._request("DELETE", endpoint)

    # ==================== System APIs ====================

    async def get_version(self) -> Dict[str, Any]:
        """
        Get Clash version information.

        Returns:
            Version info dict with 'version', 'premium' keys
        """
        return await self._get("/version")

    async def get_config(self) -> Dict[str, Any]:
        """
        Get current Clash configuration.

        Returns:
            Current configuration dict
        """
        return await self._get("/configs")

    async def reload_config(self, config_path: Optional[str] = None) -> bool:
        """
        Reload Clash configuration.

        Args:
            config_path: Optional path to new config file

        Returns:
            True if successful
        """
        try:
            data = {"path": config_path} if config_path else {}
            await self._put("/configs", data)
            return True
        except Exception:
            return False

    async def update_config(self, config: Dict[str, Any]) -> bool:
        """
        Update Clash configuration.

        Args:
            config: Configuration dict to apply

        Returns:
            True if successful
        """
        try:
            await self._patch("/configs", config)
            return True
        except Exception:
            return False

    # ==================== Proxy APIs ====================

    async def get_proxies(self) -> Dict[str, Any]:
        """
        Get all proxies information.

        Returns:
            Dict with 'proxies' key containing proxy info
        """
        return await self._get("/proxies")

    async def get_proxy(self, name: str) -> Dict[str, Any]:
        """
        Get specific proxy information.

        Args:
            name: Proxy name

        Returns:
            Proxy information dict
        """
        return await self._get(f"/proxies/{name}")

    async def get_nodes(self) -> List[ProxyNode]:
        """
        Get list of available proxy nodes.

        Returns:
            List of ProxyNode objects
        """
        try:
            data = await self.get_proxies()
            nodes = []

            for name, proxy in data.get("proxies", {}).items():
                proxy_type = proxy.get("type", "")

                # Skip non-node types (Selector, URLTest, Fallback, etc.)
                if proxy_type.lower() in [
                    "selector",
                    "urltest",
                    "fallback",
                    "relay",
                    "loadbalance",
                ]:
                    continue

                # Extract server info
                is_alive = proxy.get("alive", True)
                history = proxy.get("history", [])
                latency = None

                if history:
                    last_result = history[-1]
                    latency = last_result.get("delay")

                node = ProxyNode(
                    name=name,
                    server=proxy.get("server", ""),
                    port=proxy.get("port", 0),
                    type=proxy_type,
                    latency=latency,
                    alive=is_alive,
                    extra={
                        "udp": proxy.get("udp", False),
                        "country": proxy.get("country", ""),
                        "organization": proxy.get("organization", ""),
                    },
                )
                nodes.append(node)

            return nodes
        except Exception as e:
            self.logger.error(f"Failed to get nodes: {e}")
            return []

    async def select_node(self, selector_name: str, node_name: str) -> bool:
        """
        Select a node in a proxy group.

        Args:
            selector_name: Name of the selector group
            node_name: Name of the node to select

        Returns:
            True if successful
        """
        try:
            await self._put(f"/proxies/{selector_name}", {"name": node_name})
            return True
        except Exception as e:
            self.logger.error(f"Failed to select node {node_name}: {e}")
            return False

    async def get_current_node(
        self, selector_name: str = "PROXY"
    ) -> Optional[ProxyNode]:
        """
        Get the currently selected node in a group.

        Args:
            selector_name: Name of the selector group

        Returns:
            Current ProxyNode or None
        """
        try:
            proxy = await self.get_proxy(selector_name)
            now = proxy.get("now")
            if now:
                all_proxies = await self.get_proxies()
                node_info = all_proxies.get("proxies", {}).get(now, {})
                return ProxyNode(
                    name=now,
                    server=node_info.get("server", ""),
                    port=node_info.get("port", 0),
                    type=node_info.get("type", ""),
                    alive=node_info.get("alive", True),
                )
            return None
        except Exception as e:
            self.logger.error(f"Failed to get current node: {e}")
            return None

    async def test_node_latency(
        self,
        name: str,
        test_url: str = "http://www.gstatic.com/generate_204",
    ) -> Optional[int]:
        """
        Test latency to a specific proxy node.

        Args:
            name: Proxy name
            test_url: URL to use for latency test

        Returns:
            Latency in milliseconds or None if failed
        """
        try:
            result = await self._get(
                f"/proxies/{name}/delay?timeout=5000&url={test_url}"
            )
            return result.get("delay")
        except Exception as e:
            self.logger.debug(f"Node {name} latency test failed: {e}")
            return None

    async def test_all_nodes(
        self,
        selector_name: str = "PROXY",
        test_url: str = "http://www.gstatic.com/generate_204",
    ) -> Dict[str, Optional[int]]:
        """
        Test latency for all nodes in a selector.

        Args:
            selector_name: Name of the selector group
            test_url: URL to use for latency test

        Returns:
            Dict mapping node names to latency values
        """
        try:
            proxy = await self.get_proxy(selector_name)
            all_nodes = proxy.get("all", [])
            results = {}

            # Run tests concurrently
            tasks = []
            for node in all_nodes:
                tasks.append(self.test_node_latency(node, test_url))

            latencies = await asyncio.gather(*tasks, return_exceptions=True)

            for node, latency in zip(all_nodes, latencies):
                if isinstance(latency, Exception):
                    results[node] = None
                else:
                    results[node] = latency

            return results
        except Exception as e:
            self.logger.error(f"Failed to test all nodes: {e}")
            return {}

    # ==================== Connection APIs ====================

    async def get_connections(self) -> Dict[str, Any]:
        """
        Get all active connections.

        Returns:
            Dict with 'connections' key containing connection list
        """
        return await self._get("/connections")

    async def close_connection(self, connection_id: str) -> bool:
        """
        Close a specific connection.

        Args:
            connection_id: Connection ID to close

        Returns:
            True if successful
        """
        try:
            await self._delete(f"/connections/{connection_id}")
            return True
        except Exception:
            return False

    async def close_all_connections(self) -> bool:
        """
        Close all connections.

        Returns:
            True if successful
        """
        try:
            await self._delete("/connections")
            return True
        except Exception:
            return False

    # ==================== Traffic APIs ====================

    async def get_traffic_stats(self) -> Dict[str, Any]:
        """
        Get current traffic statistics.

        Note: This typically requires WebSocket connection for real-time stats.
        Returns empty dict for REST API.
        """
        return {}

    async def get_traffic_stream(self) -> aiohttp.ClientWebSocketResponse:
        """
        Get WebSocket stream for real-time traffic stats.

        Returns:
            WebSocket connection
        """
        session = await self._get_session()
        ws_url = self.base_url.replace("http", "ws") + "/traffic"
        return await session.ws_connect(ws_url)

    # ==================== Rule APIs ====================

    async def get_rules(self) -> Dict[str, Any]:
        """
        Get all rules.

        Returns:
            Dict with 'rules' key containing rule list
        """
        return await self._get("/rules")

    async def get_rule_providers(self) -> Dict[str, Any]:
        """
        Get rule providers.

        Returns:
            Dict with 'providers' key
        """
        return await self._get("/providers/rules")

    # ==================== DNS APIs ====================

    async def flush_dns_cache(self) -> bool:
        """
        Flush DNS cache.

        Returns:
            True if successful
        """
        try:
            await self._delete("/cache")
            return True
        except Exception:
            return False

    # ==================== Health Check ====================

    async def health_check(self) -> HealthCheckResult:
        """
        Perform health check on Clash API.

        Returns:
            HealthCheckResult
        """
        timestamp = time.time()

        try:
            version_info = await self.get_version()
            return HealthCheckResult(
                healthy=True,
                timestamp=timestamp,
                details={
                    "version": version_info.get("version"),
                    "premium": version_info.get("premium", False),
                },
            )
        except Exception as e:
            return HealthCheckResult(
                healthy=False,
                timestamp=timestamp,
                error_message=str(e),
            )

    async def is_connected(self) -> bool:
        """
        Check if Clash API is accessible.

        Returns:
            True if API is responding
        """
        try:
            await self.get_version()
            return True
        except Exception:
            return False

    # ==================== Provider APIs ====================

    async def get_proxy_providers(self) -> Dict[str, Any]:
        """
        Get proxy providers.

        Returns:
            Dict with 'providers' key
        """
        return await self._get("/providers/proxies")

    async def update_proxy_provider(self, name: str) -> bool:
        """
        Update a proxy provider.

        Args:
            name: Provider name

        Returns:
            True if successful
        """
        try:
            await self._put(f"/providers/proxies/{name}")
            return True
        except Exception:
            return False

    async def healthcheck_proxy_provider(self, name: str) -> bool:
        """
        Run health check on proxy provider.

        Args:
            name: Provider name

        Returns:
            True if successful
        """
        try:
            await self._get(f"/providers/proxies/{name}/healthcheck")
            return True
        except Exception:
            return False

    # ==================== Mode APIs ====================

    async def get_mode(self) -> str:
        """
        Get current Clash mode.

        Returns:
            Mode string: 'rule', 'global', or 'direct'
        """
        try:
            config = await self.get_config()
            return config.get("mode", "rule")
        except Exception:
                return "unknown"

    async def set_mode(self, mode: str) -> bool:
        """
        Set Clash mode.

        Args:
            mode: Mode to set: 'rule', 'global', or 'direct'

        Returns:
            True if successful
        """
        try:
            await self._patch("/configs", {"mode": mode})
            return True
        except Exception:
            return False

    # ==================== Logging APIs ====================

    async def get_log_level(self) -> str:
        """
        Get current log level.

        Returns:
            Log level string
        """
        try:
            config = await self.get_config()
            return config.get("log-level", "info")
        except Exception:
            return "unknown"

    async def set_log_level(self, level: str) -> bool:
        """
        Set log level.

        Args:
            level: Log level: 'debug', 'info', 'warning', 'error', 'silent'

        Returns:
            True if successful
        """
        try:
            await self._patch("/configs", {"log-level": level})
            return True
        except Exception:
            return False

    async def __aenter__(self) -> "ClashAPIClient":
        """Async context manager entry."""
        return self

    async def __aexit__(self, exc_type, exc_val, exc_tb) -> None:
        """Async context manager exit."""
        await self.close()
