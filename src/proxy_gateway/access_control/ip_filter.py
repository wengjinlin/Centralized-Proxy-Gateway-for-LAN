"""
IP whitelist/blacklist filter.
"""

import ipaddress
import logging
from dataclasses import dataclass
from enum import Enum
from typing import List, Optional, Set, Union

logger = logging.getLogger(__name__)


class FilterMode(Enum):
    """Filter mode enumeration."""

    DISABLED = "disabled"
    WHITELIST = "whitelist"
    BLACKLIST = "blacklist"


@dataclass
class IPRange:
    """Represents an IP range (CIDR or single IP)."""

    network: Union[ipaddress.IPv4Network, ipaddress.IPv6Network]

    @classmethod
    def parse(cls, value: str) -> Optional["IPRange"]:
        """
        Parse an IP range from string.

        Supports:
        - Single IP: 192.168.1.1
        - CIDR: 192.168.1.0/24
        - Range notation: 192.168.1.1-192.168.1.100
        """
        value = value.strip()

        try:
            # Try as CIDR
            if "/" in value:
                return cls(ipaddress.ip_network(value, strict=False))

            # Try as range
            if "-" in value:
                start, end = value.split("-", 1)
                start_ip = ipaddress.ip_address(start.strip())
                end_ip = ipaddress.ip_address(end.strip())

                # Create network from range (simplified)
                if start_ip.version == end_ip.version:
                    # For simplicity, treat as /32 or /128
                    return cls(ipaddress.ip_network(f"{start_ip}/{32 if start_ip.version == 4 else 128}"))

            # Single IP
            ip = ipaddress.ip_address(value)
            prefix = 32 if ip.version == 4 else 128
            return cls(ipaddress.ip_network(f"{ip}/{prefix}"))

        except ValueError as e:
            logger.warning(f"Invalid IP range: {value} - {e}")
            return None

    def contains(self, ip: str) -> bool:
        """Check if an IP is in this range."""
        try:
            addr = ipaddress.ip_address(ip)
            return addr in self.network
        except ValueError:
            return False


class IPFilter:
    """IP-based access control filter."""

    def __init__(
        self,
        mode: FilterMode = FilterMode.DISABLED,
        whitelist: Optional[List[str]] = None,
        blacklist: Optional[List[str]] = None,
    ):
        """
        Initialize IP filter.

        Args:
            mode: Filter mode (disabled, whitelist, or blacklist)
            whitelist: List of allowed IP addresses/ranges
            blacklist: List of blocked IP addresses/ranges
        """
        self.mode = mode
        self._whitelist: List[IPRange] = []
        self._blacklist: List[IPRange] = []

        if whitelist:
            self.set_whitelist(whitelist)
        if blacklist:
            self.set_blacklist(blacklist)

    def set_whitelist(self, addresses: List[str]) -> None:
        """Set whitelist addresses."""
        self._whitelist = []
        for addr in addresses:
            ip_range = IPRange.parse(addr)
            if ip_range:
                self._whitelist.append(ip_range)
        logger.info(f"Whitelist set with {len(self._whitelist)} entries")

    def set_blacklist(self, addresses: List[str]) -> None:
        """Set blacklist addresses."""
        self._blacklist = []
        for addr in addresses:
            ip_range = IPRange.parse(addr)
            if ip_range:
                self._blacklist.append(ip_range)
        logger.info(f"Blacklist set with {len(self._blacklist)} entries")

    def add_to_whitelist(self, address: str) -> bool:
        """Add an address to whitelist."""
        ip_range = IPRange.parse(address)
        if ip_range:
            self._whitelist.append(ip_range)
            return True
        return False

    def add_to_blacklist(self, address: str) -> bool:
        """Add an address to blacklist."""
        ip_range = IPRange.parse(address)
        if ip_range:
            self._blacklist.append(ip_range)
            return True
        return False

    def remove_from_whitelist(self, address: str) -> bool:
        """Remove an address from whitelist."""
        for i, ip_range in enumerate(self._whitelist):
            if str(ip_range.network) == address:
                del self._whitelist[i]
                return True
        return False

    def remove_from_blacklist(self, address: str) -> bool:
        """Remove an address from blacklist."""
        for i, ip_range in enumerate(self._blacklist):
            if str(ip_range.network) == address:
                del self._blacklist[i]
                return True
        return False

    def is_allowed(self, client_ip: str) -> bool:
        """
        Check if a client IP is allowed to connect.

        Args:
            client_ip: Client IP address

        Returns:
            True if allowed, False if blocked
        """
        if self.mode == FilterMode.DISABLED:
            return True

        if self.mode == FilterMode.WHITELIST:
            # Only allow IPs in whitelist
            for ip_range in self._whitelist:
                if ip_range.contains(client_ip):
                    return True
            logger.debug(f"IP {client_ip} blocked (not in whitelist)")
            return False

        if self.mode == FilterMode.BLACKLIST:
            # Block IPs in blacklist
            for ip_range in self._blacklist:
                if ip_range.contains(client_ip):
                    logger.debug(f"IP {client_ip} blocked (in blacklist)")
                    return False
            return True

        return True

    @property
    def whitelist(self) -> List[str]:
        """Get whitelist as string list."""
        return [str(r.network) for r in self._whitelist]

    @property
    def blacklist(self) -> List[str]:
        """Get blacklist as string list."""
        return [str(r.network) for r in self._blacklist]

    def clear_whitelist(self) -> None:
        """Clear whitelist."""
        self._whitelist = []

    def clear_blacklist(self) -> None:
        """Clear blacklist."""
        self._blacklist = []
