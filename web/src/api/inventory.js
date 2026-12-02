import request from './request'

export function getInventories(params) {
  return request.get('/inventory', { params })
}

export function getInventory(id) {
  return request.get(`/inventory/${id}`)
}

export function createInventory(payload) {
  return request.post('/inventory', payload)
}

export function updateInventory(id, payload) {
  return request.put(`/inventory/${id}`, payload)
}

export function deleteInventory(id) {
  return request.delete(`/inventory/${id}`)
}

export function getLocations(params) {
  return request.get('/inventory/locations', { params })
}

export function getLocation(id) {
  return request.get(`/inventory/locations/${id}`)
}

export function createLocation(payload) {
  return request.post('/inventory/locations', payload)
}

export function updateLocation(id, payload) {
  return request.put(`/inventory/locations/${id}`, payload)
}

export function deleteLocation(id) {
  return request.delete(`/inventory/locations/${id}`)
}
