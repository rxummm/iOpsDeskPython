"""权限求值内核（对齐 AccessEvaluator，设计文档 §3.1）。

  PUBLIC 区            -> level = 2，不读任何授权数据
  base = max(EVERYONE, 各 GROUP)              // 叠加
  p    = 个人行（精确键优先，'*' 兜底）        // 至多一条
  p == NONE -> level = 0（强制隐藏，压过一切） // 可 DENY
  否则      -> level = max(base, p)            // 提升或维持
  最后向上传播：level>=1 的菜单，其祖先至少为 1

结果按用户缓存，授权变更时失效（evict_all）。
"""


from collections import deque
from dataclasses import dataclass, field
import logging
from typing import Optional

from app.core.constants import (
    CAP_NONE,
    CAP_USE,
    CAP_VIEW,
    MENU_TYPE_DIR,
    MENU_TYPE_MENU,
    SOURCE_ADMIN,
    STATUS_ACTIVE,
    SUBJECT_EVERYONE,
    SUBJECT_GROUP,
    SUBJECT_USER,
    WILDCARD,
    ZONE_OPS,
    ZONE_PUBLIC,
    ZONE_WORK,
)
from app.core.namespace import EFFECTIVE_ACCESS_CACHE, MENUS_CACHE
from app.core.text import upper, upper_list
from app.db.server_context import cache_key as server_cache_key, get_server
from app.repo.tables import active_admin_grants, active_grants_for_user, select_all_menus

logger = logging.getLogger(__name__)


@dataclass


class Evaluation:
    levels: dict[str, int]
    banned: set[str] = field(default_factory=set)

    def level(self, menu_key: Optional[str]) -> int:
        if menu_key is None:
            return 0
        return self.levels.get(menu_key.upper(), 0)


def _cap_of(cap: Optional[str]) -> int:
    if cap is None:
        return 0
    value = cap.strip().upper()
    if value == CAP_USE:
        return 2
    if value == CAP_VIEW:
        return 1
    return 0


def _wider(left: Optional[str], right: Optional[str]) -> Optional[str]:
    if left is None:
        return right
    if right is None:
        return left
    return left if _cap_of(left) >= _cap_of(right) else right


class AccessEvaluator:
    def __init__(self) -> None:
        pass

    def evaluate(self, username: Optional[str], groups: list[str]) -> Evaluation:
        user = upper(username)
        normalized_groups = upper_list(groups)
        if user is None:
            return Evaluation(self._public_levels(), set())
        key = server_cache_key(user + "|" + ",".join(normalized_groups))
        cached = EFFECTIVE_ACCESS_CACHE.get(key)
        if cached is not None:
            return cached
        computed = self._compute(user, normalized_groups)
        EFFECTIVE_ACCESS_CACHE.put(key, computed)
        return computed

    def level_of(self, username: Optional[str], groups: list[str], menu_key: Optional[str]) -> int:
        return self.evaluate(username, groups).level(menu_key)

    def is_admin(self, username: Optional[str]) -> bool:
        """管理员 = 拥有 (USER, 本人, '*') 且 GRANT_SOURCE=ADMIN 的 USE 通配。"""
        user = upper(username)
        if user is None:
            return False
        grants = active_admin_grants(user)
        best_cap = None
        for grant in grants:
            best_cap = _wider(best_cap, grant.cap)
        return _cap_of(best_cap) == 2

    def menus(self) -> list:
        cache_key = server_cache_key("all")
        cached = MENUS_CACHE.get(cache_key)
        if cached is not None:
            return cached
        menus = select_all_menus()
        MENUS_CACHE.put(cache_key, menus)
        return menus

    def evict_all(self) -> None:
        EFFECTIVE_ACCESS_CACHE.clear()

    def _compute(self, username: str, groups: list[str]) -> Evaluation:
        grants = active_grants_for_user(username, groups)
        menus = self.menus()
        by_key: dict[str, object] = {}
        for menu in menus:
            by_key[upper(menu.menu_key)] = menu

        everyone: dict[str, str] = {}
        by_group: dict[str, dict[str, str]] = {}
        user_exact: dict[str, str] = {}
        user_wildcard: Optional[str] = None

        for grant in grants:
            grant_type = upper(grant.subject_type)
            menu_key = upper(grant.menu_key)
            cap = upper(grant.cap)
            if grant_type is None or menu_key is None or cap is None:
                continue
            # 运维区只接受管理员直授：BASELINE/SELF 即使写进库也不参与求值
            menu_definition = by_key.get(menu_key)
            if menu_definition is not None and ZONE_OPS == upper(menu_definition.zone) \
                    and grant.source != SOURCE_ADMIN:
                continue
            if grant_type == SUBJECT_EVERYONE:
                everyone[menu_key] = _wider(everyone.get(menu_key), cap)
            elif grant_type == SUBJECT_GROUP:
                group = upper(grant.subject_id)
                if group is None:
                    continue
                bucket = by_group.setdefault(group, {})
                bucket[menu_key] = _wider(bucket.get(menu_key), cap)
            elif grant_type == SUBJECT_USER:
                subject = upper(grant.subject_id)
                if username != subject:
                    continue
                if WILDCARD == menu_key:
                    user_wildcard = _wider(user_wildcard, cap)
                else:
                    user_exact[menu_key] = _wider(user_exact.get(menu_key), cap)

        levels: dict[str, int] = {}
        banned: set[str] = set()

        for menu in menus:
            menu_key = upper(menu.menu_key)
            if menu_key is None:
                continue
            if ZONE_PUBLIC == upper(menu.zone):
                levels[menu_key] = 2
                continue
            base = _cap_of(everyone.get(menu_key))
            for group in groups:
                group_grants = by_group.get(group)
                if group_grants is not None:
                    base = max(base, _cap_of(group_grants.get(menu_key)))

            personal = self._personal_cap(user_exact.get(menu_key), user_wildcard)
            if personal == CAP_NONE:
                level = 0
                banned.add(menu_key)
            else:
                level = max(base, _cap_of(personal))
            levels[menu_key] = level

        # 封禁目录必须连带封禁整棵子树
        children: dict[str, list[str]] = {}
        for menu in menus:
            parent = upper(menu.parent_key)
            if parent is not None:
                children.setdefault(parent, []).append(upper(menu.menu_key))
        pending = deque(banned)
        while pending:
            parent = pending.popleft()
            for child in children.get(parent, []):
                if child not in banned:
                    banned.add(child)
                    levels[child] = 0
                    pending.append(child)

        # 向上继承：可见节点的祖先链至少可见，但被封禁（含子树）的祖先不能被重新点亮
        for menu_key in list(levels.keys()):
            if levels.get(menu_key, 0) < 1 or menu_key in banned:
                continue
            current = by_key.get(menu_key)
            visited: set[str] = set()
            while current is not None and upper(current.menu_key) not in visited:
                visited.add(upper(current.menu_key))
                parent_key = upper(current.parent_key)
                if parent_key is None or parent_key in banned:
                    break
                levels[parent_key] = max(levels.get(parent_key, 0), 1)
                current = by_key.get(parent_key)

        return Evaluation(levels, banned)

    @staticmethod
    def _personal_cap(exact: Optional[str], wildcard: Optional[str]) -> Optional[str]:
        if exact == CAP_NONE:
            return CAP_NONE
        if exact is None:
            return wildcard
        if wildcard is None:
            return exact
        return _wider(exact, wildcard)

    def _public_levels(self) -> dict[str, int]:
        levels: dict[str, int] = {}
        for menu in self.menus():
            if ZONE_PUBLIC == upper(menu.zone):
                levels[upper(menu.menu_key)] = 2
        return levels


_evaluator: AccessEvaluator | None = None


def get_access_evaluator() -> AccessEvaluator:
    global _evaluator
    if _evaluator is None:
        _evaluator = AccessEvaluator()
    return _evaluator