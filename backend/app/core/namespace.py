"""缓存注册表：进程内共享的命名缓存（对齐 CacheNames + CacheManager）。"""

from app.core.cache import TTLCache

# 全部菜单（按 LPAR 隔离）
MENUS_CACHE = TTLCache(maxsize=100, ttl_seconds=300)
# 用户组（按 LPAR 隔离）
USER_GROUPS_CACHE = TTLCache(maxsize=10_000, ttl_seconds=60)
# 权限求值结果（按用户 + 组 + LPAR 隔离）
EFFECTIVE_ACCESS_CACHE = TTLCache(maxsize=10_000, ttl_seconds=300)
# 用户令牌版本（全局，不含身份信息）
TOKEN_VERSION_CACHE = TTLCache(maxsize=10_000, ttl_seconds=10)


def get_cache(name: str) -> TTLCache:
    return {
        "menus": MENUS_CACHE,
        "user_groups": USER_GROUPS_CACHE,
        "effective_access": EFFECTIVE_ACCESS_CACHE,
        "token_version": TOKEN_VERSION_CACHE,
    }.get(name, MENUS_CACHE)