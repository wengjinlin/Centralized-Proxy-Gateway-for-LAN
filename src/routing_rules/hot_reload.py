"""
Rule hot-reload mechanism using file watcher.
"""

import asyncio
import logging
from pathlib import Path
from typing import Callable, List, Optional

from watchdog.events import FileSystemEvent, FileSystemEventHandler
from watchdog.observers import Observer

from routing_rules.matcher import Rule, RuleMatcher, load_rules_from_yaml

logger = logging.getLogger(__name__)


class RuleReloadHandler(FileSystemEventHandler):
    """File system event handler for rule reload."""

    def __init__(
        self,
        rule_matcher: RuleMatcher,
        rules_dir: Path,
        on_reload: Optional[Callable[[], None]] = None,
    ):
        """
        Initialize handler.

        Args:
            rule_matcher: Rule matcher instance to update
            rules_dir: Directory containing rule files
            on_reload: Optional callback when rules are reloaded
        """
        super().__init__()
        self.rule_matcher = rule_matcher
        self.rules_dir = rules_dir
        self.on_reload = on_reload
        self._debounce_task: Optional[asyncio.Task] = None

    def on_modified(self, event: FileSystemEvent) -> None:
        """Handle file modification event."""
        if event.is_directory:
            return

        path = Path(str(event.src_path))
        if path.suffix in (".yaml", ".yml"):
            logger.info(f"Rule file modified: {path}")
            self._schedule_reload()

    def on_created(self, event: FileSystemEvent) -> None:
        """Handle file creation event."""
        if event.is_directory:
            return

        path = Path(str(event.src_path))
        if path.suffix in (".yaml", ".yml"):
            logger.info(f"Rule file created: {path}")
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
            self._do_sync_reload()

    async def _do_reload(self) -> None:
        """Perform the actual reload."""
        try:
            rules = await asyncio.get_running_loop().run_in_executor(
                None,
                self._load_all_rules,
            )
            self.rule_matcher.clear_rules()
            self.rule_matcher.add_rules(rules)
            logger.info(f"Rules reloaded: {self.rule_matcher.total_rule_count} rules")

            if self.on_reload:
                if asyncio.iscoroutinefunction(self.on_reload):
                    await self.on_reload()
                else:
                    self.on_reload()

        except Exception as e:
            logger.error(f"Failed to reload rules: {e}")

    def _do_sync_reload(self) -> None:
        """Perform synchronous reload."""
        try:
            rules = self._load_all_rules()
            self.rule_matcher.clear_rules()
            self.rule_matcher.add_rules(rules)
            logger.info(f"Rules reloaded: {self.rule_matcher.total_rule_count} rules")

            if self.on_reload:
                self.on_reload()
        except Exception as e:
            logger.error(f"Failed to reload rules: {e}")

    def _load_all_rules(self) -> List[Rule]:
        """Load rules from all files in rules directory."""
        all_rules = []

        for rule_file in self.rules_dir.glob("*.yaml"):
            rules = load_rules_from_yaml(str(rule_file))
            all_rules.extend(rules)

        for rule_file in self.rules_dir.glob("*.yml"):
            rules = load_rules_from_yaml(str(rule_file))
            all_rules.extend(rules)

        return all_rules


class RuleWatcher:
    """Watch rule files for changes and reload."""

    def __init__(
        self,
        rule_matcher: RuleMatcher,
        rules_dir: Path,
        on_reload: Optional[Callable[[], None]] = None,
    ):
        """
        Initialize rule watcher.

        Args:
            rule_matcher: Rule matcher instance
            rules_dir: Directory containing rule files
            on_reload: Optional callback when rules are reloaded
        """
        self.rule_matcher = rule_matcher
        self.rules_dir = Path(rules_dir)
        self.on_reload = on_reload
        self._observer: Optional[Observer] = None

    def start(self) -> None:
        """Start watching for rule changes."""
        if not self.rules_dir.exists():
            logger.warning(f"Rules directory does not exist: {self.rules_dir}")
            self.rules_dir.mkdir(parents=True, exist_ok=True)

        handler = RuleReloadHandler(
            self.rule_matcher,
            self.rules_dir,
            self.on_reload,
        )
        self._observer = Observer()
        self._observer.schedule(handler, str(self.rules_dir), recursive=False)
        self._observer.start()
        logger.info(f"Watching rules directory: {self.rules_dir}")

    def stop(self) -> None:
        """Stop watching for rule changes."""
        if self._observer:
            self._observer.stop()
            self._observer.join(timeout=5)
            self._observer = None
            logger.info("Rule watcher stopped")

    def is_running(self) -> bool:
        """Check if watcher is running."""
        return self._observer is not None and self._observer.is_alive()

    def load_initial_rules(self) -> int:
        """Load initial rules from directory."""
        if not self.rules_dir.exists():
            return 0

        all_rules = []
        for rule_file in self.rules_dir.glob("*.yaml"):
            rules = load_rules_from_yaml(str(rule_file))
            all_rules.extend(rules)

        for rule_file in self.rules_dir.glob("*.yml"):
            rules = load_rules_from_yaml(str(rule_file))
            all_rules.extend(rules)

        if all_rules:
            self.rule_matcher.add_rules(all_rules)
            logger.info(f"Loaded {len(all_rules)} initial rules")

        return len(all_rules)
