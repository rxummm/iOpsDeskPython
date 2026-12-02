import request from './request'

export function reloadPermissions() {
  return request.post('/admin/permissions/reload')
}

export function reloadErrorCodes() {
  return request.post('/admin/error-codes/reload')
}

export function listMenus() {
  return request.get('/admin/menus')
}

export function createMenu(payload) {
  return request.post('/admin/menus', payload)
}

export function updateMenu(menuKey, payload) {
  return request.put(`/admin/menus/${menuKey}`, payload)
}

export function deleteMenu(menuKey) {
  return request.delete(`/admin/menus/${menuKey}`)
}

// 旧 /admin/user-grants 与 /admin/super-admins 已下线；
// 授权统一使用 api/access.js 中的 /admin/access/grants 系列接口。

export function syncRoutes(routes) {
  return request.post('/admin/routes/sync', routes)
}
