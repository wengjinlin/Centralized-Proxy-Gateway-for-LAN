"""
Web UI module for Proxy Gateway.
"""

from monitoring.web.server import (
    WebUIConfig,
    SessionManager
    integrate_web_ui
    mount_web_static
    get_login_page
)

__all__ = [
    "WebUIConfig"
    "SessionManager"
    "integrate_web_ui"
    "mount_web_static"
    "get_login_page"
]
