"""
Base class and interface for node selectors.
"""

import logging
from abc import ABC, abstractmethod
from typing import List, Optional

from proxy_gateway.subscription.parser import ProxyNode

logger = logging.getLogger(__name__)


class NodeSelector(ABC):
    """Abstract base class for node selection strategies."""

    def __init__(self, nodes: Optional[List[ProxyNode]] = None):
        """
        Initialize node selector.

        Args:
            nodes: Initial list of nodes
        """
        self._nodes: List[ProxyNode] = nodes or []

    def set_nodes(self, nodes: List[ProxyNode]) -> None:
        """Update the list of available nodes."""
        self._nodes = nodes
        logger.debug(f"Node selector updated with {len(nodes)} nodes")

    @property
    def nodes(self) -> List[ProxyNode]:
        """Get current node list."""
        return self._nodes

    @property
    def available_nodes(self) -> List[ProxyNode]:
        """Get list of available (non-failed) nodes."""
        return [n for n in self._nodes if n.available]

    def get_node_by_name(self, name: str) -> Optional[ProxyNode]:
        """Get a node by its name."""
        for node in self._nodes:
            if node.name == name:
                return node
        return None

    def mark_node_failed(self, node_name: str) -> None:
        """Mark a node as failed/unavailable."""
        node = self.get_node_by_name(node_name)
        if node:
            node.available = False
            logger.warning(f"Node marked as failed: {node_name}")

    def mark_node_available(self, node_name: str) -> None:
        """Mark a node as available."""
        node = self.get_node_by_name(node_name)
        if node:
            node.available = True
            logger.info(f"Node marked as available: {node_name}")

    def reset_all_nodes(self) -> None:
        """Reset all nodes to available state."""
        for node in self._nodes:
            node.available = True
        logger.info("All nodes reset to available state")

    @abstractmethod
    def select(self, current_node: Optional[ProxyNode] = None) -> Optional[ProxyNode]:
        """
        Select a node based on the strategy.

        Args:
            current_node: Currently used node (for failover context)

        Returns:
            Selected node, or None if no nodes available
        """
        pass

    @abstractmethod
    def get_strategy_name(self) -> str:
        """Get the name of this selection strategy."""
        pass
