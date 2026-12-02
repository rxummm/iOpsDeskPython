"""菜单下发服务（对齐 MenuPermissionServiceImpl）。

唯一判定源是 AccessEvaluator（设计 §3、§4）。前端只按 level 渲染：
2=可用，1=可见待授权（跳申请页），0=不渲染。
"""

from typing import Optional

from app.core.text import upper
from app.repo.tables import select_all_menus
from app.security.login_user import LoginUser
from app.services.access_evaluator import get_access_evaluator

MENU_TYPE_DIR = "DIR"
MENU_TYPE_MENU = "MENU"
ZONE_PUBLIC = "PUBLIC"


def _cap_of(cap) -> int:
    from app.repo.tables import cap_of as repo_cap_of

    return repo_cap_of(cap)


def _to_vo(menu, level: int) -> dict:
    vo = {
        "menuKey": menu.menu_key,
        "menuName": menu.menu_name,
        "zone": menu.zone,
        "level": level,
        "sortOrder": menu.sort_order,
        "canAccess": level == 2,
        "reason": "NO_PERMISSION" if level == 1 else None,
        "parentKey": menu.parent_key,
        "menuType": menu.menu_type,
        "routeName": menu.route_name,
        # PATH 必须透出：前端 resolveMenuPath 优先用它，缺失时只能退回 routeName
        "path": menu.path,
        "icon": menu.icon,
        "children": [],
    }
    return vo


class MenuPermissionService:
    def __init__(self) -> None:
        self.access_evaluator = get_access_evaluator()

    def get_menus(self, user: Optional[LoginUser]) -> dict:
        all_menus = select_all_menus()

        if user is None:
            flat = [
                _to_vo(menu, 2)
                for menu in all_menus
                if menu.is_active and menu.zone == ZONE_PUBLIC
            ]
            capabilities = {vo["menuKey"]: 2 for vo in flat}
            return {
                "loggedIn": False,
                "username": None,
                "groups": [],
                "superAdmin": False,
                "menus": self._build_tree(flat),
                "capabilities": capabilities,
            }

        from app.services.group_query import query_groups

        groups = query_groups(user.username)
        evaluation = self.access_evaluator.evaluate(user.username, groups)
        admin = self.access_evaluator.is_admin(user.username)

        flat = []
        for menu in all_menus:
            if not menu.is_active:
                continue
            level = evaluation.level(menu.menu_key)
            if level < 1:
                continue
            flat.append(_to_vo(menu, level))
        tree = self._prune_empty_dirs(self._build_tree(flat))
        # 隐藏键不会出现在菜单树里，但按钮显隐需要它的 level
        capabilities = dict(evaluation.levels)
        return {
            "loggedIn": True,
            "username": user.username,
            "groups": groups,
            "superAdmin": admin,
            "menus": tree,
            "capabilities": capabilities,
        }

    def can_access(self, user: Optional[LoginUser], menu_key: Optional[str]) -> bool:
        if user is None or menu_key is None or not menu_key.strip():
            return False
        from app.services.group_query import query_groups

        level = self.access_evaluator.level_of(
            user.username, query_groups(user.username), menu_key
        )
        return level >= 2

    def is_admin(self, username: Optional[str]) -> bool:
        return self.access_evaluator.is_admin(username)

    @staticmethod
    def _prune_empty_dirs(tree: list[dict]) -> list[dict]:
        """剪掉 level=1 且没有可用子项的空目录，避免侧边栏出现空壳。"""
        for node in tree:
            node["children"] = MenuPermissionService._prune_empty_dirs(node["children"])
        pruned = []
        for node in tree:
            if node.get("menuType") == MENU_TYPE_DIR and node.get("level") == 1 \
                    and not node.get("children"):
                continue
            pruned.append(node)
        pruned.sort(key=lambda m: m.get("sortOrder") if m.get("sortOrder") is not None else 0)
        return pruned

    @staticmethod
    def _build_tree(flat: list[dict]) -> list[dict]:
        by_key: dict[str, dict] = {}
        for vo in flat:
            by_key[upper(vo["menuKey"])] = vo
        roots: list[dict] = []
        for vo in flat:
            parent_key = upper(vo.get("parentKey"))
            parent = by_key.get(parent_key) if parent_key else None
            if parent is None or parent is vo:
                roots.append(vo)
            else:
                parent["children"].append(vo)
        roots.sort(key=lambda m: m.get("sortOrder") if m.get("sortOrder") is not None else 0)
        return roots


_menu_service: MenuPermissionService | None = None


def get_menu_service() -> MenuPermissionService:
    global _menu_service
    if _menu_service is None:
        _menu_service = MenuPermissionService()
    return _menu_service