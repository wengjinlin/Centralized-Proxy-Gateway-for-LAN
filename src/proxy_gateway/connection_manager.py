"""
Connection management and pooling for proxy gateway.
"""

import asyncio
import logging
import time
from dataclasses import dataclass, field
from enum import Enum
from typing import Dict, Optional, Set
from weakref import WeakSet

logger = logging.getLogger(__name__)


class ConnectionState(Enum):
    """Connection state enumeration."""

    CONNECTING = "connecting"
    ACTIVE = "active"
    CLOSING = "closing"
    CLOSED = "closed"


@dataclass
class ConnectionInfo:
    """Information about a proxy connection."""

    id: int
    client_ip: str
    client_port: int
    target_host: str
    target_port: int
    node: Optional[str] = None
    state: ConnectionState = ConnectionState.CONNECTING
    created_at: float = field(default_factory=time.time)
    bytes_sent: int = 0
    bytes_received: int = 0

    @property
    def duration(self) -> float:
        """Get connection duration in seconds."""
        return time.time() - self.created_at


class ConnectionManager:
    """Manage proxy connections with statistics and limits."""

    def __init__(self, max_connections: int = 200):
        """
        Initialize connection manager.

        Args:
            max_connections: Maximum concurrent connections
        """
        self.max_connections = max_connections
        self._connections: Dict[int, ConnectionInfo] = {}
        self._next_id = 0
        self._lock = asyncio.Lock()
        self._semaphore = asyncio.Semaphore(max_connections)

        # Traffic statistics per client
        self._client_traffic: Dict[str, Dict[str, int]] = {}

        # Shutdown flag
        self._shutting_down = False

    async def acquire(self) -> bool:
        """
        Acquire a connection slot.

        Returns:
            True if slot acquired, False if at capacity or shutting down
        """
        if self._shutting_down:
            return False

        try:
            await asyncio.wait_for(self._semaphore.acquire(), timeout=5.0)
            return True
        except asyncio.TimeoutError:
            logger.warning("Connection slot acquisition timed out")
            return False

    def release(self) -> None:
        """Release a connection slot."""
        try:
            self._semaphore.release()
        except ValueError:
            # Already released
            pass

    async def register(
        self,
        client_ip: str,
        client_port: int,
        target_host: str,
        target_port: int,
        node: Optional[str] = None,
    ) -> int:
        """
        Register a new connection.

        Returns:
            Connection ID
        """
        async with self._lock:
            self._next_id += 1
            conn_id = self._next_id

            conn_info = ConnectionInfo(
                id=conn_id,
                client_ip=client_ip,
                client_port=client_port,
                target_host=target_host,
                target_port=target_port,
                node=node,
                state=ConnectionState.CONNECTING,
            )

            self._connections[conn_id] = conn_info
            logger.debug(f"Registered connection {conn_id}: {client_ip} -> {target_host}:{target_port}")

            return conn_id

    async def activate(self, conn_id: int, node: Optional[str] = None) -> None:
        """Mark connection as active."""
        async with self._lock:
            if conn_id in self._connections:
                self._connections[conn_id].state = ConnectionState.ACTIVE
                if node:
                    self._connections[conn_id].node = node

    async def update_traffic(
        self,
        conn_id: int,
        bytes_sent: int = 0,
        bytes_received: int = 0,
    ) -> None:
        """Update traffic statistics for a connection."""
        async with self._lock:
            if conn_id in self._connections:
                conn = self._connections[conn_id]
                conn.bytes_sent += bytes_sent
                conn.bytes_received += bytes_received

                # Update per-client stats
                client_ip = conn.client_ip
                if client_ip not in self._client_traffic:
                    self._client_traffic[client_ip] = {"sent": 0, "received": 0}
                self._client_traffic[client_ip]["sent"] += bytes_sent
                self._client_traffic[client_ip]["received"] += bytes_received

    async def close(self, conn_id: int) -> Optional[ConnectionInfo]:
        """
        Close and unregister a connection.

        Returns:
            Connection info if found, None otherwise
        """
        async with self._lock:
            if conn_id in self._connections:
                conn = self._connections.pop(conn_id)
                conn.state = ConnectionState.CLOSED
                self.release()
                logger.debug(
                    f"Closed connection {conn_id}: {conn.client_ip} -> "
                    f"{conn.target_host}:{conn.target_port} "
                    f"(duration: {conn.duration:.2f}s, "
                    f"sent: {conn.bytes_sent}, recv: {conn.bytes_received})"
                )
                return conn
            return None

    def get_connection(self, conn_id: int) -> Optional[ConnectionInfo]:
        """Get connection info by ID."""
        return self._connections.get(conn_id)

    def get_all_connections(self) -> Dict[int, ConnectionInfo]:
        """Get all active connections."""
        return dict(self._connections)

    def get_client_traffic(self, client_ip: Optional[str] = None) -> Dict:
        """
        Get traffic statistics per client.

        Args:
            client_ip: Optional specific client IP, or all clients if None

        Returns:
            Traffic statistics
        """
        if client_ip:
            return self._client_traffic.get(client_ip, {"sent": 0, "received": 0})
        return dict(self._client_traffic)

    def get_total_traffic(self) -> Dict[str, int]:
        """Get total traffic statistics."""
        total_sent = sum(c.bytes_sent for c in self._connections.values())
        total_received = sum(c.bytes_received for c in self._connections.values())
        return {"sent": total_sent, "received": total_received}

    @property
    def active_count(self) -> int:
        """Get number of active connections."""
        return len(self._connections)

    @property
    def available_slots(self) -> int:
        """Get number of available connection slots."""
        return self.max_connections - self.active_count

    async def shutdown(self, timeout: float = 30.0) -> None:
        """
        Gracefully shutdown all connections.

        Args:
            timeout: Maximum time to wait for connections to close
        """
        self._shutting_down = True
        logger.info(f"Shutting down connection manager, {self.active_count} active connections")

        # Wait for connections to close
        start_time = time.time()
        while self._connections and (time.time() - start_time) < timeout:
            await asyncio.sleep(0.5)

        if self._connections:
            logger.warning(f"Forcing close of {len(self._connections)} remaining connections")
            self._connections.clear()

        logger.info("Connection manager shutdown complete")

    def is_shutting_down(self) -> bool:
        """Check if manager is shutting down."""
        return self._shutting_down


class GracefulShutdown:
    """Handle graceful shutdown of proxy gateway."""

    def __init__(self):
        self._shutdown_event = asyncio.Event()
        self._tasks: Set[asyncio.Task] = set()

    def add_task(self, task: asyncio.Task) -> None:
        """Add a task to track during shutdown."""
        self._tasks.add(task)
        task.add_done_callback(self._tasks.discard)

    def request_shutdown(self) -> None:
        """Request graceful shutdown."""
        logger.info("Shutdown requested")
        self._shutdown_event.set()

    def is_shutdown_requested(self) -> bool:
        """Check if shutdown has been requested."""
        return self._shutdown_event.is_set()

    async def wait_for_shutdown(self) -> None:
        """Wait for shutdown request."""
        await self._shutdown_event.wait()

    async def perform_shutdown(self, timeout: float = 30.0) -> None:
        """Perform graceful shutdown of all tasks."""
        logger.info(f"Performing graceful shutdown, waiting for {len(self._tasks)} tasks")

        # Cancel all tracked tasks
        for task in self._tasks:
            if not task.done():
                task.cancel()

        # Wait for tasks to complete
        if self._tasks:
            try:
                await asyncio.wait_for(
                    asyncio.gather(*self._tasks, return_exceptions=True),
                    timeout=timeout,
                )
            except asyncio.TimeoutError:
                logger.warning(f"Shutdown timed out after {timeout}s")

        logger.info("Graceful shutdown complete")


# Global instances
_connection_manager: Optional[ConnectionManager] = None
_graceful_shutdown: Optional[GracefulShutdown] = None


def get_connection_manager(max_connections: int = 200) -> ConnectionManager:
    """Get global connection manager instance."""
    global _connection_manager
    if _connection_manager is None:
        _connection_manager = ConnectionManager(max_connections)
    return _connection_manager


def get_graceful_shutdown() -> GracefulShutdown:
    """Get global graceful shutdown handler."""
    global _graceful_shutdown
    if _graceful_shutdown is None:
        _graceful_shutdown = GracefulShutdown()
    return _graceful_shutdown
