"""
Manual node selection strategy.
"""

from typing import List, Optional

from proxy_gateway.node_selector.base import NodeSelector
from proxy_gateway.subscription.parser import ProxyNode


class ManualNodeSelector(NodeSelector):
    """Manual node selection - always use a specified default node."""

    def __init__(
        self,
        nodes: Optional[List[ProxyNode]] = None,
        default_node_name: Optional[str] = None,
    ):
        """
        Initialize manual node selector.

        Args:
            nodes: Initial list of nodes
            default_node_name: Name of the default node to use
        """
        super().__init__(nodes)
        self._default_node_name = default_node_name

    def set_default_node(self, node_name: str) -> None:
        """Set the default node by name."""
        self._default_node_name = node_name

    def select(self, current_node: Optional[ProxyNode] = None) -> Optional[ProxyNode]:
        """
        Select the default node.

        If the default node is unavailable, returns None.
        For failover, use AutoNodeSelector instead.

        Args:
            current_node: Ignored for manual selection

        Returns:
            The default node if available, None otherwise
        """
        if not self._default_node_name:
            # No default set, return first available
            available = self.available_nodes
            return available[0] if available else None

        node = self.get_node_by_name(self._default_node_name)
        if node and node.available:
            return node

        # Default node is unavailable
        return None

    def get_strategy_name(self) -> str:
        """Get strategy name."""
        return "manual"

    @property
    def default_node_name(self) -> Optional[str]:
        """Get the name of the default node."""
        return self._default_node_name
