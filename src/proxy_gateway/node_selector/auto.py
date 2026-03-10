"""
Automatic node selection strategy with latency-based selection and failover.
"""

import asyncio
import logging
import socket
import time
from typing import Dict, List, Optional

from proxy_gateway.node_selector.base import NodeSelector
from proxy_gateway.subscription.parser import ProxyNode

logger = logging.getLogger(__name__)


class AutoNodeSelector(NodeSelector):
    """Automatic node selection based on latency with failover support."""

    def __init__(
        self,
        nodes: Optional[List[ProxyNode]] = None,
        latency_test_interval: int = 300,  # 5 minutes
        latency_test_url: str = "http://www.gstatic.com/generate_204",
        latency_timeout: float = 5.0,
    ):
        """
        Initialize auto node selector.

        Args:
            nodes: Initial list of nodes
            latency_test_interval: Seconds between latency tests
            latency_test_url: URL to test latency against
            latency_timeout: Timeout for latency tests
        """
        super().__init__(nodes)
        self.latency_test_interval = latency_test_interval
        self.latency_test_url = latency_test_url
        self.latency_timeout = latency_timeout

        self._latency_cache: Dict[str, float] = {}
        self._last_latency_test: float = 0
        self._testing = False

    def select(self, current_node: Optional[ProxyNode] = None) -> Optional[ProxyNode]:
        """
        Select the best available node based on latency.

        Args:
            current_node: Currently used node (for context, not used in basic selection)

        Returns:
            Best available node, or None if no nodes available
        """
        available = self.available_nodes
        if not available:
            return None

        # Sort by latency (lowest first), nodes without latency go last
        def sort_key(node: ProxyNode) -> float:
            latency = self._latency_cache.get(node.name, node.latency)
            if latency is None:
                return float('inf')
            return latency

        sorted_nodes = sorted(available, key=sort_key)
        return sorted_nodes[0]

    def get_strategy_name(self) -> str:
        """Get strategy name."""
        return "auto"

    async def test_all_latencies(self) -> Dict[str, Optional[float]]:
        """
        Test latency for all nodes.

        Returns:
            Dict mapping node names to latency values
        """
        if self._testing:
            logger.debug("Latency test already in progress")
            return self._latency_cache

        self._testing = True
        results = {}

        try:
            # Test all nodes in parallel with concurrency limit
            semaphore = asyncio.Semaphore(5)

            async def test_node(node: ProxyNode) -> tuple[str, Optional[float]]:
                async with semaphore:
                    latency = await self._test_node_latency(node)
                    return node.name, latency

            tasks = [test_node(node) for node in self._nodes]
            completed = await asyncio.gather(*tasks, return_exceptions=True)

            for result in completed:
                if isinstance(result, Exception):
                    continue
                name, latency = result
                results[name] = latency
                if latency is not None:
                    self._latency_cache[name] = latency
                    # Update node's latency
                    node = self.get_node_by_name(name)
                    if node:
                        node.latency = latency
                        node.last_check = time.time()
                else:
                    # Node failed latency test
                    self.mark_node_failed(name)

            self._last_latency_test = time.time()

        finally:
            self._testing = False

        return results

    async def _test_node_latency(self, node: ProxyNode) -> Optional[float]:
        """
        Test latency to a specific node.

        Args:
            node: Node to test

        Returns:
            Latency in milliseconds, or None if failed
        """
        # Simple TCP connect test
        start = time.time()
        try:
            # Use asyncio to connect with timeout
            reader, writer = await asyncio.wait_for(
                asyncio.open_connection(node.server, node.port),
                timeout=self.latency_timeout,
            )
            writer.close()
            await writer.wait_closed()

            latency = (time.time() - start) * 1000  # Convert to ms
            logger.debug(f"Node {node.name} latency: {latency:.2f}ms")
            return latency

        except Exception as e:
            logger.debug(f"Node {node.name} latency test failed: {e}")
            return None

    def should_retest(self) -> bool:
        """Check if latency should be retested based on interval."""
        if self._testing:
            return False
        return time.time() - self._last_latency_test >= self.latency_test_interval

    def get_node_latency(self, node_name: str) -> Optional[float]:
        """Get cached latency for a node."""
        return self._latency_cache.get(node_name)

    def get_all_latencies(self) -> Dict[str, Optional[float]]:
        """Get all cached latencies."""
        return dict(self._latency_cache)

    async def start_background_testing(self) -> None:
        """Start background latency testing loop."""
        while True:
            try:
                await asyncio.sleep(self.latency_test_interval)
                if self._nodes:
                    logger.info("Running scheduled latency test")
                    await self.test_all_latencies()
            except asyncio.CancelledError:
                break
            except Exception as e:
                logger.error(f"Error in latency testing: {e}")


def create_node_selector(
    mode: str,
    nodes: Optional[List[ProxyNode]] = None,
    default_node: Optional[str] = None,
) -> NodeSelector:
    """
    Factory function to create a node selector.

    Args:
        mode: Selection mode ("manual" or "auto")
        nodes: Initial node list
        default_node: Default node for manual mode

    Returns:
        NodeSelector instance
    """
    if mode == "manual":
        return ManualNodeSelector(nodes=nodes, default_node_name=default_node)
    else:
        return AutoNodeSelector(nodes=nodes)
