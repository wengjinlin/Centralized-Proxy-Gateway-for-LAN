"""
HTTP proxy server implementation with CONNECT method support.
"""

import asyncio
import logging
import re
from dataclasses import dataclass
from typing import Callable, Optional

logger = logging.getLogger(__name__)


@dataclass
class HTTPProxyRequest:
    """Represents an HTTP proxy request."""

    client_ip: str
    client_port: int
    method: str
    target_host: str
    target_port: int
    headers: dict
    username: Optional[str] = None


class HTTPProxyServer:
    """Async HTTP proxy server with CONNECT method support."""

    # Regex to parse HTTP request line
    REQUEST_LINE_RE = re.compile(
        rb"^(CONNECT|GET|POST|PUT|DELETE|HEAD|OPTIONS|PATCH)\s+"
        rb"(?:https?://)?([^/:]+)(?::(\d+))?\s+HTTP/1\.[01]$",
        re.IGNORECASE,
    )

    def __init__(
        self,
        host: str = "0.0.0.0",
        port: int = 8080,
        auth_handler: Optional[Callable[[str, str], bool]] = None,
        connection_handler: Optional[Callable[[HTTPProxyRequest, asyncio.StreamReader, asyncio.StreamWriter], None]] = None,
        max_connections: int = 200,
        connection_timeout: float = 30.0,
    ):
        """
        Initialize HTTP proxy server.

        Args:
            host: Bind address
            port: Listen port
            auth_handler: Optional authentication handler
            connection_handler: Handler for established connections
            max_connections: Maximum concurrent connections
            connection_timeout: Connection timeout in seconds
        """
        self.host = host
        self.port = port
        self.auth_handler = auth_handler
        self.connection_handler = connection_handler
        self.max_connections = max_connections
        self.connection_timeout = connection_timeout

        self._server: Optional[asyncio.Server] = None
        self._connections: set = set()
        self._connection_semaphore = asyncio.Semaphore(max_connections)
        self._running = False

    async def start(self) -> None:
        """Start the HTTP proxy server."""
        self._server = await asyncio.start_server(
            self._handle_client,
            self.host,
            self.port,
        )
        self._running = True
        addr = self._server.sockets[0].getsockname()
        logger.info(f"HTTP proxy server listening on {addr[0]}:{addr[1]}")

    async def stop(self) -> None:
        """Stop the HTTP proxy server gracefully."""
        self._running = False
        if self._server:
            self._server.close()
            await self._server.wait_closed()

        if self._connections:
            logger.info(f"Waiting for {len(self._connections)} connections to close...")
            await asyncio.gather(*[conn.wait_closed() for conn in list(self._connections)], return_exceptions=True)

        logger.info("HTTP proxy server stopped")

    async def _handle_client(
        self,
        reader: asyncio.StreamReader,
        writer: asyncio.StreamWriter,
    ) -> None:
        """Handle a client connection."""
        client_addr = writer.get_extra_info('peername')
        client_ip, client_port = client_addr if client_addr else ("unknown", 0)

        async with self._connection_semaphore:
            self._connections.add(writer)
            try:
                await self._process_connection(reader, writer, client_ip, client_port)
            except asyncio.TimeoutError:
                logger.debug(f"Connection timeout from {client_ip}:{client_port}")
            except Exception as e:
                logger.error(f"Error handling connection from {client_ip}: {e}")
            finally:
                self._connections.discard(writer)
                writer.close()
                try:
                    await writer.wait_closed()
                except Exception:
                    pass

    async def _process_connection(
        self,
        reader: asyncio.StreamReader,
        writer: asyncio.StreamWriter,
        client_ip: str,
        client_port: int,
    ) -> None:
        """Process HTTP proxy connection."""
        # Read request line
        request_line = await asyncio.wait_for(
            reader.readline(),
            timeout=self.connection_timeout,
        )
        if not request_line:
            return

        # Parse request line
        match = self.REQUEST_LINE_RE.match(request_line.strip())
        if not match:
            await self._send_error(writer, 400, "Bad Request")
            return

        method = match.group(1).decode().upper()
        target_host = match.group(2).decode()
        target_port = int(match.group(3).decode()) if match.group(3) else 80

        # Read headers
        headers = await self._read_headers(reader)
        if headers is None:
            await self._send_error(writer, 400, "Bad Request")
            return

        # Check authentication
        username: Optional[str] = None
        if self.auth_handler:
            auth_header = headers.get("proxy-authorization")
            if auth_header:
                username = self._check_auth(auth_header)

            if username is None:
                await self._send_error(
                    writer,
                    407,
                    "Proxy Authentication Required",
                    {"Proxy-Authenticate": "Basic realm=\"Proxy\""},
                )
                return

        request = HTTPProxyRequest(
            client_ip=client_ip,
            client_port=client_port,
            method=method,
            target_host=target_host,
            target_port=target_port,
            headers=headers,
            username=username,
        )

        # Handle based on method
        if method == "CONNECT":
            await self._handle_connect(request, reader, writer)
        else:
            # For non-CONNECT methods, we could implement HTTP forwarding
            # For now, return method not allowed
            await self._send_error(writer, 405, "Method Not Allowed")

    async def _read_headers(self, reader: asyncio.StreamReader) -> Optional[dict]:
        """Read HTTP headers."""
        headers = {}
        try:
            while True:
                line = await asyncio.wait_for(
                    reader.readline(),
                    timeout=self.connection_timeout,
                )
                if not line or line == b"\r\n":
                    break

                line_str = line.decode("utf-8", errors="replace").strip()
                if ":" in line_str:
                    key, value = line_str.split(":", 1)
                    headers[key.lower().strip()] = value.strip()
        except Exception:
            return None

        return headers

    def _check_auth(self, auth_header: str) -> Optional[str]:
        """Check Proxy-Authorization header and return username if valid."""
        import base64

        try:
            if not auth_header.lower().startswith("basic "):
                return None

            encoded = auth_header[6:].strip()
            decoded = base64.b64decode(encoded).decode("utf-8", errors="replace")

            if ":" in decoded:
                username, password = decoded.split(":", 1)
                if self.auth_handler and self.auth_handler(username, password):
                    return username
        except Exception:
            pass

        return None

    async def _handle_connect(
        self,
        request: HTTPProxyRequest,
        client_reader: asyncio.StreamReader,
        client_writer: asyncio.StreamWriter,
    ) -> None:
        """Handle CONNECT command."""
        if self.connection_handler:
            await self.connection_handler(request, client_reader, client_writer)
            return

        # Default: direct connection
        try:
            target_reader, target_writer = await asyncio.wait_for(
                asyncio.open_connection(request.target_host, request.target_port),
                timeout=self.connection_timeout,
            )
        except Exception as e:
            logger.error(f"Failed to connect to {request.target_host}:{request.target_port}: {e}")
            await self._send_error(client_writer, 502, "Bad Gateway")
            return

        # Send success response
        client_writer.write(b"HTTP/1.1 200 Connection Established\r\n\r\n")
        await client_writer.drain()

        logger.info(
            f"Tunnel established: {request.client_ip} -> {request.target_host}:{request.target_port}"
        )

        try:
            await self._relay(client_reader, client_writer, target_reader, target_writer)
        finally:
            target_writer.close()
            try:
                await target_writer.wait_closed()
            except Exception:
                pass

    async def _relay(
        self,
        client_reader: asyncio.StreamReader,
        client_writer: asyncio.StreamWriter,
        target_reader: asyncio.StreamReader,
        target_writer: asyncio.StreamWriter,
    ) -> None:
        """Relay data between client and target."""
        async def forward(src: asyncio.StreamReader, dst: asyncio.StreamWriter) -> None:
            try:
                while True:
                    data = await src.read(8192)
                    if not data:
                        break
                    dst.write(data)
                    await dst.drain()
            except (ConnectionResetError, BrokenPipeError, asyncio.CancelledError):
                pass
            finally:
                try:
                    dst.close()
                except Exception:
                    pass

        await asyncio.gather(
            forward(client_reader, target_writer),
            forward(target_reader, client_writer),
            return_exceptions=True,
        )

    async def _send_error(
        self,
        writer: asyncio.StreamWriter,
        code: int,
        message: str,
        extra_headers: Optional[dict] = None,
    ) -> None:
        """Send HTTP error response."""
        body = f"<html><body><h1>{code} {message}</h1></body></html>".encode()

        headers = {
            "HTTP/1.1": f"{code} {message}",
            "Content-Type": "text/html",
            "Content-Length": str(len(body)),
            "Connection": "close",
        }
        if extra_headers:
            headers.update(extra_headers)

        response = "\r\n".join(f"{k}: {v}" for k, v in headers.items())
        response += "\r\n\r\n"

        writer.write(response.encode() + body)
        await writer.drain()

    @property
    def active_connections(self) -> int:
        """Get number of active connections."""
        return len(self._connections)

    @property
    def is_running(self) -> bool:
        """Check if server is running."""
        return self._running and self._server is not None
