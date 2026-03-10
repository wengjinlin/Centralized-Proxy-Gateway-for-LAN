"""
Subscription scheduler for automatic updates.
"""

import asyncio
import logging
from datetime import datetime
from pathlib import Path
from typing import Callable, List, Optional

import yaml

from proxy_gateway.subscription.fetcher import SubscriptionFetcher
from proxy_gateway.subscription.parser import ProxyNode, SubscriptionParser

logger = logging.getLogger(__name__)


class NodeStorage:
    """Storage for proxy nodes."""

    def __init__(self, cache_path: Optional[str] = None):
        """
        Initialize node storage.

        Args:
            cache_path: Path to cache file
        """
        self.cache_path = Path(cache_path) if cache_path else None
        self._nodes: List[ProxyNode] = []
        self._last_update: Optional[datetime] = None

    def save(self, nodes: List[ProxyNode]) -> None:
        """Save nodes to storage and cache file."""
        self._nodes = nodes
        self._last_update = datetime.now()

        if self.cache_path:
            self._save_to_cache(nodes)

    def _save_to_cache(self, nodes: List[ProxyNode]) -> None:
        """Save nodes to cache file."""
        try:
            self.cache_path.parent.mkdir(parents=True, exist_ok=True)

            data = {
                "last_update": self._last_update.isoformat() if self._last_update else None,
                "nodes": [n.to_clash_dict() for n in nodes],
            }

            with open(self.cache_path, "w", encoding="utf-8") as f:
                yaml.safe_dump(data, f, allow_unicode=True, default_flow_style=False)

            logger.info(f"Saved {len(nodes)} nodes to cache")

        except Exception as e:
            logger.error(f"Failed to save nodes to cache: {e}")

    def load(self) -> List[ProxyNode]:
        """Load nodes from cache file."""
        if not self.cache_path or not self.cache_path.exists():
            return []

        try:
            with open(self.cache_path, "r", encoding="utf-8") as f:
                data = yaml.safe_load(f) or {}

            parser = SubscriptionParser()
            nodes = [parser._parse_clash_proxy(n) for n in data.get("nodes", [])]
            nodes = [n for n in nodes if n is not None]

            if data.get("last_update"):
                self._last_update = datetime.fromisoformat(data["last_update"])

            self._nodes = nodes
            logger.info(f"Loaded {len(nodes)} nodes from cache")
            return nodes

        except Exception as e:
            logger.error(f"Failed to load nodes from cache: {e}")
            return []

    @property
    def nodes(self) -> List[ProxyNode]:
        """Get current nodes."""
        return self._nodes

    @property
    def last_update(self) -> Optional[datetime]:
        """Get last update time."""
        return self._last_update


class SubscriptionScheduler:
    """Scheduler for automatic subscription updates."""

    def __init__(
        self,
        fetcher: SubscriptionFetcher,
        parser: SubscriptionParser,
        storage: NodeStorage,
        update_interval_hours: int = 24,
        on_update: Optional[Callable[[List[ProxyNode]], None]] = None,
    ):
        """
        Initialize subscription scheduler.

        Args:
            fetcher: Subscription fetcher instance
            parser: Subscription parser instance
            storage: Node storage instance
            update_interval_hours: Update interval in hours
            on_update: Callback when nodes are updated
        """
        self.fetcher = fetcher
        self.parser = parser
        self.storage = storage
        self.update_interval_hours = update_interval_hours
        self.on_update = on_update

        self._subscription_url: Optional[str] = None
        self._running = False
        self._task: Optional[asyncio.Task] = None

    @property
    def nodes(self) -> List[ProxyNode]:
        """Get current nodes."""
        return self.storage.nodes

    @property
    def last_update(self) -> Optional[datetime]:
        """Get last update time."""
        return self.storage.last_update

    async def update(self, url: Optional[str] = None) -> List[ProxyNode]:
        """
        Manually trigger subscription update.

        Args:
            url: Optional URL to use (overrides stored URL)

        Returns:
            Updated node list
        """
        target_url = url or self._subscription_url
        if not target_url:
            logger.warning("No subscription URL configured")
            return self.storage.nodes

        logger.info(f"Updating subscription from {target_url}")

        content = await self.fetcher.fetch(target_url)
        if content:
            nodes = self.parser.parse(content)
            if nodes:
                self.storage.save(nodes)
                logger.info(f"Subscription updated with {len(nodes)} nodes")

                if self.on_update:
                    try:
                        if asyncio.iscoroutinefunction(self.on_update):
                            await self.on_update(nodes)
                        else:
                            self.on_update(nodes)
                    except Exception as e:
                        logger.error(f"Error in update callback: {e}")

                return nodes
            else:
                logger.warning("No nodes parsed from subscription")
        else:
            logger.warning("Failed to fetch subscription content, keeping existing nodes")

        return self.storage.nodes

    def set_subscription_url(self, url: str) -> None:
        """Set subscription URL."""
        self._subscription_url = url

    async def start(self, initial_update: bool = True) -> None:
        """
        Start automatic update scheduler.

        Args:
            initial_update: Whether to perform an initial update
        """
        if self._running:
            logger.warning("Scheduler already running")
            return

        self._running = True

        # Load cached nodes first
        cached = self.storage.load()
        if cached:
            logger.info(f"Loaded {len(cached)} cached nodes")
            if self.on_update:
                try:
                    if asyncio.iscoroutinefunction(self.on_update):
                        await self.on_update(cached)
                    else:
                        self.on_update(cached)
                except Exception as e:
                    logger.error(f"Error in update callback: {e}")

        # Initial update
        if initial_update and self._subscription_url:
            await self.update()

        # Start periodic updates
        self._task = asyncio.create_task(self._update_loop())
        logger.info(f"Subscription scheduler started (interval: {self.update_interval_hours}h)")

    async def stop(self) -> None:
        """Stop the scheduler."""
        self._running = False
        if self._task:
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass
        await self.fetcher.close()
        logger.info("Subscription scheduler stopped")

    async def _update_loop(self) -> None:
        """Periodic update loop."""
        while self._running:
            try:
                # Wait for next update interval
                await asyncio.sleep(self.update_interval_hours * 3600)

                if self._running and self._subscription_url:
                    logger.info("Scheduled subscription update")
                    await self.update()

            except asyncio.CancelledError:
                break
            except Exception as e:
                logger.error(f"Error in update loop: {e}")
                await asyncio.sleep(60)  # Wait before retry

    @property
    def is_running(self) -> bool:
        """Check if scheduler is running."""
        return self._running
