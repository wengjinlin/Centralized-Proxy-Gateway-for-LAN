"""
Alert system for notifications.
"""

import asyncio
import logging
import smtplib
from abc import ABC, abstractmethod
from dataclasses import dataclass
from email.mime.text import MIMEText
from enum import Enum
from typing import Any, Dict, List, Optional

import aiohttp

logger = logging.getLogger(__name__)


class AlertType(Enum):
    """Types of alerts."""

    SERVICE_DOWN = "service_down"
    NODE_UNAVAILABLE = "node_unavailable"
    TRAFFIC_LIMIT = "traffic_limit"
    SUBSCRIPTION_ERROR = "subscription_error"
    CONFIG_ERROR = "config_error"


@dataclass
class Alert:
    """An alert message."""

    alert_type: AlertType
    title: str
    message: str
    severity: str = "warning"  # info, warning, error, critical
    details: Optional[Dict[str, Any]] = None
    timestamp: Optional[float] = None

    def __post_init__(self):
        import time
        if self.timestamp is None:
            self.timestamp = time.time()


class AlertSender(ABC):
    """Abstract base class for alert senders."""

    @abstractmethod
    async def send(self, alert: Alert) -> bool:
        """Send an alert. Returns True if successful."""
        pass

    @abstractmethod
    def is_configured(self) -> bool:
        """Check if sender is properly configured."""
        pass


class EmailAlertSender(AlertSender):
    """Send alerts via email."""

    def __init__(
        self,
        smtp_server: str,
        smtp_port: int = 587,
        smtp_user: Optional[str] = None,
        smtp_password: Optional[str] = None,
        recipient: Optional[str] = None,
        use_tls: bool = True,
    ):
        """
        Initialize email alert sender.

        Args:
            smtp_server: SMTP server hostname
            smtp_port: SMTP server port
            smtp_user: SMTP username
            smtp_password: SMTP password
            recipient: Email recipient
            use_tls: Whether to use TLS
        """
        self.smtp_server = smtp_server
        self.smtp_port = smtp_port
        self.smtp_user = smtp_user
        self.smtp_password = smtp_password
        self.recipient = recipient
        self.use_tls = use_tls

    def is_configured(self) -> bool:
        """Check if email is configured."""
        return bool(self.smtp_server and self.recipient)

    async def send(self, alert: Alert) -> bool:
        """Send alert via email."""
        if not self.is_configured():
            return False

        try:
            # Run in executor to avoid blocking
            loop = asyncio.get_running_loop()
            await loop.run_in_executor(None, self._send_email, alert)
            logger.info(f"Alert email sent: {alert.title}")
            return True
        except Exception as e:
            logger.error(f"Failed to send email alert: {e}")
            return False

    def _send_email(self, alert: Alert) -> None:
        """Send email (blocking)."""
        msg = MIMEText(alert.message)
        msg["Subject"] = f"[Proxy Gateway] {alert.title}"
        msg["From"] = self.smtp_user or "proxy-gateway@localhost"
        msg["To"] = self.recipient

        with smtplib.SMTP(self.smtp_server, self.smtp_port) as server:
            if self.use_tls:
                server.starttls()
            if self.smtp_user and self.smtp_password:
                server.login(self.smtp_user, self.smtp_password)
            server.send_message(msg)


class WebhookAlertSender(AlertSender):
    """Send alerts via HTTP webhook."""

    def __init__(
        self,
        url: str,
        headers: Optional[Dict[str, str]] = None,
        timeout: float = 10.0,
    ):
        """
        Initialize webhook alert sender.

        Args:
            url: Webhook URL
            headers: Optional HTTP headers
            timeout: Request timeout
        """
        self.url = url
        self.headers = headers or {}
        self.timeout = timeout
        self._session: Optional[aiohttp.ClientSession] = None

    def is_configured(self) -> bool:
        """Check if webhook is configured."""
        return bool(self.url)

    async def _get_session(self) -> aiohttp.ClientSession:
        """Get or create HTTP session."""
        if self._session is None or self._session.closed:
            timeout = aiohttp.ClientTimeout(total=self.timeout)
            self._session = aiohttp.ClientSession(timeout=timeout)
        return self._session

    async def send(self, alert: Alert) -> bool:
        """Send alert via webhook."""
        if not self.is_configured():
            return False

        try:
            session = await self._get_session()
            payload = {
                "type": alert.alert_type.value,
                "title": alert.title,
                "message": alert.message,
                "severity": alert.severity,
                "details": alert.details,
                "timestamp": alert.timestamp,
            }

            async with session.post(
                self.url,
                json=payload,
                headers=self.headers,
            ) as response:
                if response.status < 400:
                    logger.info(f"Alert webhook sent: {alert.title}")
                    return True
                else:
                    logger.error(f"Webhook failed with status {response.status}")
                    return False

        except Exception as e:
            logger.error(f"Failed to send webhook alert: {e}")
            return False

    async def close(self) -> None:
        """Close HTTP session."""
        if self._session and not self._session.closed:
            await self._session.close()


class AlertManager:
    """Manage alerts and senders."""

    def __init__(self, enabled: bool = True):
        """
        Initialize alert manager.

        Args:
            enabled: Whether alerts are enabled
        """
        self.enabled = enabled
        self._senders: List[AlertSender] = []
        self._alert_history: List[Alert] = []
        self._max_history = 100

        # Rate limiting
        self._last_alert_time: Dict[AlertType, float] = {}
        self._min_interval = 300  # 5 minutes between same type alerts

    def add_sender(self, sender: AlertSender) -> None:
        """Add an alert sender."""
        self._senders.append(sender)
        logger.info(f"Alert sender added: {sender.__class__.__name__}")

    async def send_alert(self, alert: Alert) -> bool:
        """
        Send an alert through all configured senders.

        Args:
            alert: Alert to send

        Returns:
            True if sent successfully by at least one sender
        """
        if not self.enabled:
            return False

        # Rate limiting
        import time
        now = time.time()
        last_time = self._last_alert_time.get(alert.alert_type, 0)
        if now - last_time < self._min_interval:
            logger.debug(f"Alert rate limited: {alert.alert_type}")
            return False

        self._last_alert_time[alert.alert_type] = now

        # Store in history
        self._alert_history.append(alert)
        if len(self._alert_history) > self._max_history:
            self._alert_history.pop(0)

        # Send through all configured senders
        success = False
        for sender in self._senders:
            if sender.is_configured():
                try:
                    if await sender.send(alert):
                        success = True
                except Exception as e:
                    logger.error(f"Sender {sender.__class__.__name__} failed: {e}")

        return success

    async def alert_service_down(self, details: Optional[Dict] = None) -> None:
        """Send service down alert."""
        await self.send_alert(Alert(
            alert_type=AlertType.SERVICE_DOWN,
            title="Service Down",
            message="Proxy Gateway service is not responding",
            severity="critical",
            details=details,
        ))

    async def alert_node_unavailable(
        self,
        node_name: str,
        details: Optional[Dict] = None,
    ) -> None:
        """Send node unavailable alert."""
        await self.send_alert(Alert(
            alert_type=AlertType.NODE_UNAVAILABLE,
            title="Node Unavailable",
            message=f"Proxy node '{node_name}' is unavailable",
            severity="warning",
            details=details,
        ))

    async def alert_traffic_limit(
        self,
        client_ip: str,
        limit_mb: int,
        current_mb: float,
    ) -> None:
        """Send traffic limit alert."""
        await self.send_alert(Alert(
            alert_type=AlertType.TRAFFIC_LIMIT,
            title="Traffic Limit Exceeded",
            message=f"Client {client_ip} exceeded traffic limit ({current_mb:.1f}MB / {limit_mb}MB)",
            severity="warning",
            details={"client_ip": client_ip, "limit_mb": limit_mb, "current_mb": current_mb},
        ))

    async def alert_subscription_error(self, error: str) -> None:
        """Send subscription error alert."""
        await self.send_alert(Alert(
            alert_type=AlertType.SUBSCRIPTION_ERROR,
            title="Subscription Error",
            message=f"Failed to update subscription: {error}",
            severity="error",
        ))

    def get_history(self, limit: int = 50) -> List[Alert]:
        """Get alert history."""
        return self._alert_history[-limit:]

    def clear_history(self) -> None:
        """Clear alert history."""
        self._alert_history.clear()
