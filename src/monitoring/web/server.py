"""
Web UI server module.
Serves static files and handles web interface authentication.
"""

import logging
import secrets
import time
from pathlib import Path
from typing import Optional

from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

logger = logging.getLogger(__name__)

# Get the web directory path
WEB_DIR = Path(__file__).parent
TEMPLATES_DIR = WEB_DIR / "templates"
STATIC_DIR = WEB_DIR / "static"


class WebUIConfig(BaseModel):
    """Web UI configuration."""

    enabled: bool = True
    require_auth: bool = False
    username: Optional[str] = None
    password: Optional[str] = None
    session_timeout: int = 3600  # 1 hour


class SessionManager:
    """Simple session manager for web authentication."""

    def __init__(self, timeout: int = 3600):
        self.timeout = timeout
        self._sessions: dict[str, float] = {}

    def create_session(self) -> str:
        """Create a new session and return the session token."""
        token = secrets.token_urlsafe(32)
        self._sessions[token] = time.time()
        return token

    def validate_session(self, token: str) -> bool:
        """Validate a session token."""
        if token not in self._sessions:
            return False

        # Check if session has expired
        if time.time() - self._sessions[token] > self.timeout:
            del self._sessions[token]
            return False

        # Refresh session timestamp
        self._sessions[token] = time.time()
        return True

    def destroy_session(self, token: str) -> None:
        """Destroy a session."""
        self._sessions.pop(token, None)

    def cleanup_expired(self) -> int:
        """Remove expired sessions and return count of removed sessions."""
        now = time.time()
        expired = [t for t, ts in self._sessions.items() if now - ts > self.timeout]
        for token in expired:
            del self._sessions[token]
        return len(expired)


def get_login_page() -> str:
    """Get the login page HTML."""
    return """<!DOCTYPE html>
<html lang="zh-CN">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>Proxy Gateway - 登录</title>
    <style>
        :root {
            --primary-color: #3b82f6;
            --primary-hover: #2563eb;
            --background-color: #f3f4f6;
            --card-background: #ffffff;
            --text-color: #374151;
            --border-color: #e5e7eb;
        }
        * { margin: 0; padding: 0; box-sizing: border-box; }
        body {
            font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif;
            background-color: var(--background-color);
            min-height: 100vh;
            display: flex;
            align-items: center;
            justify-content: center;
        }
        .login-container {
            background-color: var(--card-background);
            padding: 40px;
            border-radius: 12px;
            box-shadow: 0 4px 6px rgba(0, 0, 0, 0.1);
            width: 100%;
            max-width: 400px;
        }
        .login-header {
            text-align: center;
            margin-bottom: 30px;
        }
        .login-header h1 {
            font-size: 1.5rem;
            color: var(--text-color);
            margin-bottom: 8px;
        }
        .login-header p {
            color: #6b7280;
            font-size: 0.875rem;
        }
        .form-group {
            margin-bottom: 20px;
        }
        .form-group label {
            display: block;
            margin-bottom: 6px;
            font-size: 0.875rem;
            font-weight: 500;
            color: var(--text-color);
        }
        .form-input {
            width: 100%;
            padding: 10px 12px;
            border: 1px solid var(--border-color);
            border-radius: 6px;
            font-size: 0.875rem;
            transition: border-color 0.2s;
        }
        .form-input:focus {
            outline: none;
            border-color: var(--primary-color);
        }
        .btn {
            width: 100%;
            padding: 12px;
            border: none;
            border-radius: 6px;
            font-size: 0.875rem;
            font-weight: 500;
            cursor: pointer;
            transition: all 0.2s;
        }
        .btn-primary {
            background-color: var(--primary-color);
            color: white;
        }
        .btn-primary:hover {
            background-color: var(--primary-hover);
        }
        .error-message {
            color: #ef4444;
            font-size: 0.875rem;
            margin-top: 10px;
            text-align: center;
            display: none;
        }
    </style>
</head>
<body>
    <div class="login-container">
        <div class="login-header">
            <h1>Proxy Gateway</h1>
            <p>请登录以访问管理面板</p>
        </div>
        <form id="login-form">
            <div class="form-group">
                <label for="username">用户名</label>
                <input type="text" id="username" class="form-input" required autocomplete="username">
            </div>
            <div class="form-group">
                <label for="password">密码</label>
                <input type="password" id="password" class="form-input" required autocomplete="current-password">
            </div>
            <button type="submit" class="btn btn-primary">登录</button>
            <div id="error-message" class="error-message"></div>
        </form>
    </div>
    <script>
        document.getElementById('login-form').addEventListener('submit', async (e) => {
            e.preventDefault();
            const username = document.getElementById('username').value;
            const password = document.getElementById('password').value;
            const errorEl = document.getElementById('error-message');

            try {
                const response = await fetch('/web/api/login', {
                    method: 'POST',
                    headers: { 'Content-Type': 'application/json' },
                    body: JSON.stringify({ username, password })
                });
                const data = await response.json();

                if (data.success) {
                    window.location.href = '/web';
                } else {
                    errorEl.textContent = data.message;
                    errorEl.style.display = 'block';
                }
            } catch (err) {
                errorEl.textContent = '登录失败，请稍后重试';
                errorEl.style.display = 'block';
            }
        });
    </script>
</body>
</html>"""


def mount_web_static(app: FastAPI, prefix: str = "/web/static") -> None:
    """
    Mount static files directory to the FastAPI app.

    Args:
        app: FastAPI application
        prefix: URL prefix for static files
    """
    if STATIC_DIR.exists():
        app.mount(prefix, StaticFiles(directory=str(STATIC_DIR)), name="static")
        logger.info(f"Static files mounted at {prefix}")
    else:
        logger.warning(f"Static directory not found: {STATIC_DIR}")


def integrate_web_ui(
    app: FastAPI,
    web_config: Optional[WebUIConfig] = None,
) -> None:
    """
    Integrate web UI into an existing FastAPI app.

    Args:
        app: Existing FastAPI application
        web_config: Web UI configuration
    """
    if web_config is None:
        web_config = WebUIConfig()

    if not web_config.enabled:
        logger.info("Web UI is disabled")
        return

    session_manager = SessionManager(web_config.session_timeout)

    # Login request model
    class LoginRequest(BaseModel):
        username: str
        password: str

    @app.post("/web/api/login")
    async def web_login(request: LoginRequest, req: Request) -> JSONResponse:
        """Handle web UI login."""
        if not web_config.require_auth:
            token = session_manager.create_session()
            response = JSONResponse({"success": True, "message": "Login successful"})
            response.set_cookie(
                "session_token",
                token,
                max_age=web_config.session_timeout,
                httponly=True,
            )
            return response

        if request.username == web_config.username and request.password == web_config.password:
            token = session_manager.create_session()
            response = JSONResponse({"success": True, "message": "Login successful"})
            response.set_cookie(
                "session_token",
                token,
                max_age=web_config.session_timeout,
                httponly=True,
            )
            return response

        return JSONResponse(
            {"success": False, "message": "Invalid credentials"},
            status_code=401,
        )

    @app.post("/web/api/logout")
    async def web_logout(request: Request) -> dict:
        """Handle web UI logout."""
        token = request.cookies.get("session_token")
        if token:
            session_manager.destroy_session(token)
        return {"success": True}

    @app.get("/web/api/session")
    async def web_check_session(request: Request) -> dict:
        """Check web session status."""
        if not web_config.require_auth:
            return {"authenticated": True}

        token = request.cookies.get("session_token")
        return {"authenticated": bool(token and session_manager.validate_session(token))}

    # Serve main page
    @app.get("/web", response_class=HTMLResponse)
    @app.get("/web/", response_class=HTMLResponse)
    async def web_index(request: Request) -> HTMLResponse:
        """Serve web UI main page."""
        if web_config.require_auth:
            token = request.cookies.get("session_token")
            if not token or not session_manager.validate_session(token):
                return HTMLResponse(content=get_login_page())

        index_path = TEMPLATES_DIR / "index.html"
        if index_path.exists():
            return HTMLResponse(content=index_path.read_text(encoding="utf-8"))
        return HTMLResponse(content="<h1>Web UI not found</h1>", status_code=404)

    @app.get("/web/login", response_class=HTMLResponse)
    async def web_login_page() -> HTMLResponse:
        """Serve login page."""
        return HTMLResponse(content=get_login_page())

    # Mount static files
    mount_web_static(app)

    logger.info("Web UI integrated at /web")
