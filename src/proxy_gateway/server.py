"""
SOCKS5 proxy server implementation using asyncio.
"""

import asyncio
import logging
import socket
import struct
from dataclasses import dataclass
from enum import IntEnum
from typing import Callable, Optional, Tuple

logger = logging.getLogger(__name__)


class SOCKS5AuthMethod(IntEnum):
    """SOCKS5 authentication methods."""

    NO_AUTH = 0x00
    GSSAPI = 0x01
    USERNAME_PASSWORD = 0x02
    NO_ACCEPTABLE = 0xFF


class SOCKS5Command(IntEnum):
    """SOCKS5 commands."""

    CONNECT = 0x01
    BIND = 0x02
    UDP_ASSOCIATE = 0x03


class SOCKS5AddressType(IntEnum):
    """SOCKS5 address types."""

    IPV4 = 0x01
    DOMAIN = 0x03
    IPV6 = 0x04


class SOCKS5Reply(IntEnum):
    """SOCKS5 reply codes."""

    SUCCEEDED = 0x00
    GENERAL_FAILURE = 0x01
    CONNECTION_NOT_ALLOWED = 0x02
    NETWORK_UNREACHABLE = 0x03
    HOST_UNREACHABLE = 0x04
    CONNECTION_REFUSED = 0x05
    TTL_EXPIRED = 0x06
    COMMAND_NOT_SUPPORTED = 0x07
    ADDRESS_TYPE_NOT_SUPPORTED = 0x08


@dataclass
class ProxyRequest:
    """Represents a proxy request."""

    client_ip: str
    client_port: int
    target_host: str
    target_port: int
    username: Optional[str] = None


class SOCKS5Server:
    """Async SOCKS5 proxy server."""

    def __init__(
        self,
        host: str = "0.0.0.0",
        port: int = 1080,
        auth_handler: Optional[Callable[[str, str], bool]] = None,
        connection_handler: Optional[Callable[[ProxyRequest, asyncio.StreamReader, asyncio.StreamWriter], None]] = None,
        max_connections: int = 200,
        connection_timeout: float = 30.0,
    ):
        """
        Initialize SOCKS5 server.

        Args:
            host: Bind address
            port: Listen port
            auth_handler: Optional authentication handler (username, password) -> bool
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
        """Start the SOCKS5 server."""
        self._server = await asyncio.start_server(
            self._handle_client,
            self.host,
            self.port,
        )
        self._running = True
        addr = self._server.sockets[0].getsockname()
        logger.info(f"SOCKS5 server listening on {addr[0]}:{addr[1]}")

    async def stop(self) -> None:
        """Stop the SOCKS5 server gracefully."""
        self._running = False
        if self._server:
            self._server.close()
            await self._server.wait_closed()

        # Wait for existing connections to close
        if self._connections:
            logger.info(f"Waiting for {len(self._connections)} connections to close...")
            await asyncio.gather(*[conn.wait_closed() for conn in list(self._connections)], return_exceptions=True)

        logger.info("SOCKS5 server stopped")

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
        """Process SOCKS5 connection."""
        username: Optional[str] = None

        # Step 1: Negotiation
        auth_method = await self._negotiate(reader, writer)
        if auth_method == SOCKS5AuthMethod.NO_ACCEPTABLE:
            return

        # Step 2: Authentication (if required)
        if auth_method == SOCKS5AuthMethod.USERNAME_PASSWORD:
            username = await self._authenticate(reader, writer)
            if username is None:
                return

        # Step 3: Request
        request = await self._read_request(reader, writer, client_ip, client_port, username)
        if request is None:
            return

        # Step 4: Handle connection
        if self.connection_handler:
            await self.connection_handler(request, reader, writer)
        else:
            # Default: direct connection
            await self._handle_connect(request, reader, writer)

    async def _negotiate(
        self,
        reader: asyncio.StreamReader,
        writer: asyncio.StreamWriter,
    ) -> SOCKS5AuthMethod:
        """Handle SOCKS5 negotiation."""
        # Read client greeting
        header = await asyncio.wait_for(reader.read(2), timeout=self.connection_timeout)
        if len(header) < 2 or header[0] != 0x05:
            logger.warning("Invalid SOCKS5 greeting")
            return SOCKS5AuthMethod.NO_ACCEPTABLE

        num_methods = header[1]
        methods = await asyncio.wait_for(reader.read(num_methods), timeout=self.connection_timeout)

        # Choose authentication method
        if self.auth_handler and SOCKS5AuthMethod.USERNAME_PASSWORD in methods:
            chosen = SOCKS5AuthMethod.USERNAME_PASSWORD
        elif SOCKS5AuthMethod.NO_AUTH in methods:
            chosen = SOCKS5AuthMethod.NO_AUTH
        else:
            chosen = SOCKS5AuthMethod.NO_ACCEPTABLE

        # Send response
        writer.write(bytes([0x05, chosen]))
        await writer.drain()

        return SOCKS5AuthMethod(chosen)

    async def _authenticate(
        self,
        reader: asyncio.StreamReader,
        writer: asyncio.StreamWriter,
    ) -> Optional[str]:
        """Handle username/password authentication."""
        # Read auth request
        header = await asyncio.wait_for(reader.read(2), timeout=self.connection_timeout)
        if len(header) < 2 or header[0] != 0x01:
            writer.write(bytes([0x01, 0x01]))  # Auth failed
            await writer.drain()
            return None

        ulen = header[1]
        username_bytes = await asyncio.wait_for(reader.read(ulen), timeout=self.connection_timeout)
        plen = await asyncio.wait_for(reader.read(1), timeout=self.connection_timeout)
        if not plen:
            writer.write(bytes([0x01, 0x01]))
            await writer.drain()
            return None

        password_bytes = await asyncio.wait_for(reader.read(plen[0]), timeout=self.connection_timeout)

        username = username_bytes.decode("utf-8", errors="replace")
        password = password_bytes.decode("utf-8", errors="replace")

        # Verify credentials
        if self.auth_handler and self.auth_handler(username, password):
            writer.write(bytes([0x01, 0x00]))  # Success
            await writer.drain()
            return username
        else:
            writer.write(bytes([0x01, 0x01]))  # Failed
            await writer.drain()
            return None

    async def _read_request(
        self,
        reader: asyncio.StreamReader,
        writer: asyncio.StreamWriter,
        client_ip: str,
        client_port: int,
        username: Optional[str],
    ) -> Optional[ProxyRequest]:
        """Read SOCKS5 request."""
        header = await asyncio.wait_for(reader.read(4), timeout=self.connection_timeout)
        if len(header) < 4 or header[0] != 0x05:
            await self._send_reply(writer, SOCKS5Reply.GENERAL_FAILURE)
            return None

        command = header[1]
        # header[2] is reserved
        addr_type = header[3]

        if command != SOCKS5Command.CONNECT:
            await self._send_reply(writer, SOCKS5Reply.COMMAND_NOT_SUPPORTED)
            return None

        # Read target address
        if addr_type == SOCKS5AddressType.IPV4:
            addr_bytes = await asyncio.wait_for(reader.read(4), timeout=self.connection_timeout)
            target_host = socket.inet_ntoa(addr_bytes)
        elif addr_type == SOCKS5AddressType.DOMAIN:
            len_byte = await asyncio.wait_for(reader.read(1), timeout=self.connection_timeout)
            addr_bytes = await asyncio.wait_for(reader.read(len_byte[0]), timeout=self.connection_timeout)
            target_host = addr_bytes.decode("utf-8", errors="replace")
        elif addr_type == SOCKS5AddressType.IPV6:
            addr_bytes = await asyncio.wait_for(reader.read(16), timeout=self.connection_timeout)
            target_host = socket.inet_ntop(socket.AF_INET6, addr_bytes)
        else:
            await self._send_reply(writer, SOCKS5Reply.ADDRESS_TYPE_NOT_SUPPORTED)
            return None

        # Read target port
        port_bytes = await asyncio.wait_for(reader.read(2), timeout=self.connection_timeout)
        target_port = struct.unpack("!H", port_bytes)[0]

        return ProxyRequest(
            client_ip=client_ip,
            client_port=client_port,
            target_host=target_host,
            target_port=target_port,
            username=username,
        )

    async def _send_reply(
        self,
        writer: asyncio.StreamWriter,
        reply: SOCKS5Reply,
        bind_addr: str = "0.0.0.0",
        bind_port: int = 0,
    ) -> None:
        """Send SOCKS5 reply."""
        # Build reply packet
        reply_bytes = bytes([0x05, reply, 0x00, 0x01])
        bind_addr_bytes = socket.inet_aton(bind_addr)
        bind_port_bytes = struct.pack("!H", bind_port)

        writer.write(reply_bytes + bind_addr_bytes + bind_port_bytes)
        await writer.drain()

    async def _handle_connect(
        self,
        request: ProxyRequest,
        client_reader: asyncio.StreamReader,
        client_writer: asyncio.StreamWriter,
    ) -> None:
        """Handle CONNECT command with direct connection."""
        try:
            target_reader, target_writer = await asyncio.wait_for(
                asyncio.open_connection(request.target_host, request.target_port),
                timeout=self.connection_timeout,
            )
        except Exception as e:
            logger.error(f"Failed to connect to {request.target_host}:{request.target_port}: {e}")
            await self._send_reply(client_writer, SOCKS5Reply.CONNECTION_REFUSED)
            return

        # Send success reply
        await self._send_reply(client_writer, SOCKS5Reply.SUCCEEDED)

        logger.info(
            f"Connection established: {request.client_ip} -> {request.target_host}:{request.target_port}"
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

    @property
    def active_connections(self) -> int:
        """Get number of active connections."""
        return len(self._connections)

    @property
    def is_running(self) -> bool:
        """Check if server is running."""
        return self._running and self._server is not None
