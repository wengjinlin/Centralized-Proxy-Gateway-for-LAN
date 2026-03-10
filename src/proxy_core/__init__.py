"""
Proxy Core Integration Module.
Provides abstraction layer for multiple proxy backends (Clash, V2ray, xray, sing-box, etc.
"""

from proxy_core.base import (
    HealthCheckResult,
    ProxyCore,
    ProxyCoreInfo,
    ProxyCoreStatus,
    ProxyCoreType,
    ProxyNode,
)
from proxy_core.clash_process import ClashProcessManager
from proxy_core.clash_api import ClashAPIClient
from proxy_core.health_monitor import (
    HealthStatus,
    HealthHistory,
    MonitorConfig,
    ProxyCoreHealthMonitor,
    MultiCoreHealthMonitor,
)


__all__ = [
    "ProxyCore",
    "ProxyCoreStatus",
    "ProxyCoreType",
    "ProxyNode",
    "HealthCheckResult",
    "ProxyCoreInfo",
    "ClashProcessManager",
    "ClashAPIClient",
    "ProxyCoreHealthMonitor",
    "MonitorConfig",
    "HealthStatus",
    "HealthHistory",
    "MultiCoreHealthMonitor",
]
