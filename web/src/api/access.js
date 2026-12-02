import request from './request'

export function getAccessMenus() {
  return request.get('/access/menus')
}

export function getAccessCatalog() {
  return request.get('/access/catalog')
}

export function submitAccessRequest(payload) {
  return request.post('/access/requests', payload)
}

export function getMyAccessRequests(status, page = 1, size = 20) {
  const params = { page, size }
  if (status) params.status = status
  return request.get('/access/requests/mine', { params })
}

export function cancelAccessRequest(id) {
  return request.post(`/access/requests/${id}/cancel`)
}

export function getAccessInbox(page = 1, size = 20) {
  return request.get('/access/requests/inbox', { params: { page, size } })
}

export function approveAccessRequest(id, note) {
  return request.post(`/access/requests/${id}/approve`, { note })
}

export function rejectAccessRequest(id, note) {
  return request.post(`/access/requests/${id}/reject`, { note })
}

// Admin
export function listAccessGrants(params) {
  return request.get('/admin/access/grants', { params })
}

export function batchAccessGrants(payload) {
  return request.post('/admin/access/grants/batch', payload)
}

export function revokeAccessGrant(id) {
  return request.post(`/admin/access/grants/${id}/revoke`)
}

export function grantsByMenu(menuKey) {
  return request.get(`/admin/access/grants/by-menu/${menuKey}`)
}

export function listAccessApprovers(params) {
  return request.get('/admin/access/approvers', { params })
}

export function addAccessApprover(payload) {
  return request.post('/admin/access/approvers', payload)
}

export function removeAccessApprover(id) {
  return request.delete(`/admin/access/approvers/${id}`)
}
