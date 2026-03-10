"""
Traffic statistics collector.
"""

import asyncio
import logging
import time
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Dict, List, Optional, Tuple

logger = logging.getLogger(__name__)


@dataclass
class TrafficStats:
    """Traffic statistics for a client."""

    client_ip: str
    bytes_sent: int = 0
    bytes_received: int = 0
    connection_count: int = 0
    last_activity: Optional[float] = None

    @property
    def total_bytes(self) -> int:
        """Total bytes transferred."""
        return self.bytes_sent + self.bytes_received

    def to_dict(self) -> Dict:
        """Convert to dictionary."""
        return {
            "client_ip": self.client_ip,
            "bytes_sent": self.bytes_sent,
            "bytes_received": self.bytes_received,
            "total_bytes": self.total_bytes,
            "connection_count": self.connection_count,
            "last_activity": self.last_activity,
        }


@dataclass
class TrafficRecord:
    """A single traffic record."""

    timestamp: float
    client_ip: str
    target: str
    bytes_sent: int
    bytes_received: int
    node: Optional[str] = None


class TrafficCollector:
    """Collect and aggregate traffic statistics."""

    def __init__(
        self,
        history_hours: int = 24,
        top_clients_count: int = 10,
    ):
        """
        Initialize traffic collector.

        Args:
            history_hours: Hours of history to keep
            top_clients_count: Number of top clients to track
        """
        self.history_hours = history_hours
        self.top_clients_count = top_clients_count

        # Current stats per client
        self._client_stats: Dict[str, TrafficStats] = defaultdict(
            lambda: TrafficStats(client_ip="")
        )

        # Historical records
        self._records: List[TrafficRecord] = []

        # Aggregated stats by period
        self._hourly_stats: Dict[str, Dict[str, TrafficStats]] = {}
        self._daily_stats: Dict[str, Dict[str, TrafficStats]] = {}

        # Total stats
        self._total_sent: int = 0
        self._total_received: int = 0

    def record(
        self,
        client_ip: str,
        target: str,
        bytes_sent: int,
        bytes_received: int,
        node: Optional[str] = None,
    ) -> None:
        """
        Record traffic data.

        Args:
            client_ip: Client IP address
            target: Target host:port
            bytes_sent: Bytes sent to target
            bytes_received: Bytes received from target
            node: Proxy node used (if any)
        """
        now = time.time()

        # Update client stats
        stats = self._client_stats[client_ip]
        stats.client_ip = client_ip
        stats.bytes_sent += bytes_sent
        stats.bytes_received += bytes_received
        stats.connection_count += 1
        stats.last_activity = now

        # Update totals
        self._total_sent += bytes_sent
        self._total_received += bytes_received

        # Add record
        record = TrafficRecord(
            timestamp=now,
            client_ip=client_ip,
            target=target,
            bytes_sent=bytes_sent,
            bytes_received=bytes_received,
            node=node,
        )
        self._records.append(record)

        # Update hourly stats
        hour_key = datetime.now().strftime("%Y-%m-%d %H:00")
        if hour_key not in self._hourly_stats:
            self._hourly_stats[hour_key] = {}
        if client_ip not in self._hourly_stats[hour_key]:
            self._hourly_stats[hour_key][client_ip] = TrafficStats(client_ip=client_ip)

        hourly = self._hourly_stats[hour_key][client_ip]
        hourly.bytes_sent += bytes_sent
        hourly.bytes_received += bytes_received
        hourly.connection_count += 1

        # Update daily stats
        day_key = datetime.now().strftime("%Y-%m-%d")
        if day_key not in self._daily_stats:
            self._daily_stats[day_key] = {}
        if client_ip not in self._daily_stats[day_key]:
            self._daily_stats[day_key][client_ip] = TrafficStats(client_ip=client_ip)

        daily = self._daily_stats[day_key][client_ip]
        daily.bytes_sent += bytes_sent
        daily.bytes_received += bytes_received
        daily.connection_count += 1

        # Cleanup old records periodically
        self._cleanup_if_needed()

    def _cleanup_if_needed(self) -> None:
        """Cleanup old records if needed."""
        if len(self._records) > 10000:
            cutoff = time.time() - (self.history_hours * 3600)
            self._records = [r for r in self._records if r.timestamp > cutoff]

            # Cleanup old hourly stats
            cutoff_date = datetime.now() - timedelta(hours=self.history_hours)
            for key in list(self._hourly_stats.keys()):
                try:
                    key_date = datetime.strptime(key, "%Y-%m-%d %H:00")
                    if key_date < cutoff_date:
                        del self._hourly_stats[key]
                except ValueError:
                    pass

    def get_client_stats(self, client_ip: str) -> Optional[TrafficStats]:
        """Get stats for a specific client."""
        return self._client_stats.get(client_ip)

    def get_all_client_stats(self) -> Dict[str, TrafficStats]:
        """Get stats for all clients."""
        return dict(self._client_stats)

    def get_top_clients(self, limit: Optional[int] = None) -> List[TrafficStats]:
        """Get top clients by traffic."""
        limit = limit or self.top_clients_count
        sorted_stats = sorted(
            self._client_stats.values(),
            key=lambda s: s.total_bytes,
            reverse=True,
        )
        return sorted_stats[:limit]

    def get_hourly_stats(self, hours: int = 24) -> Dict[str, Dict[str, TrafficStats]]:
        """Get hourly aggregated stats."""
        cutoff = datetime.now() - timedelta(hours=hours)
        return {
            k: v for k, v in self._hourly_stats.items()
            if datetime.strptime(k, "%Y-%m-%d %H:00") >= cutoff
        }

    def get_daily_stats(self, days: int = 7) -> Dict[str, Dict[str, TrafficStats]]:
        """Get daily aggregated stats."""
        cutoff = datetime.now() - timedelta(days=days)
        return {
            k: v for k, v in self._daily_stats.items()
            if datetime.strptime(k, "%Y-%m-%d") >= cutoff
        }

    def get_total_stats(self) -> Dict[str, int]:
        """Get total traffic stats."""
        return {
            "total_sent": self._total_sent,
            "total_received": self._total_received,
            "total_bytes": self._total_sent + self._total_received,
            "client_count": len(self._client_stats),
        }

    def get_summary(self) -> Dict:
        """Get traffic summary."""
        return {
            "totals": self.get_total_stats(),
            "top_clients": [s.to_dict() for s in self.get_top_clients()],
            "active_clients": len([
                s for s in self._client_stats.values()
                if s.last_activity and time.time() - s.last_activity < 3600
            ]),
        }

    def reset(self) -> None:
        """Reset all statistics."""
        self._client_stats.clear()
        self._records.clear()
        self._hourly_stats.clear()
        self._daily_stats.clear()
        self._total_sent = 0
        self._total_received = 0
        logger.info("Traffic statistics reset")
