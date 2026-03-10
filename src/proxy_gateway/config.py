"""
Configuration management for Proxy Gateway.
Provides YAML-based configuration with Pydantic validation.
"""

import os
from pathlib import Path
from typing import Any, Dict, List, Optional

import yaml
from pydantic import BaseModel, Field, field_validator


class ServerConfig(BaseModel):
    """Server configuration."""

    socks5_port: int = Field(default=1080, ge=1, le=65535)
    http_port: int = Field(default=8080, ge=1, le=65535)
    api_port: int = Field(default=9090, ge=1, le=65535)
    bind_address: str = Field(default="0.0.0.0")


class SubscriptionConfig(BaseModel):
    """Subscription configuration."""

    url: Optional[str] = None
    update_interval: int = Field(default=24, ge=1, description="Update interval in hours")
    auto_update: bool = True
    retry_count: int = Field(default=3, ge=0)
    retry_delay: int = Field(default=60, ge=1, description="Retry delay in seconds")


class AuthConfig(BaseModel):
    """Authentication configuration."""

    enabled: bool = False
    username: Optional[str] = None
    password: Optional[str] = None


class AccessControlConfig(BaseModel):
    """Access control configuration."""

    enabled: bool = False
    whitelist: List[str] = Field(default_factory=list)
    blacklist: List[str] = Field(default_factory=list)
    auth: AuthConfig = Field(default_factory=AuthConfig)


class ProxyConfig(BaseModel):
    """Proxy configuration."""

    mode: str = Field(default="auto", pattern="^(manual|auto)$")
    default_node: Optional[str] = None
    max_connections: int = Field(default=200, ge=1)
    connection_timeout: int = Field(default=30, ge=1)
    idle_timeout: int = Field(default=300, ge=0)


class DNSServersConfig(BaseModel):
    """DNS servers configuration."""

    remote: str = Field(default="https://dns.google/dns-query")
    domestic: str = Field(default="https://dns.alidns.com/dns-query")


class RoutingConfig(BaseModel):
    """Routing configuration."""

    proxy_dns: bool = True
    dns_servers: DNSServersConfig = Field(default_factory=DNSServersConfig)
    dns_cache_ttl: int = Field(default=300, ge=0)
    rule_update_interval: int = Field(default=168, ge=1, description="Rule update interval in hours")


class EmailAlertConfig(BaseModel):
    """Email alert configuration."""

    smtp_server: Optional[str] = None
    smtp_port: int = Field(default=587)
    smtp_user: Optional[str] = None
    smtp_password: Optional[str] = None
    recipient: Optional[str] = None
    use_tls: bool = True


class WebhookAlertConfig(BaseModel):
    """Webhook alert configuration."""

    url: Optional[str] = None
    headers: Dict[str, str] = Field(default_factory=dict)


class AlertsConfig(BaseModel):
    """Alerts configuration."""

    enabled: bool = False
    email: EmailAlertConfig = Field(default_factory=EmailAlertConfig)
    webhook: WebhookAlertConfig = Field(default_factory=WebhookAlertConfig)
    on_service_down: bool = True
    on_node_unavailable: bool = True
    on_traffic_limit: bool = False
    traffic_limit_mb: int = Field(default=1000, ge=1)


class MonitoringConfig(BaseModel):
    """Monitoring configuration."""

    enabled: bool = True
    log_level: str = Field(default="INFO", pattern="^(DEBUG|INFO|WARN|ERROR)$")
    log_file: Optional[str] = "/var/log/proxy-gateway/app.log"
    traffic_stats: bool = True
    traffic_log_file: Optional[str] = "/var/log/proxy-gateway/traffic.log"
    connection_log_file: Optional[str] = "/var/log/proxy-gateway/connection.log"
    alerts: AlertsConfig = Field(default_factory=AlertsConfig)


class WebUIConfig(BaseModel):
    """Web UI configuration."""

    enabled: bool = True
    require_auth: bool = False
    username: Optional[str] = None
    password: Optional[str] = None


class ProxyCoreConfig(BaseModel):
    """Proxy core backend configuration."""

    enabled: bool = False
    core_type: str = Field(default="clash", pattern="^(clash|v2ray|xray|sing-box)$")
    executable_path: str = "clash"
    config_path: str = "config/clash.yaml"
    api_address: str = "127.0.0.1:9090"
    api_secret: Optional[str] = None
    auto_start: bool = True
    auto_restart: bool = True
    restart_delay: int = Field(default=5, ge=1)
    health_check_interval: int = Field(default=30, ge=5)


class Config(BaseModel):
    """Main configuration model."""

    server: ServerConfig = Field(default_factory=ServerConfig)
    subscription: SubscriptionConfig = Field(default_factory=SubscriptionConfig)
    proxy: ProxyConfig = Field(default_factory=ProxyConfig)
    access_control: AccessControlConfig = Field(default_factory=AccessControlConfig)
    routing: RoutingConfig = Field(default_factory=RoutingConfig)
    monitoring: MonitoringConfig = Field(default_factory=MonitoringConfig)
    web_ui: WebUIConfig = Field(default_factory=WebUIConfig)
    proxy_core: ProxyCoreConfig = Field(default_factory=ProxyCoreConfig)

    @field_validator("access_control")
    @classmethod
    def validate_access_control(cls, v: AccessControlConfig) -> AccessControlConfig:
        """Validate access control configuration."""
        if v.enabled:
            if v.whitelist and v.blacklist:
                raise ValueError("Cannot use both whitelist and blacklist")
            if v.auth.enabled:
                if not v.auth.username or not v.auth.password:
                    raise ValueError("Auth enabled but username or password not set")
        return v

    @field_validator("proxy")
    @classmethod
    def validate_proxy(cls, v: ProxyConfig) -> ProxyConfig:
        """Validate proxy configuration."""
        if v.mode == "manual" and not v.default_node:
            raise ValueError("Manual mode requires default_node to be set")
        return v


class ConfigLoader:
    """Configuration loader with hot-reload support."""

    def __init__(self, config_path: Optional[str] = None):
        """
        Initialize configuration loader.

        Args:
            config_path: Path to configuration file
        """
        self.config_path = self._resolve_config_path(config_path)
        self._config: Optional[Config] = None
        self._last_modified: float = 0

    def _resolve_config_path(self, config_path: Optional[str]) -> Path:
        """Resolve configuration file path."""
        if config_path:
            return Path(config_path)

        # Check environment variable
        env_path = os.environ.get("PROXY_GATEWAY_CONFIG")
        if env_path:
            return Path(env_path)

        # Default paths
        default_paths = [
            Path("config/config.yaml"),
            Path("config/config.yml"),
            Path("/etc/proxy-gateway/config.yaml"),
            Path("/etc/proxy-gateway/config.yml"),
        ]

        for path in default_paths:
            if path.exists():
                return path

        # Return default if none exists
        return Path("config/config.yaml")

    def load(self) -> Config:
        """
        Load configuration from file.

        Returns:
            Configuration object
        """
        if not self.config_path.exists():
            # Return default configuration if file doesn't exist
            self._config = Config()
            return self._config

        with open(self.config_path, "r", encoding="utf-8") as f:
            data = yaml.safe_load(f) or {}

        # Apply environment variable overrides
        data = self._apply_env_overrides(data)

        self._config = Config(**data)
        self._last_modified = self.config_path.stat().st_mtime
        return self._config

    def _apply_env_overrides(self, data: Dict[str, Any]) -> Dict[str, Any]:
        """Apply environment variable overrides to configuration."""
        env_mappings = {
            "PROXY_GATEWAY_SOCKS5_PORT": ("server", "socks5_port"),
            "PROXY_GATEWAY_HTTP_PORT": ("server", "http_port"),
            "PROXY_GATEWAY_API_PORT": ("server", "api_port"),
            "PROXY_GATEWAY_BIND_ADDRESS": ("server", "bind_address"),
            "PROXY_GATEWAY_SUBSCRIPTION_URL": ("subscription", "url"),
            "PROXY_GATEWAY_LOG_LEVEL": ("monitoring", "log_level"),
            "PROXY_GATEWAY_MAX_CONNECTIONS": ("proxy", "max_connections"),
        }

        for env_var, (section, key) in env_mappings.items():
            value = os.environ.get(env_var)
            if value is not None:
                if section not in data:
                    data[section] = {}
                data[section][key] = value

        return data

    @property
    def config(self) -> Config:
        """Get current configuration."""
        if self._config is None:
            return self.load()
        return self._config

    def check_modified(self) -> bool:
        """Check if configuration file has been modified."""
        if not self.config_path.exists():
            return False
        return self.config_path.stat().st_mtime > self._last_modified

    def reload_if_modified(self) -> Optional[Config]:
        """Reload configuration if file has been modified."""
        if self.check_modified():
            return self.load()
        return None


# Global configuration instance
_config_loader: Optional[ConfigLoader] = None


def get_config_loader(config_path: Optional[str] = None) -> ConfigLoader:
    """Get global configuration loader instance."""
    global _config_loader
    if _config_loader is None:
        _config_loader = ConfigLoader(config_path)
    return _config_loader


def get_config() -> Config:
    """Get current configuration."""
    return get_config_loader().config
