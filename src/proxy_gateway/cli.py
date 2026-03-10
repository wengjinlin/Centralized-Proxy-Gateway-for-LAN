"""
Command-line interface for Proxy Gateway.
"""

import argparse
import asyncio
import logging
import signal
import sys
from pathlib import Path

from proxy_gateway.config import get_config_loader
from proxy_gateway.logging_config import setup_logging, get_logger
from proxy_gateway.server import SOCKS5Server
from proxy_gateway.http_proxy import HTTPProxyServer
from proxy_gateway.connection_manager import get_connection_manager, get_graceful_shutdown

logger = get_logger()


def parse_args() -> argparse.Namespace:
    """Parse command-line arguments."""
    parser = argparse.ArgumentParser(
        prog="proxy-gateway",
        description="Centralized Proxy Gateway for LAN",
    )

    parser.add_argument(
        "-c", "--config",
        type=str,
        default=None,
        help="Path to configuration file",
    )

    parser.add_argument(
        "--socks5-port",
        type=int,
        default=None,
        help="SOCKS5 proxy port (overrides config)",
    )

    parser.add_argument(
        "--http-port",
        type=int,
        default=None,
        help="HTTP proxy port (overrides config)",
    )

    parser.add_argument(
        "--api-port",
        type=int,
        default=None,
        help="API server port (overrides config)",
    )

    parser.add_argument(
        "--log-level",
        type=str,
        choices=["DEBUG", "INFO", "WARN", "ERROR"],
        default=None,
        help="Log level (overrides config)",
    )

    parser.add_argument(
        "--no-api",
        action="store_true",
        help="Disable API server",
    )

    parser.add_argument(
        "-v", "--version",
        action="version",
        version="%(prog)s 0.1.0",
    )

    return parser.parse_args()


async def run_server(config_path: str = None, **overrides) -> None:
    """Run the proxy gateway server."""
    # Load configuration
    config_loader = get_config_loader(config_path)
    config = config_loader.load()

    # Apply overrides
    if overrides.get("socks5_port"):
        config.server.socks5_port = overrides["socks5_port"]
    if overrides.get("http_port"):
        config.server.http_port = overrides["http_port"]
    if overrides.get("api_port"):
        config.server.api_port = overrides["api_port"]
    if overrides.get("log_level"):
        config.monitoring.log_level = overrides["log_level"]

    # Setup logging
    setup_logging(
        level=config.monitoring.log_level,
        log_file=config.monitoring.log_file,
    )

    logger.info("Starting Proxy Gateway...")
    logger.info(f"SOCKS5 port: {config.server.socks5_port}")
    logger.info(f"HTTP port: {config.server.http_port}")
    logger.info(f"API port: {config.server.api_port}")

    # Get connection manager
    conn_manager = get_connection_manager(config.proxy.max_connections)
    shutdown_handler = get_graceful_shutdown()

    # Create servers
    socks5_server = SOCKS5Server(
        host=config.server.bind_address,
        port=config.server.socks5_port,
        max_connections=config.proxy.max_connections,
        connection_timeout=config.proxy.connection_timeout,
    )

    http_server = HTTPProxyServer(
        host=config.server.bind_address,
        port=config.server.http_port,
        max_connections=config.proxy.max_connections,
        connection_timeout=config.proxy.connection_timeout,
    )

    # Setup signal handlers
    loop = asyncio.get_running_loop()
    for sig in (signal.SIGINT, signal.SIGTERM):
        loop.add_signal_handler(
            sig,
            lambda: asyncio.create_task(shutdown_handler.perform_shutdown()),
        )

    # Start servers
    await socks5_server.start()
    await http_server.start()

    logger.info("Proxy Gateway started successfully")

    # Wait for shutdown
    await shutdown_handler.wait_for_shutdown()

    # Stop servers
    logger.info("Shutting down servers...")
    await socks5_server.stop()
    await http_server.stop()
    await conn_manager.shutdown()

    logger.info("Proxy Gateway stopped")


def main() -> None:
    """Main entry point."""
    args = parse_args()

    try:
        asyncio.run(run_server(
            config_path=args.config,
            socks5_port=args.socks5_port,
            http_port=args.http_port,
            api_port=args.api_port,
            log_level=args.log_level,
        ))
    except KeyboardInterrupt:
        logger.info("Interrupted by user")
    except Exception as e:
        logger.error(f"Fatal error: {e}")
        sys.exit(1)


if __name__ == "__main__":
    main()
