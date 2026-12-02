/**
 * 菜单 → 前端路由解析（参考 RXAS400ADM 的 SubMenu：index 用路由 path）。
 *
 * 后端菜单表有 ROUTE_NAME（历史数据）和 PATH（C6 新增，菜单管理可维护）。
 * 优先用 PATH（需能在前端路由表命中），其次用 ROUTE_NAME 反查，最后退回空串。
 * 这样新增菜单不需要再改前端硬编码的 nameToKey / routeNameByKey 映射。
 */

function safeResolve(router, route) {
  try {
    const resolved = router.resolve(route)
    if (!resolved?.matched?.length) return null
    // 未命中的 path 会落到通配 404 路由，不能当作有效目标
    return resolved.name === 'not-found' ? null : resolved
  } catch (_) {
    return null
  }
}

/** 菜单点击后要跳转的 path，目录或无效配置返回空串 */
export function resolveMenuPath(router, menu) {
  if (!menu) return ''
  if (menu.path) {
    const resolved = safeResolve(router, menu.path)
    if (resolved) return resolved.path
  }
  if (menu.routeName) {
    const resolved = safeResolve(router, { name: menu.routeName })
    if (resolved) return resolved.path
  }
  // 兜底：后端 routeName 可能与前端路由 name 不一致（例如 ACCESS 是 'access'，
  // 前端路由 name 是 'access-manage'），且 PATH 可能在旧数据里为空。
  // 此时按 menuKey 反查路由 meta，避免菜单点了没反应。
  if (menu.menuKey) {
    const key = String(menu.menuKey).toUpperCase()
    const matched = router.getRoutes().find(
      (route) => route.name && String(route.meta?.menuKey || '').toUpperCase() === key,
    )
    if (matched) {
      const resolved = safeResolve(router, { name: matched.name })
      if (resolved) return resolved.path
    }
  }
  return ''
}

/** el-menu 的 index：可跳转菜单用 path（与 route.path 对齐），目录退回 menuKey */
export function resolveMenuIndex(router, menu) {
  const path = resolveMenuPath(router, menu)
  if (path) return path
  return `dir:${menu?.menuKey || menu?.menuName || ''}`
}

/**
 * 面包屑祖先链：按 MENU_PERMISSION 的 PARENT_KEY 向上追溯。
 * 返回当前菜单的祖先（不含自身），供 el-breadcrumb 渲染。
 */
export function resolveMenuTrail(flatMenus, menuKey) {
  if (!menuKey) return []
  const byKey = new Map((flatMenus || []).map((menu) => [menu.menuKey, menu]))
  const trail = []
  let node = byKey.get(menuKey)
  const visited = new Set()

  while (node?.parentKey && byKey.has(node.parentKey) && !visited.has(node.parentKey)) {
    visited.add(node.parentKey)
    const parent = byKey.get(node.parentKey)
    trail.unshift(parent)
    node = parent
  }
  return trail
}
