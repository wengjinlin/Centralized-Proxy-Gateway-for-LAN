"""
Authentication handler for proxy connections.
"""

import hashlib
import logging
import secrets
from typing import Callable, Dict, Optional

logger = logging.getLogger(__name__)


class AuthHandler:
    """Handle username/password authentication for SOCKS5 and HTTP proxy."""

    def __init__(
        self,
        enabled: bool = False,
        username: Optional[str] = None,
        password: Optional[str] = None,
    ):
        """
        Initialize auth handler.

        Args:
            enabled: Whether authentication is enabled
            username: Required username
            password: Required password
        """
        self.enabled = enabled
        self._username = username
        self._password_hash: Optional[str] = None
        self._users: Dict[str, str] = {}  # username -> password_hash

        if username and password:
            self.set_credentials(username, password)

    def set_credentials(self, username: str, password: str) -> None:
        """Set authentication credentials."""
        self._username = username
        self._password_hash = self._hash_password(password)
        self._users[username] = self._password_hash
        logger.info(f"Authentication credentials set for user: {username}")

    def add_user(self, username: str, password: str) -> None:
        """Add a user with password."""
        self._users[username] = self._hash_password(password)
        logger.info(f"User added: {username}")

    def remove_user(self, username: str) -> bool:
        """Remove a user."""
        if username in self._users:
            del self._users[username]
            logger.info(f"User removed: {username}")
            return True
        return False

    def verify(self, username: str, password: str) -> bool:
        """
        Verify username and password.

        Args:
            username: Username to verify
            password: Password to verify

        Returns:
            True if credentials are valid
        """
        if not self.enabled:
            return True

        if not username or not password:
            return False

        password_hash = self._hash_password(password)
        stored_hash = self._users.get(username)

        if stored_hash and secrets.compare_digest(password_hash, stored_hash):
            logger.debug(f"Authentication successful for user: {username}")
            return True

        logger.warning(f"Authentication failed for user: {username}")
        return False

    def get_handler(self) -> Callable[[str, str], bool]:
        """Get a callable handler for use with proxy servers."""
        return self.verify

    @staticmethod
    def _hash_password(password: str) -> str:
        """Hash a password using SHA-256."""
        return hashlib.sha256(password.encode()).hexdigest()

    @property
    def username(self) -> Optional[str]:
        """Get the primary username."""
        return self._username

    @property
    def users(self) -> list:
        """Get list of usernames."""
        return list(self._users.keys())

    def is_configured(self) -> bool:
        """Check if authentication is properly configured."""
        if not self.enabled:
            return True  # Not required
        return bool(self._users)
