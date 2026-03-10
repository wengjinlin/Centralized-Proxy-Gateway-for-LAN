"""
Proxy core health monitoring.
Provides continuous health monitoring and alerting for proxy core backends.
"""

import asyncio
import logging
import time
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Callable, Dict, List, Optional

from proxy_core.base import HealthCheckResult, ProxyCore, ProxyCoreStatus


class HealthStatus(str, Enum):
    """Health status levels."""

    HEALTHY = "healthy"
    DEGRADED = "degraded"
    UNHEALTHY = "unhealthy"
    UNKNOWN = "unknown"


@dataclass
class HealthHistory:
    """Health check history entry."""

    result: HealthCheckResult
    status: HealthStatus


@dataclass
class MonitorConfig:
    """Health monitor configuration."""

    check_interval: int = 30  # seconds
    unhealthy_threshold: int = 3  # consecutive failures to mark unhealthy
    healthy_threshold: int = 2  # consecutive successes to mark healthy
    latency_warning_threshold: int = 500  # ms, latency above this triggers warning
    latency_critical_threshold: int = 2000  # ms, latency above this is critical
    history_size: int = 100  # number of history entries to keep


class ProxyCoreHealthMonitor:
    """
    Health monitor for proxy core backends.
    Performs periodic health checks and triggers callbacks on status changes.
    """

    def __init__(
        self,
        proxy_core: ProxyCore,
        config: Optional[MonitorConfig] = None,
    ):
        """
        Initialize health monitor.

        Args:
            proxy_core: The proxy core instance to monitor
            config: Monitor configuration
        """
        self.proxy_core = proxy_core
        self.config = config or MonitorConfig()
        self.logger = logging.getLogger(__name__)

        # State
        self._status = HealthStatus.UNKNOWN
        self._consecutive_failures = 0
        self._consecutive_successes = 0
        self._last_check: Optional[HealthCheckResult] = None
        self._history: List[HealthHistory] = []

        # Callbacks
        self._on_status_change: Optional[Callable[[HealthStatus, HealthStatus], None]] = None
        self._on_unhealthy: Optional[Callable[[HealthCheckResult], None]] = None
        self._on_healthy: Optional[Callable[[HealthCheckResult], None]] = None
        self._on_degraded: Optional[Callable[[HealthCheckResult], None]] = None

        # Monitoring task
        self._monitor_task: Optional[asyncio.Task] = None
        self._running = False

    @property
    def status(self) -> HealthStatus:
        """Get current health status."""
        return self._status

    @property
    def last_check(self) -> Optional[HealthCheckResult]:
        """Get last health check result."""
        return self._last_check

    @property
    def history(self) -> List[HealthHistory]:
        """Get health check history."""
        return self._history.copy()

    def on_status_change(
        self, callback: Callable[[HealthStatus, HealthStatus], None]
    ) -> None:
        """Set callback for status changes."""
        self._on_status_change = callback

    def on_unhealthy(self, callback: Callable[[HealthCheckResult], None]) -> None:
        """Set callback for unhealthy status."""
        self._on_unhealthy = callback

    def on_healthy(self, callback: Callable[[HealthCheckResult], None]) -> None:
        """Set callback for healthy status."""
        self._on_healthy = callback

    def on_degraded(self, callback: Callable[[HealthCheckResult], None]) -> None:
        """Set callback for degraded status."""
        self._on_degraded = callback

    async def start(self) -> None:
        """Start health monitoring."""
        if self._running:
            self.logger.warning("Health monitor is already running")
            return

        self._running = True
        self._monitor_task = asyncio.create_task(self._monitor_loop())
        self.logger.info(
            f"Health monitor started (interval: {self.config.check_interval}s)"
        )

    async def stop(self) -> None:
        """Stop health monitoring."""
        self._running = False

        if self._monitor_task:
            self._monitor_task.cancel()
            try:
                await self._monitor_task
            except asyncio.CancelledError:
                pass
            self._monitor_task = None

        self.logger.info("Health monitor stopped")

    async def _monitor_loop(self) -> None:
        """Main monitoring loop."""
        while self._running:
            try:
                await self._perform_check()
                await asyncio.sleep(self.config.check_interval)
            except asyncio.CancelledError:
                break
            except Exception as e:
                self.logger.error(f"Error in health monitor loop: {e}")
                await asyncio.sleep(5)  # Brief pause before retry

    async def _perform_check(self) -> HealthCheckResult:
        """Perform a single health check."""
        try:
            result = await self.proxy_core.health_check()
        except Exception as e:
            result = HealthCheckResult(
                healthy=False,
                timestamp=time.time(),
                error_message=str(e),
            )

        self._last_check = result

        # Determine health status based on result
        new_status = self._evaluate_status(result)

        # Update counters
        if result.healthy:
            self._consecutive_failures = 0
            self._consecutive_successes += 1
        else:
            self._consecutive_successes = 0
            self._consecutive_failures += 1

        # Add to history
        self._add_history(result, new_status)

        # Handle status change
        if new_status != self._status:
            old_status = self._status
            self._status = new_status
            self._handle_status_change(old_status, new_status, result)

        return result

    def _evaluate_status(self, result: HealthCheckResult) -> HealthStatus:
        """Evaluate health status based on check result."""
        if not result.healthy:
            if self._consecutive_failures >= self.config.unhealthy_threshold:
                return HealthStatus.UNHEALTHY
            return HealthStatus.DEGRADED

        # Check latency
        if result.latency_ms is not None:
            if result.latency_ms > self.config.latency_critical_threshold:
                return HealthStatus.DEGRADED
            if result.latency_ms > self.config.latency_warning_threshold:
                return HealthStatus.DEGRADED

        if self._consecutive_successes >= self.config.healthy_threshold:
            return HealthStatus.HEALTHY

        # Just became healthy but not enough consecutive checks
        return HealthStatus.DEGRADED if self._status == HealthStatus.UNHEALTHY else self._status

    def _add_history(self, result: HealthCheckResult, status: HealthStatus) -> None:
        """Add entry to history."""
        self._history.append(HealthHistory(result=result, status=status))

        # Trim history if needed
        if len(self._history) > self.config.history_size:
            self._history = self._history[-self.config.history_size :]

    def _handle_status_change(
        self,
        old_status: HealthStatus,
        new_status: HealthStatus,
        result: HealthCheckResult,
    ) -> None:
        """Handle health status change."""
        self.logger.info(f"Health status changed: {old_status.value} -> {new_status.value}")

        # Trigger callbacks
        if self._on_status_change:
            try:
                self._on_status_change(old_status, new_status)
            except Exception as e:
                self.logger.error(f"Error in status change callback: {e}")

        if new_status == HealthStatus.UNHEALTHY and self._on_unhealthy:
            try:
                self._on_unhealthy(result)
            except Exception as e:
                self.logger.error(f"Error in unhealthy callback: {e}")

        if new_status == HealthStatus.HEALTHY and self._on_healthy:
            try:
                self._on_healthy(result)
            except Exception as e:
                self.logger.error(f"Error in healthy callback: {e}")

        if new_status == HealthStatus.DEGRADED and self._on_degraded:
            try:
                self._on_degraded(result)
            except Exception as e:
                self.logger.error(f"Error in degraded callback: {e}")

    async def check_now(self) -> HealthCheckResult:
        """
        Perform an immediate health check.

        Returns:
            Health check result
        """
        return await self._perform_check()

    def get_statistics(self) -> Dict[str, Any]:
        """
        Get health monitoring statistics.

        Returns:
            Statistics dictionary
        """
        healthy_count = sum(1 for h in self._history if h.result.healthy)
        total_count = len(self._history)

        avg_latency = None
        latencies = [
            h.result.latency_ms
            for h in self._history
            if h.result.latency_ms is not None
        ]
        if latencies:
            avg_latency = sum(latencies) / len(latencies)

        return {
            "current_status": self._status.value,
            "consecutive_failures": self._consecutive_failures,
            "consecutive_successes": self._consecutive_successes,
            "total_checks": total_count,
            "healthy_checks": healthy_count,
            "unhealthy_checks": total_count - healthy_count,
            "health_rate": healthy_count / total_count if total_count > 0 else 0,
            "average_latency_ms": avg_latency,
            "last_check": self._last_check.to_dict() if self._last_check else None,
        }

    def get_recent_failures(self, count: int = 10) -> List[HealthHistory]:
        """
        Get recent failed health checks.

        Args:
            count: Maximum number of failures to return

        Returns:
            List of failed health check history entries
        """
        failures = [h for h in self._history if not h.result.healthy]
        return failures[-count:]

    def clear_history(self) -> None:
        """Clear health check history."""
        self._history.clear()
        self.logger.info("Health check history cleared")

    def reset_status(self) -> None:
        """Reset health status to unknown."""
        self._status = HealthStatus.UNKNOWN
        self._consecutive_failures = 0
        self._consecutive_successes = 0
        self._last_check = None

    async def __aenter__(self) -> "ProxyCoreHealthMonitor":
        """Async context manager entry."""
        await self.start()
        return self

    async def __aexit__(self, exc_type, exc_val, exc_tb) -> None:
        """Async context manager exit."""
        await self.stop()


class MultiCoreHealthMonitor:
    """
    Health monitor for multiple proxy core backends.
    Aggregates health status across multiple cores.
    """

    def __init__(self, config: Optional[MonitorConfig] = None):
        """
        Initialize multi-core health monitor.

        Args:
            config: Monitor configuration to use for all cores
        """
        self.config = config or MonitorConfig()
        self._monitors: Dict[str, ProxyCoreHealthMonitor] = {}
        self.logger = logging.getLogger(__name__)

    def add_core(self, name: str, core: ProxyCore) -> ProxyCoreHealthMonitor:
        """
        Add a proxy core to monitor.

        Args:
            name: Unique name for this core
            core: Proxy core instance

        Returns:
            The health monitor for this core
        """
        if name in self._monitors:
            raise ValueError(f"Core '{name}' is already being monitored")

        monitor = ProxyCoreHealthMonitor(core, self.config)
        self._monitors[name] = monitor
        self.logger.info(f"Added core '{name}' to monitoring")
        return monitor

    def remove_core(self, name: str) -> None:
        """
        Remove a proxy core from monitoring.

        Args:
            name: Name of the core to remove
        """
        if name in self._monitors:
            asyncio.create_task(self._monitors[name].stop())
            del self._monitors[name]
            self.logger.info(f"Removed core '{name}' from monitoring")

    def get_monitor(self, name: str) -> Optional[ProxyCoreHealthMonitor]:
        """Get health monitor for a specific core."""
        return self._monitors.get(name)

    async def start_all(self) -> None:
        """Start monitoring all cores."""
        for monitor in self._monitors.values():
            await monitor.start()
        self.logger.info(f"Started monitoring {len(self._monitors)} cores")

    async def stop_all(self) -> None:
        """Stop monitoring all cores."""
        for monitor in self._monitors.values():
            await monitor.stop()
        self.logger.info("Stopped monitoring all cores")

    async def check_all(self) -> Dict[str, HealthCheckResult]:
        """
        Perform health check on all cores.

        Returns:
            Dict mapping core names to health check results
        """
        results = {}
        for name, monitor in self._monitors.items():
            results[name] = await monitor.check_now()
        return results

    def get_aggregate_status(self) -> HealthStatus:
        """
        Get aggregate health status across all cores.

        Returns:
            Worst status among all cores
        """
        if not self._monitors:
            return HealthStatus.UNKNOWN

        statuses = [m.status for m in self._monitors.values()]

        if HealthStatus.UNHEALTHY in statuses:
            return HealthStatus.UNHEALTHY
        if HealthStatus.DEGRADED in statuses:
            return HealthStatus.DEGRADED
        if HealthStatus.HEALTHY in statuses:
            return HealthStatus.HEALTHY
        return HealthStatus.UNKNOWN

    def get_all_statistics(self) -> Dict[str, Dict[str, Any]]:
        """
        Get statistics for all cores.

        Returns:
            Dict mapping core names to their statistics
        """
        return {name: m.get_statistics() for name, m in self._monitors.items()}

    @property
    def monitored_cores(self) -> List[str]:
        """Get list of monitored core names."""
        return list(self._monitors.keys())

    def __len__(self) -> int:
        """Return number of monitored cores."""
        return len(self._monitors)
