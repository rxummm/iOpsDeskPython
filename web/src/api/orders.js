import request from './request'

export function getOrders(params) {
  return request.get('/orders', { params })
}

export function getOrder(id) {
  return request.get(`/orders/${id}`)
}

export function createOrder(payload) {
  return request.post('/orders', payload)
}

export function updateOrder(id, payload) {
  return request.put(`/orders/${id}`, payload)
}

export function deleteOrder(id) {
  return request.delete(`/orders/${id}`)
}

export function getOrderStats() {
  return request.get('/orders/stats')
}

// 导出必须带上列表当前的筛选条件，否则“筛完再导出”会拿到全量数据
export function exportExcel(params) {
  return request.get('/orders/export/excel', { params, responseType: 'blob' })
}

export function exportPdf(params) {
  return request.get('/orders/export/pdf', { params, responseType: 'blob' })
}

export function importExcel(file) {
  const formData = new FormData()
  formData.append('file', file)
  // Let the browser/axios set the multipart boundary.
  return request.post('/orders/import/excel', formData)
}
