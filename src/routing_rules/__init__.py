"""
Routing Rules - Domain and IP based routing rules management.
"""

from routing_rules.matcher import RuleMatcher, Rule, RuleAction, load_rules_from_yaml
from routing_rules.dns_resolver import SplitDNSResolver, DNSResult, get_dns_resolver

__all__ = [
    "RuleMatcher",
    "Rule",
    "RuleAction",
    "load_rules_from_yaml",
    "SplitDNSResolver",
    "DNSResult",
    "get_dns_resolver",
]
