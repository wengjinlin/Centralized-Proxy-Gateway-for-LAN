"""
Subscription URL fetcher with retry logic.
"""

import asyncio
import base64
import logging
from typing import Optional

import aiohttp

logger = logging.getLogger(__name__)


class SubscriptionFetcher:
    """Fetch subscription content from URL."""

    def __init__(
        self,
        timeout: float = 30.0,
        retry_count: int = 3,
        retry_delay: float = 60.0,
    ):
        """
        Initialize subscription fetcher.

        Args:
            timeout: Request timeout in seconds
            retry_count: Number of retry attempts
            retry_delay: Delay between retries in seconds
        """
        self.timeout = timeout
        self.retry_count = retry_count
        self.retry_delay = retry_delay
        self._session: Optional[aiohttp.ClientSession] = None

    async def _get_session(self) -> aiohttp.ClientSession:
        """Get or create HTTP session."""
        if self._session is None or self._session.closed:
            timeout = aiohttp.ClientTimeout(total=self.timeout)
            self._session = aiohttp.ClientSession(
                timeout=timeout,
                headers={
                    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) ProxyGateway/1.0",
                    "Accept": "*/*",
                },
            )
        return self._session

    async def close(self) -> None:
        """Close HTTP session."""
        if self._session and not self._session.closed:
            await self._session.close()
            self._session = None

    async def fetch(self, url: str) -> Optional[str]:
        """
        Fetch subscription content from URL with retry logic.

        Args:
            url: Subscription URL

        Returns:
            Subscription content as string, or None if failed
        """
        session = await self._get_session()

        for attempt in range(1, self.retry_count + 1):
            try:
                logger.info(f"Fetching subscription from {url} (attempt {attempt}/{self.retry_count})")

                async with session.get(url) as response:
                    if response.status == 200:
                        content = await response.text()

                        # Try to decode base64 if content looks encoded
                        decoded = self._try_decode_base64(content)
                        if decoded:
                            content = decoded

                        logger.info(f"Successfully fetched subscription ({len(content)} bytes)")
                        return content
                    else:
                        logger.warning(f"Subscription fetch failed with status {response.status}")

            except asyncio.TimeoutError:
                logger.warning(f"Subscription fetch timed out (attempt {attempt})")
            except aiohttp.ClientError as e:
                logger.warning(f"Subscription fetch error (attempt {attempt}): {e}")
            except Exception as e:
                logger.error(f"Unexpected error fetching subscription: {e}")

            # Wait before retry
            if attempt < self.retry_count:
                logger.info(f"Retrying in {self.retry_delay} seconds...")
                await asyncio.sleep(self.retry_delay)

        logger.error(f"Failed to fetch subscription after {self.retry_count} attempts")
        return None

    def _try_decode_base64(self, content: str) -> Optional[str]:
        """Try to decode base64 content."""
        try:
            # Remove whitespace
            content = content.strip()

            # Check if it looks like base64 (no spaces, mostly alphanumeric)
            if " " in content or "\n" in content[:100]:
                return None

            # Add padding if needed
            padding = 4 - len(content) % 4
            if padding != 4:
                content += "=" * padding

            decoded = base64.b64decode(content).decode("utf-8")

            # Verify it looks like valid content
            if decoded and ("vmess://" in decoded or "vless://" in decoded or
                           "ss://" in decoded or "trojan://" in decoded or
                           "proxies:" in decoded):
                return decoded

        except Exception:
            pass

        return None

    async def fetch_with_info(self, url: str) -> tuple[Optional[str], dict]:
        """
        Fetch subscription with metadata.

        Returns:
            Tuple of (content, info_dict)
        """
        session = await self._get_session()
        info = {
            "url": url,
            "status": None,
            "headers": {},
            "content_length": 0,
        }

        try:
            async with session.get(url) as response:
                info["status"] = response.status
                info["headers"] = dict(response.headers)

                if response.status == 200:
                    content = await response.text()
                    info["content_length"] = len(content)

                    decoded = self._try_decode_base64(content)
                    if decoded:
                        content = decoded

                    return content, info
                else:
                    return None, info

        except Exception as e:
            info["error"] = str(e)
            return None, info
