"""统一字符串规范化（对齐 TextNormalizer）：菜单键 / 用户名 / 用户组 / 区域 / 状态比对都必须走这里。"""

import re
from typing import Optional, Sequence


def upper(value: Optional[str]) -> Optional[str]:
    """去空白并转大写；空白输入返回 None。"""
    if value is None:
        return None
    value = value.strip()
    return value.upper() if value else None


def upper_or_empty(value: Optional[str]) -> str:
    """去空白并转大写；空白输入返回空串。"""
    if value is None:
        return ""
    value = value.strip()
    return value.upper() if value else ""


def upper_or_original_empty(value: Optional[str]) -> str:
    return upper_or_empty(value)


def trim_to_null(value: Optional[str]) -> Optional[str]:
    """去空白但保留大小写；空白输入返回 None。"""
    if value is None:
        return None
    value = value.strip()
    return value if value else None


def upper_list(values: Optional[Sequence[Optional[str]]]) -> list:
    """批量规范化：丢弃空值、去重、排序；None 输入返回空列表。"""
    if values is None:
        return []
    result = []
    for value in values:
        if value is None:
            continue
        value = value.strip()
        if value:
            result.append(value.upper())
    return sorted(set(result))


_IPV4_RE = re.compile(r"^(?:[0-9]{1,3}\.){3}[0-9]{1,3}$")


def is_ipv4(value: Optional[str]) -> bool:
    return bool(value and _IPV4_RE.match(value))