"""
Rule matcher engine for domain and IP based routing.
"""

import fnmatch
import ipaddress
import logging
import re
from dataclasses import dataclass, field
from enum import Enum
from typing import Dict, List, Optional, Set

import yaml

logger = logging.getLogger(__name__)


class RuleAction(Enum):
    """Action for routing rules."""

    DIRECT = "direct"
    PROXY = "proxy"
    REJECT = "reject"


@dataclass
class Rule:
    """Represents a routing rule."""

    pattern: str
    action: RuleAction
    rule_type: str  # "domain", "ip", "domain_keyword", "domain_suffix", "ip_cidr"
    priority: int = 0
    source: str = "custom"  # Where the rule came from
    is_regex: bool = False
    is_wildcard: bool = False

    _compiled_regex: Optional[re.Pattern] = field(default=None, repr=False, compare=False)
    _compiled_network: Optional[ipaddress.IPv4Network | ipaddress.IPv6Network] = field(
        default=None, repr=False, compare=False
    )

    def compile(self) -> None:
        """Compile the rule pattern for faster matching."""
        if self.is_regex:
            self._compiled_regex = re.compile(self.pattern, re.IGNORECASE)
        elif self.is_wildcard:
            # Convert wildcard to regex
            regex_pattern = fnmatch.translate(self.pattern)
            self._compiled_regex = re.compile(regex_pattern, re.IGNORECASE)

        if self.rule_type == "ip_cidr":
            try:
                self._compiled_network = ipaddress.ip_network(self.pattern, strict=False)
            except ValueError:
                logger.warning(f"Invalid CIDR: {self.pattern}")

    def matches(self, value: str) -> bool:
        """Check if a value matches this rule."""
        if self.rule_type == "ip_cidr":
            return self._matches_ip(value)
        else:
            return self._matches_domain(value)

    def _matches_domain(self, domain: str) -> bool:
        """Check if domain matches."""
        domain = domain.lower()

        if self.rule_type == "domain":
            return domain == self.pattern.lower()

        if self.rule_type == "domain_suffix":
            return domain.endswith(self.pattern.lower())

        if self.rule_type == "domain_keyword":
            return self.pattern.lower() in domain

        if self.is_regex or self.is_wildcard:
            if self._compiled_regex:
                return bool(self._compiled_regex.match(domain))

        return False

    def _matches_ip(self, ip: str) -> bool:
        """Check if IP matches CIDR."""
        if self._compiled_network:
            try:
                addr = ipaddress.ip_address(ip)
                return addr in self._compiled_network
            except ValueError:
                return False
        return False


class RuleMatcher:
    """Engine for matching domains and IPs against routing rules."""

    def __init__(self):
        """Initialize rule matcher."""
        self._domain_rules: List[Rule] = []
        self._ip_rules: List[Rule] = []
        self._default_action: RuleAction = RuleAction.PROXY

    def set_default_action(self, action: RuleAction) -> None:
        """Set default action when no rules match."""
        self._default_action = action

    def add_rule(self, rule: Rule) -> None:
        """Add a routing rule."""
        rule.compile()

        if rule.rule_type == "ip_cidr":
            self._ip_rules.append(rule)
        else:
            self._domain_rules.append(rule)

    def add_rules(self, rules: List[Rule]) -> None:
        """Add multiple rules."""
        for rule in rules:
            self.add_rule(rule)

        # Sort by priority (higher first)
        self._domain_rules.sort(key=lambda r: -r.priority)
        self._ip_rules.sort(key=lambda r: -r.priority)

    def clear_rules(self) -> None:
        """Clear all rules."""
        self._domain_rules = []
        self._ip_rules = []

    def match_domain(self, domain: str) -> Optional[Rule]:
        """
        Find matching rule for a domain.

        Args:
            domain: Domain name to match

        Returns:
            Matching rule or None
        """
        for rule in self._domain_rules:
            if rule.matches(domain):
                return rule
        return None

    def match_ip(self, ip: str) -> Optional[Rule]:
        """
        Find matching rule for an IP.

        Args:
            ip: IP address to match

        Returns:
            Matching rule or None
        """
        for rule in self._ip_rules:
            if rule.matches(ip):
                return rule
        return None

    def get_action(self, domain: Optional[str] = None, ip: Optional[str] = None) -> RuleAction:
        """
        Get routing action for a target.

        Args:
            domain: Optional domain name
            ip: Optional IP address

        Returns:
            Routing action to take
        """
        # Check domain rules first
        if domain:
            rule = self.match_domain(domain)
            if rule:
                return rule.action

        # Check IP rules
        if ip:
            rule = self.match_ip(ip)
            if rule:
                return rule.action

        return self._default_action

    def should_proxy(self, domain: Optional[str] = None, ip: Optional[str] = None) -> bool:
        """
        Determine if target should go through proxy.

        Args:
            domain: Optional domain name
            ip: Optional IP address

        Returns:
            True if should use proxy
        """
        action = self.get_action(domain, ip)
        return action == RuleAction.PROXY

    @property
    def domain_rule_count(self) -> int:
        """Get number of domain rules."""
        return len(self._domain_rules)

    @property
    def ip_rule_count(self) -> int:
        """Get number of IP rules."""
        return len(self._ip_rules)

    @property
    def total_rule_count(self) -> int:
        """Get total number of rules."""
        return self.domain_rule_count + self.ip_rule_count

    def get_stats(self) -> Dict[str, int]:
        """Get rule statistics."""
        return {
            "domain_rules": self.domain_rule_count,
            "ip_rules": self.ip_rule_count,
            "total_rules": self.total_rule_count,
        }


def create_rule_from_dict(data: Dict) -> Optional[Rule]:
    """Create a Rule from dictionary data."""
    action_str = data.get("action", "proxy").lower()
    try:
        action = RuleAction(action_str)
    except ValueError:
        action = RuleAction.PROXY

    rule_type = data.get("type", "domain")
    pattern = data.get("pattern") or data.get("domain") or data.get("ip") or data.get("cidr", "")

    return Rule(
        pattern=pattern,
        action=action,
        rule_type=rule_type,
        priority=data.get("priority", 0),
        source=data.get("source", "custom"),
        is_regex=data.get("regex", False),
        is_wildcard=data.get("wildcard", False),
    )


def load_rules_from_yaml(file_path: str) -> List[Rule]:
    """Load rules from a YAML file."""
    try:
        with open(file_path, "r", encoding="utf-8") as f:
            data = yaml.safe_load(f) or {}

        rules = []

        # Load direct domains
        for domain in data.get("direct_domains", []):
            if domain.startswith("*."):
                rules.append(Rule(
                    pattern=domain[2:],
                    action=RuleAction.DIRECT,
                    rule_type="domain_suffix",
                ))
            else:
                rules.append(Rule(
                    pattern=domain,
                    action=RuleAction.DIRECT,
                    rule_type="domain",
                ))

        # Load proxy domains
        for domain in data.get("proxy_domains", []):
            if domain.startswith("*."):
                rules.append(Rule(
                    pattern=domain[2:],
                    action=RuleAction.PROXY,
                    rule_type="domain_suffix",
                ))
            else:
                rules.append(Rule(
                    pattern=domain,
                    action=RuleAction.PROXY,
                    rule_type="domain",
                ))

        # Load IP CIDRs
        for cidr in data.get("direct_ips", []):
            rules.append(Rule(
                pattern=cidr,
                action=RuleAction.DIRECT,
                rule_type="ip_cidr",
            ))

        # Load custom rules
        for rule_data in data.get("custom_rules", []):
            rule = create_rule_from_dict(rule_data)
            if rule:
                rules.append(rule)

        logger.info(f"Loaded {len(rules)} rules from {file_path}")
        return rules

    except Exception as e:
        logger.error(f"Failed to load rules from {file_path}: {e}")
        return []
