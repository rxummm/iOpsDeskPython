import request from './request'

export function getServers() {
  return request.get('/servers')
}

// 登录页专用：匿名可读的 LPAR 列表（后端 /servers/options 已放行）
export function getServerOptions() {
  return request.get('/servers/options')
}

// 注意：没有「切换服务器」接口。各 LPAR 的口令独立，切换 LPAR 必须重新登录。
