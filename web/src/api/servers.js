import request from './request'

export function getServers() {
  return request.get('/servers')
}

// 登录页专用：匿名可读的 LPAR 列表（后端 /servers/options 已放行）
export function getServerOptions() {
  return request.get('/servers/options')
}

export function switchServer(server) {
  return request.post('/servers/switch', { server })
}