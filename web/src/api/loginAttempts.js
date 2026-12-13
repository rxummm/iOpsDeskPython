import request from './request'

// LOGIN_ATTEMPT 在控制库，但计数按 (LPAR, 用户名) 区分：一台机输错只锁那台的登录
export function listLoginAttempts() {
  return request.get('/admin/login-attempts')
}

// 传 server 只解锁该 LPAR 的计数；不传则清掉该账号在所有 LPAR 的计数
export function unlockLoginAttempt(username, server) {
  const params = server ? { server } : undefined
  return request.post(`/admin/login-attempts/${encodeURIComponent(username)}/unlock`, null, { params })
}
