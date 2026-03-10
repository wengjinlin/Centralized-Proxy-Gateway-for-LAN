"""
Logging configuration module for Proxy Gateway.
Provides structured logging with rotation support.
"""

import logging
import sys
from logging.handlers import RotatingFileHandler
from pathlib import Path
from typing import Optional

import yaml


def setup_logging(
    level: str = "INFO",
    log_file: Optional[str] = None,
    max_bytes: int = 10 * 1024 * 1024,  # 10MB
    backup_count: int = 5,
    json_format: bool = False,
) -> logging.Logger:
    """
    Setup logging configuration.

    Args:
        level: Log level (DEBUG, INFO, WARN, ERROR)
        log_file: Optional log file path
        max_bytes: Max size of each log file
        backup_count: Number of backup files to keep
        json_format: Whether to use JSON format

    Returns:
        Configured logger instance
    """
    # Create main logger
    logger = logging.getLogger("proxy_gateway")
    logger.setLevel(getattr(logging, level.upper(), logging.INFO))

    # Clear existing handlers
    logger.handlers.clear()

    # Create formatter
    if json_format:
        formatter = logging.Formatter(
            '{"time": "%(asctime)s", "level": "%(levelname)s", '
            '"name": "%(name)s", "message": %(message)s}'
        )
    else:
        formatter = logging.Formatter(
            "%(asctime)s | %(levelname)-8s | %(name)s | %(message)s",
            datefmt="%Y-%m-%d %H:%M:%S",
        )

    # Console handler
    console_handler = logging.StreamHandler(sys.stdout)
    console_handler.setLevel(getattr(logging, level.upper(), logging.INFO))
    console_handler.setFormatter(formatter)
    logger.addHandler(console_handler)

    # File handler with rotation
    if log_file:
        log_path = Path(log_file)
        log_path.parent.mkdir(parents=True, exist_ok=True)

        file_handler = RotatingFileHandler(
            log_file,
            maxBytes=max_bytes,
            backupCount=backup_count,
            encoding="utf-8",
        )
        file_handler.setLevel(getattr(logging, level.upper(), logging.INFO))
        file_handler.setFormatter(formatter)
        logger.addHandler(file_handler)

    return logger


def get_logger(name: str = "proxy_gateway") -> logging.Logger:
    """
    Get a logger instance.

    Args:
        name: Logger name

    Returns:
        Logger instance
    """
    return logging.getLogger(name)


class TrafficLogger:
    """Specialized logger for traffic statistics."""

    def __init__(self, log_file: Optional[str] = None):
        self.logger = logging.getLogger("proxy_gateway.traffic")
        if log_file:
            handler = RotatingFileHandler(
                log_file,
                maxBytes=50 * 1024 * 1024,  # 50MB
                backupCount=10,
                encoding="utf-8",
            )
            handler.setFormatter(
                logging.Formatter("%(asctime)s | %(message)s", datefmt="%Y-%m-%d %H:%M:%S")
            )
            self.logger.addHandler(handler)
            self.logger.setLevel(logging.INFO)

    def log_traffic(
        self,
        client_ip: str,
        target: str,
        bytes_sent: int,
        bytes_received: int,
        node: Optional[str] = None,
    ) -> None:
        """Log traffic statistics."""
        self.logger.info(
            f"client={client_ip} target={target} "
            f"sent={bytes_sent} recv={bytes_received} node={node or 'N/A'}"
        )


class ConnectionLogger:
    """Specialized logger for connection events."""

    def __init__(self, log_file: Optional[str] = None):
        self.logger = logging.getLogger("proxy_gateway.connection")
        if log_file:
            handler = RotatingFileHandler(
                log_file,
                maxBytes=20 * 1024 * 1024,  # 20MB
                backupCount=5,
                encoding="utf-8",
            )
            handler.setFormatter(
                logging.Formatter("%(asctime)s | %(message)s", datefmt="%Y-%m-%d %H:%M:%S")
            )
            self.logger.addHandler(handler)
            self.logger.setLevel(logging.INFO)

    def log_connect(self, client_ip: str, target: str, node: Optional[str] = None) -> None:
        """Log connection event."""
        self.logger.info(f"CONNECT client={client_ip} target={target} node={node or 'N/A'}")

    def log_disconnect(
        self,
        client_ip: str,
        target: str,
        duration: float,
        bytes_sent: int,
        bytes_received: int,
    ) -> None:
        """Log disconnection event."""
        self.logger.info(
            f"DISCONNECT client={client_ip} target={target} "
            f"duration={duration:.2f}s sent={bytes_sent} recv={bytes_received}"
        )

    def log_error(self, client_ip: str, target: str, error: str) -> None:
        """Log connection error."""
        self.logger.error(f"ERROR client={client_ip} target={target} error={error}")
