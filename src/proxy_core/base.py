"""
Base class and interface for proxy core backends.
Provides abstraction layer for multiple proxy backends (Clash, V2Ray, etc.).
"""

import logging
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Dict, List, Optional


class ProxyCoreType(str, Enum):
    """Supported proxy core types."""

    CLASH = "clash"
    V2RAY = "v2ray"
    XRAY = "xray"
    SING_BOX = "sing-box"


class ProxyCoreStatus(str, Enum):
    """Proxy core status."""

    STOPPED = "stopped"
    STARTING = "starting"
    RUNNING = "running"
    STOPPING = "stopping"
    ERROR = "error"
    UNKNOWN = "unknown"


@dataclass
class ProxyNode:
    """Proxy node information."""

    name: str
    server: str
    port: int
    type: str
    latency: Optional[int] = None
    alive: bool = True
    extra: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary."""
        return {
            "name": self.name,
            "server": self.server,
            "port": self.port,
            "type": self.type,
            "latency": self.latency,
            "alive": self.alive,
            "extra": self.extra,
        }


@dataclass
class ProxyCoreInfo:
    """Proxy core information."""

    core_type: ProxyCoreType
    version: Optional[str] = None
    status: ProxyCoreStatus = ProxyCoreStatus.UNKNOWN
    uptime: int = 0
    socks5_port: Optional[int] = None
    http_port: Optional[int] = None
    mixed_port: Optional[int] = None
    api_address: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary."""
        return {
            "core_type": self.core_type.value,
            "version": self.version,
            "status": self.status.value,
            "uptime": self.uptime,
            "socks5_port": self.socks5_port,
            "http_port": self.http_port,
            "mixed_port": self.mixed_port,
            "api_address": self.api_address,
        }


@dataclass
class HealthCheckResult:
    """Health check result."""

    healthy: bool
    timestamp: float
    latency_ms: Optional[int] = None
    error_message: Optional[str] = None
    details: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary."""
        return {
            "healthy": self.healthy,
            "timestamp": self.timestamp,
            "latency_ms": self.latency_ms,
            "error_message": self.error_message,
            "details": self.details,
        }


class ProxyCore(ABC):
    """
    Abstract base class for proxy core backends.
    Provides a unified interface for managing different proxy cores.
    """

    def __init__(
        self,
        executable_path: str,
        config_path: str,
        api_address: Optional[str] = None,
        api_secret: Optional[str] = None,
    ):
        """
        Initialize proxy core.

        Args:
            executable_path: Path to the proxy core executable
            config_path: Path to the configuration file
            api_address: API address (e.g., "127.0.0.1:9090")
            api_secret: API secret/token for authentication
        """
        self.executable_path = executable_path
        self.config_path = config_path
        self.api_address = api_address
        self.api_secret = api_secret
        self._status = ProxyCoreStatus.STOPPED
        self._info: Optional[ProxyCoreInfo] = None
        self.logger = logging.getLogger(f"{__name__}.{self.__class__.__name__}")

    @property
    def status(self) -> ProxyCoreStatus:
        """Get current status."""
        return self._status

    @property
    def info(self) -> Optional[ProxyCoreInfo]:
        """Get core information."""
        return self._info

    @abstractmethod
    async def start(self) -> bool:
        """
        Start the proxy core.

        Returns:
            True if started successfully
        """
        pass

    @abstractmethod
    async def stop(self) -> bool:
        """
        Stop the proxy core.

        Returns:
            True if stopped successfully
        """
        pass

    @abstractmethod
    async def restart(self) -> bool:
        """
        Restart the proxy core.

        Returns:
            True if restarted successfully
        """
        pass

    @abstractmethod
    async def reload_config(self) -> bool:
        """
        Reload configuration without restarting.

        Returns:
            True if reloaded successfully
        """
        pass

    @abstractmethod
    async def get_nodes(self) -> List[ProxyNode]:
        """
        Get list of available proxy nodes.

        Returns:
            List of proxy nodes
        """
        pass

    @abstractmethod
    async def select_node(self, node_name: str) -> bool:
        """
        Select a specific node as the active proxy.

        Args:
            node_name: Name of the node to select

        Returns:
            True if selection was successful
        """
        pass

    @abstractmethod
    async def get_current_node(self) -> Optional[ProxyNode]:
        """
        Get the currently selected node.

        Returns:
            Current node or None if not available
        """
        pass

    @abstractmethod
    async def test_node_latency(self, node_name: str) -> Optional[int]:
        """
        Test latency to a specific node.

        Args:
            node_name: Name of the node to test

        Returns:
            Latency in milliseconds or None if test failed
        """
        pass

    @abstractmethod
    async def health_check(self) -> HealthCheckResult:
        """
        Perform a health check on the proxy core.

        Returns:
            Health check result
        """
        pass

    @abstractmethod
    async def get_traffic_stats(self) -> Dict[str, Any]:
        """
        Get traffic statistics.

        Returns:
            Dictionary containing traffic statistics
        """
        pass

    @abstractmethod
    async def get_connections(self) -> List[Dict[str, Any]]:
        """
        Get list of active connections.

        Returns:
            List of connection information dictionaries
        """
        pass

    async def close(self) -> None:
        """
        Clean up resources.
        """
        if self._status == ProxyCoreStatus.RUNNING:
            await self.stop()

    def is_running(self) -> bool:
        """Check if the core is running."""
        return self._status == ProxyCoreStatus.RUNNING

    def is_healthy(self) -> bool:
        """Check if the core is healthy (running and responsive)."""
        return self._status == ProxyCoreStatus.RUNNING
