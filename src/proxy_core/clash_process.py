"""
Clash subprocess management.
Handles starting, stopping, and monitoring Clash proxy core as a subprocess.
"""

import asyncio
import logging
import os
import signal
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional

from proxy_core.base import (
    HealthCheckResult,
    ProxyCore,
    ProxyCoreInfo,
    ProxyCoreStatus,
    ProxyCoreType,
    ProxyNode,
)


class ClashProcessManager(ProxyCore):
    """
    Clash proxy core subprocess manager.
    Manages Clash as a child process with proper lifecycle handling.
    """

    def __init__(
        self,
        executable_path: str,
        config_path: str,
        api_address: Optional[str] = "127.0.0.1:9090",
        api_secret: Optional[str] = None,
        work_dir: Optional[str] = None,
        auto_restart: bool = True,
        restart_delay: int = 5,
    ):
        """
        Initialize Clash process manager.

        Args:
            executable_path: Path to Clash executable
            config_path: Path to Clash configuration file
            api_address: Clash API address (default: 127.0.0.1:9090)
            api_secret: Clash API secret
            work_dir: Working directory for Clash process
            auto_restart: Whether to auto-restart on crash
            restart_delay: Delay in seconds before auto-restart
        """
        super().__init__(executable_path, config_path, api_address, api_secret)
        self.work_dir = work_dir or os.getcwd()
        self.auto_restart = auto_restart
        self.restart_delay = restart_delay
        self._process: Optional[asyncio.subprocess.Process] = None
        self._start_time: Optional[float] = None
        self._restart_count: int = 0
        self._max_restart_count: int = 5
        self._monitor_task: Optional[asyncio.Task] = None
        self._api_client: Optional[Any] = None  # Will be set to ClashAPIClient

    async def start(self) -> bool:
        """Start Clash subprocess."""
        if self._status == ProxyCoreStatus.RUNNING:
            self.logger.warning("Clash is already running")
            return True

        if self._status == ProxyCoreStatus.STARTING:
            self.logger.warning("Clash is already starting")
            return False

        # Validate paths
        if not Path(self.executable_path).exists():
            self.logger.error(f"Clash executable not found: {self.executable_path}")
            self._status = ProxyCoreStatus.ERROR
            return False

        if not Path(self.config_path).exists():
            self.logger.error(f"Clash config not found: {self.config_path}")
            self._status = ProxyCoreStatus.ERROR
            return False

        try:
            self._status = ProxyCoreStatus.STARTING
            self.logger.info(f"Starting Clash with config: {self.config_path}")

            # Build command
            cmd = [self.executable_path, "-f", self.config_path]
            if self.api_address:
                cmd.extend(["-m", "-a", self.api_address])
            if self.api_secret:
                cmd.extend(["-s", self.api_secret])

            # Start subprocess
            self._process = await asyncio.create_subprocess_exec(
                *cmd,
                cwd=self.work_dir,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
            )

            self._start_time = asyncio.get_event_loop().time()

            # Wait briefly to check if process started successfully
            await asyncio.sleep(0.5)

            if self._process.returncode is not None:
                stderr = ""
                if self._process.stderr:
                    stderr = (await self._process.stderr.read()).decode("utf-8", errors="ignore")
                self.logger.error(f"Clash failed to start: {stderr}")
                self._status = ProxyCoreStatus.ERROR
                return False

            # Update core info
            self._info = ProxyCoreInfo(
                core_type=ProxyCoreType.CLASH,
                status=ProxyCoreStatus.RUNNING,
                api_address=self.api_address,
            )

            self._status = ProxyCoreStatus.RUNNING
            self._restart_count = 0
            self.logger.info(f"Clash started successfully (PID: {self._process.pid})")

            # Start process monitor
            if self.auto_restart:
                self._monitor_task = asyncio.create_task(self._monitor_process())

            return True

        except Exception as e:
            self.logger.error(f"Failed to start Clash: {e}")
            self._status = ProxyCoreStatus.ERROR
            return False

    async def stop(self) -> bool:
        """Stop Clash subprocess."""
        if self._status == ProxyCoreStatus.STOPPED:
            return True

        if self._status == ProxyCoreStatus.STOPPING:
            self.logger.warning("Clash is already stopping")
            return False

        try:
            self._status = ProxyCoreStatus.STOPPING
            self.logger.info("Stopping Clash...")

            # Cancel monitor task
            if self._monitor_task:
                self._monitor_task.cancel()
                try:
                    await self._monitor_task
                except asyncio.CancelledError:
                    pass
                self._monitor_task = None

            if self._process and self._process.returncode is None:
                # Try graceful shutdown first
                self._process.terminate()

                try:
                    await asyncio.wait_for(self._process.wait(), timeout=10.0)
                except asyncio.TimeoutError:
                    # Force kill if graceful shutdown fails
                    self.logger.warning("Clash did not stop gracefully, force killing")
                    self._process.kill()
                    await self._process.wait()

            self._process = None
            self._status = ProxyCoreStatus.STOPPED
            self._start_time = None

            if self._info:
                self._info.status = ProxyCoreStatus.STOPPED

            self.logger.info("Clash stopped successfully")
            return True

        except Exception as e:
            self.logger.error(f"Failed to stop Clash: {e}")
            self._status = ProxyCoreStatus.ERROR
            return False

    async def restart(self) -> bool:
        """Restart Clash subprocess."""
        self.logger.info("Restarting Clash...")

        if not await self.stop():
            return False

        await asyncio.sleep(1)
        return await self.start()

    async def reload_config(self) -> bool:
        """Reload Clash configuration using API."""
        if not self.is_running():
            self.logger.warning("Cannot reload config: Clash is not running")
            return False

        try:
            # Use PUT /configs endpoint via API client
            if self._api_client:
                return await self._api_client.reload_config()
            else:
                self.logger.warning("API client not available for config reload")
                return False
        except Exception as e:
            self.logger.error(f"Failed to reload config: {e}")
            return False

    async def _monitor_process(self) -> None:
        """Monitor Clash process and restart if needed."""
        while self._status == ProxyCoreStatus.RUNNING:
            try:
                await asyncio.sleep(5)

                if self._process and self._process.returncode is not None:
                    # Process has exited
                    exit_code = self._process.returncode
                    self.logger.error(f"Clash process exited unexpectedly with code: {exit_code}")

                    self._status = ProxyCoreStatus.ERROR

                    if self._restart_count < self._max_restart_count:
                        self._restart_count += 1
                        self.logger.info(
                            f"Attempting restart ({self._restart_count}/{self._max_restart_count}) "
                            f"in {self.restart_delay} seconds..."
                        )
                        await asyncio.sleep(self.restart_delay)

                        if await self.start():
                            self.logger.info("Clash restarted successfully")
                        else:
                            self.logger.error("Failed to restart Clash")
                    else:
                        self.logger.error(
                            f"Max restart attempts ({self._max_restart_count}) reached"
                        )

            except asyncio.CancelledError:
                break
            except Exception as e:
                self.logger.error(f"Error in process monitor: {e}")

    async def get_nodes(self) -> List[ProxyNode]:
        """Get list of available proxy nodes via API."""
        if not self.is_running() or not self._api_client:
            return []

        try:
            return await self._api_client.get_nodes()
        except Exception as e:
            self.logger.error(f"Failed to get nodes: {e}")
            return []

    async def select_node(self, node_name: str) -> bool:
        """Select a specific node via API."""
        if not self.is_running() or not self._api_client:
            return False

        try:
            return await self._api_client.select_node(node_name)
        except Exception as e:
            self.logger.error(f"Failed to select node: {e}")
            return False

    async def get_current_node(self) -> Optional[ProxyNode]:
        """Get currently selected node via API."""
        if not self.is_running() or not self._api_client:
            return None

        try:
            return await self._api_client.get_current_node()
        except Exception as e:
            self.logger.error(f"Failed to get current node: {e}")
            return None

    async def test_node_latency(self, node_name: str) -> Optional[int]:
        """Test node latency via API."""
        if not self.is_running() or not self._api_client:
            return None

        try:
            return await self._api_client.test_node_latency(node_name)
        except Exception as e:
            self.logger.error(f"Failed to test node latency: {e}")
            return None

    async def health_check(self) -> HealthCheckResult:
        """Perform health check on Clash."""
        import time

        timestamp = time.time()

        if not self.is_running():
            return HealthCheckResult(
                healthy=False,
                timestamp=timestamp,
                error_message="Clash process is not running",
            )

        try:
            if self._api_client:
                return await self._api_client.health_check()
            else:
                # Basic check - process is running
                return HealthCheckResult(
                    healthy=True,
                    timestamp=timestamp,
                    details={"pid": self._process.pid if self._process else None},
                )
        except Exception as e:
            return HealthCheckResult(
                healthy=False,
                timestamp=timestamp,
                error_message=str(e),
            )

    async def get_traffic_stats(self) -> Dict[str, Any]:
        """Get traffic statistics via API."""
        if not self.is_running() or not self._api_client:
            return {}

        try:
            return await self._api_client.get_traffic_stats()
        except Exception as e:
            self.logger.error(f"Failed to get traffic stats: {e}")
            return {}

    async def get_connections(self) -> List[Dict[str, Any]]:
        """Get active connections via API."""
        if not self.is_running() or not self._api_client:
            return []

        try:
            return await self._api_client.get_connections()
        except Exception as e:
            self.logger.error(f"Failed to get connections: {e}")
            return []

    def set_api_client(self, client: Any) -> None:
        """Set the API client instance."""
        self._api_client = client

    @property
    def pid(self) -> Optional[int]:
        """Get the process ID."""
        return self._process.pid if self._process else None

    @property
    def uptime(self) -> int:
        """Get uptime in seconds."""
        if self._start_time is None:
            return 0
        return int(asyncio.get_event_loop().time() - self._start_time)

    async def get_version(self) -> Optional[str]:
        """Get Clash version."""
        if not self.is_running() or not self._api_client:
            return None

        try:
            return await self._api_client.get_version()
        except Exception as e:
            self.logger.error(f"Failed to get version: {e}")
            return None
