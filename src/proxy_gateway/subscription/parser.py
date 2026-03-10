"""
Subscription parser supporting Base64 and Clash YAML formats.
"""

import base64
import json
import logging
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Dict, List, Optional
from urllib.parse import parse_qs, urlparse

import yaml

logger = logging.getLogger(__name__)


class ProxyType(Enum):
    """Proxy protocol types."""

    VMESS = "vmess"
    VLESS = "vless"
    SHADOWSOCKS = "ss"
    TROJAN = "trojan"
    HTTP = "http"
    SOCKS5 = "socks5"
    SSR = "ssr"


@dataclass
class ProxyNode:
    """Represents a proxy node."""

    name: str
    type: ProxyType
    server: str
    port: int
    uuid: Optional[str] = None
    alter_id: int = 0
    security: str = "auto"
    cipher: Optional[str] = None
    password: Optional[str] = None
    network: str = "tcp"
    host: Optional[str] = None
    path: Optional[str] = None
    tls: bool = False
    sni: Optional[str] = None
    skip_cert_verify: bool = False
    udp: bool = True
    extra: Dict[str, Any] = field(default_factory=dict)

    # Runtime state
    latency: Optional[float] = None
    available: bool = True
    last_check: Optional[float] = None

    def to_clash_dict(self) -> Dict[str, Any]:
        """Convert to Clash proxy dict format."""
        result = {
            "name": self.name,
            "type": self.type.value,
            "server": self.server,
            "port": self.port,
        }

        if self.type == ProxyType.VMESS:
            result.update({
                "uuid": self.uuid,
                "alterId": self.alter_id,
                "cipher": self.cipher or "auto",
                "network": self.network,
                "tls": self.tls,
            })
            if self.host:
                result["ws-opts"] = {"headers": {"Host": self.host}}
            if self.path:
                if "ws-opts" not in result:
                    result["ws-opts"] = {}
                result["ws-opts"]["path"] = self.path
            if self.sni:
                result["servername"] = self.sni

        elif self.type == ProxyType.SHADOWSOCKS:
            result.update({
                "cipher": self.cipher,
                "password": self.password,
            })

        elif self.type == ProxyType.TROJAN:
            result.update({
                "password": self.password,
                "sni": self.sni or self.server,
                "skip-cert-verify": self.skip_cert_verify,
            })

        elif self.type == ProxyType.VLESS:
            result.update({
                "uuid": self.uuid,
                "network": self.network,
                "tls": self.tls,
                "skip-cert-verify": self.skip_cert_verify,
            })

        result.update(self.extra)
        return result


class SubscriptionParser:
    """Parse subscription content to extract proxy nodes."""

    def parse(self, content: str) -> List[ProxyNode]:
        """
        Parse subscription content.

        Args:
            content: Raw subscription content

        Returns:
            List of proxy nodes
        """
        content = content.strip()

        # Try different formats
        nodes = []

        # Try YAML (Clash format)
        if content.startswith(("proxies:", "port:", "Proxy:")):
            nodes = self._parse_clash_yaml(content)

        # Try base64 encoded links
        if not nodes:
            decoded = self._try_decode_base64(content)
            if decoded:
                nodes = self._parse_links(decoded)
            else:
                nodes = self._parse_links(content)

        logger.info(f"Parsed {len(nodes)} nodes from subscription")
        return nodes

    def _parse_clash_yaml(self, content: str) -> List[ProxyNode]:
        """Parse Clash YAML format."""
        try:
            data = yaml.safe_load(content)
            if not data or "proxies" not in data:
                return []

            nodes = []
            for proxy in data["proxies"]:
                node = self._parse_clash_proxy(proxy)
                if node:
                    nodes.append(node)

            return nodes

        except yaml.YAMLError as e:
            logger.error(f"Failed to parse Clash YAML: {e}")
            return []

    def _parse_clash_proxy(self, proxy: Dict[str, Any]) -> Optional[ProxyNode]:
        """Parse a single Clash proxy entry."""
        try:
            proxy_type_str = proxy.get("type", "").lower()

            try:
                proxy_type = ProxyType(proxy_type_str)
            except ValueError:
                logger.warning(f"Unknown proxy type: {proxy_type_str}")
                return None

            return ProxyNode(
                name=proxy.get("name", "Unnamed"),
                type=proxy_type,
                server=proxy.get("server", ""),
                port=proxy.get("port", 0),
                uuid=proxy.get("uuid"),
                alter_id=proxy.get("alterId", 0),
                cipher=proxy.get("cipher"),
                password=proxy.get("password"),
                network=proxy.get("network", "tcp"),
                tls=proxy.get("tls", False),
                sni=proxy.get("servername") or proxy.get("sni"),
                skip_cert_verify=proxy.get("skip-cert-verify", False),
                udp=proxy.get("udp", True),
                extra={k: v for k, v in proxy.items()
                       if k not in ["name", "type", "server", "port", "uuid",
                                   "alterId", "cipher", "password", "network",
                                   "tls", "servername", "sni", "skip-cert-verify", "udp"]},
            )

        except Exception as e:
            logger.error(f"Failed to parse proxy entry: {e}")
            return None

    def _parse_links(self, content: str) -> List[ProxyNode]:
        """Parse subscription as list of proxy links."""
        nodes = []

        for line in content.splitlines():
            line = line.strip()
            if not line:
                continue

            node = None
            if line.startswith("vmess://"):
                node = self._parse_vmess_link(line)
            elif line.startswith("vless://"):
                node = self._parse_vless_link(line)
            elif line.startswith("ss://"):
                node = self._parse_ss_link(line)
            elif line.startswith("trojan://"):
                node = self._parse_trojan_link(line)

            if node:
                nodes.append(node)

        return nodes

    def _parse_vmess_link(self, link: str) -> Optional[ProxyNode]:
        """Parse vmess:// link."""
        try:
            # vmess://base64_encoded_json
            encoded = link[8:]  # Remove "vmess://"
            decoded = base64.b64decode(encoded).decode("utf-8")
            data = json.loads(decoded)

            return ProxyNode(
                name=data.get("ps", data.get("add", "VMess")),
                type=ProxyType.VMESS,
                server=data.get("add", ""),
                port=int(data.get("port", 0)),
                uuid=data.get("id"),
                alter_id=int(data.get("aid", 0)),
                cipher=data.get("scy", "auto"),
                network=data.get("net", "tcp"),
                host=data.get("host"),
                path=data.get("path"),
                tls=data.get("tls", "") == "tls",
                sni=data.get("sni") or data.get("host"),
            )

        except Exception as e:
            logger.error(f"Failed to parse vmess link: {e}")
            return None

    def _parse_vless_link(self, link: str) -> Optional[ProxyNode]:
        """Parse vless:// link."""
        try:
            # vless://uuid@server:port?params#name
            parsed = urlparse(link)

            return ProxyNode(
                name=parsed.fragment or "VLESS",
                type=ProxyType.VLESS,
                server=parsed.hostname or "",
                port=parsed.port or 443,
                uuid=parsed.username,
                tls=parsed.query.get("security") == "tls" or parsed.query.get("security") == "reality",
                sni=parsed.query.get("sni") or parsed.query.get("peer"),
                network=parsed.query.get("type", "tcp"),
                path=parsed.query.get("path"),
                host=parsed.query.get("host"),
            )

        except Exception as e:
            logger.error(f"Failed to parse vless link: {e}")
            return None

    def _parse_ss_link(self, link: str) -> Optional[ProxyNode]:
        """Parse ss:// link (Shadowsocks)."""
        try:
            # ss://base64(method:password)@server:port#name
            # or ss://base64(method:password@server:port)#name
            parsed = urlparse(link)

            name = parsed.fragment or "SS"
            server = parsed.hostname or ""
            port = parsed.port or 8388

            # Decode userinfo
            if parsed.username:
                # Format: method:password
                userinfo = base64.urlsafe_b64decode(parsed.username + "==").decode()
                if ":" in userinfo:
                    method, password = userinfo.split(":", 1)
                else:
                    method, password = "aes-256-gcm", userinfo
            else:
                method, password = "aes-256-gcm", ""

            return ProxyNode(
                name=name,
                type=ProxyType.SHADOWSOCKS,
                server=server,
                port=port,
                cipher=method,
                password=password,
            )

        except Exception as e:
            logger.error(f"Failed to parse ss link: {e}")
            return None

    def _parse_trojan_link(self, link: str) -> Optional[ProxyNode]:
        """Parse trojan:// link."""
        try:
            # trojan://password@server:port?sni=xxx#name
            parsed = urlparse(link)

            return ProxyNode(
                name=parsed.fragment or "Trojan",
                type=ProxyType.TROJAN,
                server=parsed.hostname or "",
                port=parsed.port or 443,
                password=parsed.username,
                sni=parsed.query.get("sni") or parsed.hostname,
                skip_cert_verify=parsed.query.get("allowInsecure") == "1",
            )

        except Exception as e:
            logger.error(f"Failed to parse trojan link: {e}")
            return None

    def _try_decode_base64(self, content: str) -> Optional[str]:
        """Try to decode base64 content."""
        try:
            content = content.strip()
            if " " in content[:100]:
                return None

            padding = 4 - len(content) % 4
            if padding != 4:
                content += "=" * padding

            return base64.b64decode(content).decode("utf-8")
        except Exception:
            return None
