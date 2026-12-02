"""可信反向代理地址匹配（对齐 TrustedProxyMatcher）。

只有"TCP 来源地址本身在名单里"才允许读 X-Forwarded-For，否则任何直连客户端
都能伪造来源绕过限流。
"""

import ipaddress
import logging
from typing import Optional

logger = logging.getLogger(__name__)


class TrustedProxyMatcher:
    def __init__(self, rules) -> None:
        self._rules = rules

    def is_empty(self) -> bool:
        return not self._rules

    def describe(self) -> str:
        return "[]" if not self._rules else str([r.source for r in self._rules])

    def matches(self, address: Optional[str]) -> bool:
        if not address:
            return False
        try:
            addr = ipaddress.ip_address(address.strip())
        except ValueError:
            return False
        for rule in self._rules:
            if rule.contains(addr):
                return True
        return False


class _Rule:
    def __init__(self, network, bits: int, source: str) -> None:
        self._network = network
        self._bits = bits
        self.source = source

    def contains(self, addr):
        if self._network.version != addr.version:
            return False
        return addr in self._network


def parse_trusted_proxies(raw: Optional[str]) -> TrustedProxyMatcher:
    rules = []
    if raw:
        for token in raw.split(","):
            value = token.strip()
            if value:
                rules.append(_parse_rule(value))
    return TrustedProxyMatcher(rules)


def _parse_rule(value: str) -> _Rule:
    import re

    address = value
    prefix_bits: Optional[int] = None
    slash = value.rfind("/")
    if slash > 0:
        address = value[:slash].strip()
        try:
            prefix_bits = int(value[slash + 1:].strip())
        except ValueError as exc:
            raise ValueError(f"trusted-proxies 的掩码不是数字: {value}") from exc
    network = _parse_network(address)
    if network is None:
        raise ValueError(
            f"trusted-proxies 含无法解析的地址: {value}（只支持 IPv4/IPv4 CIDR/IPv6 字面量，不支持主机名）"
        )
    max_bits = network.max_prefixlen
    bits = max_bits if prefix_bits is None else prefix_bits
    if bits < 0 or bits > max_bits:
        raise ValueError(f"trusted-proxies 的掩码超出范围: {value}（0-{max_bits}）")
    return _Rule(network, bits, value)


def _parse_network(address: str):
    value = address.strip()
    if value.startswith("[") and "]" in value:
        value = value[1:value.index("]")]
    if ":" in value or _ipv4_literal(value):
        try:
            return ipaddress.ip_network(value, strict=False)
        except ValueError:
            return None
    return None


def _ipv4_literal(value: str) -> bool:
    import re

    if not re.fullmatch(r"\d{1,3}\.\d{1,3}\.\d{1,3}\.\d{1,3}", value):
        return False
    return all(0 <= int(part) <= 255 for part in value.split("."))