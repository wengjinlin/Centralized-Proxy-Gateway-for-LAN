"""
DNS resolver with DoH support and domestic/remote split.
"""

import asyncio
import logging
import time
from dataclasses import dataclass
from typing import Dict, List, Optional, Tuple

import aiohttp
import dns.asyncresolver
import dns.exception
import dns.resolver

logger = logging.getLogger(__name__)


@dataclass
class DNSResult:
    """DNS resolution result."""

    domain: str
    ips: List[str]
    ttl: int
    from_cache: bool = False
    resolver: str = ""


class DNSCache:
    """DNS cache with TTL support."""

    def __init__(self, max_size: int = 10000, default_ttl: int = 300):
        """
        Initialize DNS cache.

        Args:
            max_size: Maximum cache entries
            default_ttl: Default TTL in seconds
        """
        self.max_size = max_size
        self.default_ttl = default_ttl
        self._cache: Dict[str, Tuple[List[str], float, int]] = {}  # domain -> (ips, expire_time, ttl)

    def get(self, domain: str) -> Optional[DNSResult]:
        """Get cached DNS result if not expired."""
        if domain not in self._cache:
            return None

        ips, expire_time, ttl = self._cache[domain]
        if time.time() > expire_time:
            del self._cache[domain]
            return None

        return DNSResult(
            domain=domain,
            ips=ips,
            ttl=ttl,
            from_cache=True,
        )

    def set(self, domain: str, ips: List[str], ttl: Optional[int] = None) -> None:
        """Cache DNS result."""
        if len(self._cache) >= self.max_size:
            # Remove oldest entries
            sorted_items = sorted(self._cache.items(), key=lambda x: x[1][1])
            for key, _ in sorted_items[:self.max_size // 10]:
                del self._cache[key]

        actual_ttl = ttl or self.default_ttl
        expire_time = time.time() + actual_ttl
        self._cache[domain] = (ips, expire_time, actual_ttl)

    def invalidate(self, domain: str) -> None:
        """Invalidate cached entry."""
        self._cache.pop(domain, None)

    def clear(self) -> None:
        """Clear all cached entries."""
        self._cache.clear()

    @property
    def size(self) -> int:
        """Get current cache size."""
        return len(self._cache)


class DoHResolver:
    """DNS over HTTPS resolver."""

    def __init__(
        self,
        doh_url: str = "https://dns.google/dns-query",
        timeout: float = 5.0,
    ):
        """
        Initialize DoH resolver.

        Args:
            doh_url: DoH server URL
            timeout: Request timeout
        """
        self.doh_url = doh_url
        self.timeout = timeout
        self._session: Optional[aiohttp.ClientSession] = None

    async def _get_session(self) -> aiohttp.ClientSession:
        """Get or create HTTP session."""
        if self._session is None or self._session.closed:
            timeout = aiohttp.ClientTimeout(total=self.timeout)
            self._session = aiohttp.ClientSession(
                timeout=timeout,
                headers={
                    "Accept": "application/dns-json",
                    "User-Agent": "ProxyGateway/1.0",
                },
            )
        return self._session

    async def resolve(self, domain: str, record_type: str = "A") -> Optional[List[str]]:
        """
        Resolve domain using DoH.

        Args:
            domain: Domain to resolve
            record_type: DNS record type (A, AAAA)

        Returns:
            List of IP addresses
        """
        session = await self._get_session()

        try:
            params = {"name": domain, "type": record_type}
            async with session.get(self.doh_url, params=params) as response:
                if response.status == 200:
                    data = await response.json()
                    answers = data.get("Answer", [])
                    return [a["data"] for a in answers if "data" in a]
                else:
                    logger.debug(f"DoH query failed: {response.status}")
                    return None

        except Exception as e:
            logger.debug(f"DoH resolution error for {domain}: {e}")
            return None

    async def close(self) -> None:
        """Close HTTP session."""
        if self._session and not self._session.closed:
            await self._session.close()


class SplitDNSResolver:
    """DNS resolver with domestic/remote split resolution."""

    def __init__(
        self,
        remote_doh_url: str = "https://dns.google/dns-query",
        domestic_doh_url: str = "https://dns.alidns.com/dns-query",
        cache_ttl: int = 300,
        timeout: float = 5.0,
    ):
        """
        Initialize split DNS resolver.

        Args:
            remote_doh_url: DoH URL for remote resolution
            domestic_doh_url: DoH URL for domestic resolution
            cache_ttl: Cache TTL in seconds
            timeout: Resolution timeout
        """
        self.cache = DNSCache(default_ttl=cache_ttl)
        self.remote_resolver = DoHResolver(remote_doh_url, timeout)
        self.domestic_resolver = DoHResolver(domestic_doh_url, timeout)
        self.timeout = timeout

    async def resolve(
        self,
        domain: str,
        use_remote: bool = False,
    ) -> Optional[DNSResult]:
        """
        Resolve a domain.

        Args:
            domain: Domain to resolve
            use_remote: Whether to use remote DNS (for proxy domains)

        Returns:
            DNS result or None
        """
        # Check cache first
        cached = self.cache.get(domain)
        if cached:
            return cached

        # Choose resolver
        resolver = self.remote_resolver if use_remote else self.domestic_resolver
        resolver_name = "remote" if use_remote else "domestic"

        try:
            # Try IPv4 first
            ips = await resolver.resolve(domain, "A")

            if ips:
                result = DNSResult(
                    domain=domain,
                    ips=ips,
                    ttl=300,
                    from_cache=False,
                    resolver=resolver_name,
                )
                self.cache.set(domain, ips)
                return result
            else:
                return None

        except Exception as e:
            logger.error(f"DNS resolution failed for {domain}: {e}")
            return None

    async def resolve_for_routing(
        self,
        domain: str,
        should_proxy: bool,
    ) -> Optional[DNSResult]:
        """
        Resolve domain with appropriate DNS based on routing decision.

        Args:
            domain: Domain to resolve
            should_proxy: Whether domain will be proxied

        Returns:
            DNS result
        """
        # If going through proxy, use remote DNS to avoid pollution
        use_remote = should_proxy
        return await self.resolve(domain, use_remote=use_remote)

    def invalidate(self, domain: str) -> None:
        """Invalidate cached DNS entry."""
        self.cache.invalidate(domain)

    def clear_cache(self) -> None:
        """Clear DNS cache."""
        self.cache.clear()

    async def close(self) -> None:
        """Close resolvers."""
        await self.remote_resolver.close()
        await self.domestic_resolver.close()


# Global resolver instance
_resolver: Optional[SplitDNSResolver] = None


def get_dns_resolver(
    remote_doh_url: str = "https://dns.google/dns-query",
    domestic_doh_url: str = "https://dns.alidns.com/dns-query",
) -> SplitDNSResolver:
    """Get global DNS resolver instance."""
    global _resolver
    if _resolver is None:
        _resolver = SplitDNSResolver(remote_doh_url, domestic_doh_url)
    return _resolver
