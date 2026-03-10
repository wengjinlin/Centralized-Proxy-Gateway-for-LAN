"""
Configuration hot-reload mechanism using file system watcher.
"""

import asyncio
import logging
from pathlib import Path
from typing import Callable, Optional

from watchdog.events import FileSystemEvent, FileSystemEventHandler
from watchdog.observers import Observer

from proxy_gateway.config import Config, ConfigLoader

logger = logging.getLogger(__name__)


class ConfigReloadHandler(FileSystemEventHandler):
    """File system event handler for configuration reload."""

    def __init__(
        self,
        config_loader: ConfigLoader,
        on_reload: Optional[Callable[[Config], None]] = None,
    ):
        """
        Initialize handler.

        Args:
            config_loader: Configuration loader instance
            on_reload: Optional callback when config is reloaded
        """
        super().__init__()
        self.config_loader = config_loader
        self.on_reload = on_reload
        self._debounce_task: Optional[asyncio.Task] = None
        self._last_reload: float = 0

    def on_modified(self, event: FileSystemEvent) -> None:
        """Handle file modification event."""
        if event.is_directory:
            return

        path = Path(str(event.src_path))
        if path.suffix in (".yaml", ".yml"):
            logger.info(f"Configuration file modified: {path}")
            # Debounce reload to avoid multiple reloads for single save
            self._schedule_reload()

    def _schedule_reload(self) -> None:
        """Schedule a debounced reload."""
        try:
            loop = asyncio.get_running_loop()
            if self._debounce_task and not self._debounce_task.done():
                self._debounce_task.cancel()

            async def delayed_reload() -> None:
                await asyncio.sleep(0.5)  # 500ms debounce
                await self._do_reload()

            self._debounce_task = loop.create_task(delayed_reload())
        except RuntimeError:
            # No running loop, reload synchronously
            self._do_sync_reload()

    async def _do_reload(self) -> None:
        """Perform the actual reload."""
        try:
            new_config = self.config_loader.load()
            logger.info("Configuration reloaded successfully")
            if self.on_reload:
                if asyncio.iscoroutinefunction(self.on_reload):
                    await self.on_reload(new_config)
                else:
                    self.on_reload(new_config)
        except Exception as e:
            logger.error(f"Failed to reload configuration: {e}")

    def _do_sync_reload(self) -> None:
        """Perform synchronous reload."""
        try:
            new_config = self.config_loader.load()
            logger.info("Configuration reloaded successfully")
            if self.on_reload:
                self.on_reload(new_config)
        except Exception as e:
            logger.error(f"Failed to reload configuration: {e}")


class ConfigWatcher:
    """Watch configuration directory for changes and reload."""

    def __init__(
        self,
        config_loader: ConfigLoader,
        on_reload: Optional[Callable[[Config], None]] = None,
    ):
        """
        Initialize config watcher.

        Args:
            config_loader: Configuration loader instance
            on_reload: Optional callback when config is reloaded
        """
        self.config_loader = config_loader
        self.on_reload = on_reload
        self._observer: Optional[Observer] = None
        self._handler: Optional[ConfigReloadHandler] = None

    def start(self) -> None:
        """Start watching for configuration changes."""
        config_path = Path(self.config_loader.config_path)
        watch_dir = config_path.parent

        if not watch_dir.exists():
            logger.warning(f"Configuration directory does not exist: {watch_dir}")
            return

        self._handler = ConfigReloadHandler(self.config_loader, self.on_reload)
        self._observer = Observer()
        self._observer.schedule(self._handler, str(watch_dir), recursive=False)
        self._observer.start()
        logger.info(f"Watching configuration directory: {watch_dir}")

    def stop(self) -> None:
        """Stop watching for configuration changes."""
        if self._observer:
            self._observer.stop()
            self._observer.join(timeout=5)
            self._observer = None
            logger.info("Configuration watcher stopped")

    def is_running(self) -> bool:
        """Check if watcher is running."""
        return self._observer is not None and self._observer.is_alive()


class RuleWatcher:
    """Watch rule files for changes and reload."""

    def __init__(
        self,
        rules_dir: Path,
        on_reload: Optional[Callable[[], None]] = None,
    ):
        """
        Initialize rule watcher.

        Args:
            rules_dir: Directory containing rule files
            on_reload: Optional callback when rules are reloaded
        """
        self.rules_dir = Path(rules_dir)
        self.on_reload = on_reload
        self._observer: Optional[Observer] = None

    def start(self) -> None:
        """Start watching for rule changes."""
        if not self.rules_dir.exists():
            logger.warning(f"Rules directory does not exist: {self.rules_dir}")
            return

        handler = _RuleFileHandler(self.on_reload)
        self._observer = Observer()
        self._observer.schedule(handler, str(self.rules_dir), recursive=True)
        self._observer.start()
        logger.info(f"Watching rules directory: {self.rules_dir}")

    def stop(self) -> None:
        """Stop watching for rule changes."""
        if self._observer:
            self._observer.stop()
            self._observer.join(timeout=5)
            self._observer = None
            logger.info("Rule watcher stopped")


class _RuleFileHandler(FileSystemEventHandler):
    """Handler for rule file changes."""

    def __init__(self, on_reload: Optional[Callable[[], None]] = None):
        super().__init__()
        self.on_reload = on_reload
        self._last_reload: float = 0

    def on_modified(self, event: FileSystemEvent) -> None:
        """Handle file modification event."""
        if event.is_directory:
            return

        path = Path(str(event.src_path))
        if path.suffix in (".yaml", ".yml", ".txt"):
            logger.info(f"Rule file modified: {path}")
            if self.on_reload:
                self.on_reload()
