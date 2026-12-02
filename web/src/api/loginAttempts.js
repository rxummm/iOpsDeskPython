import request from './request'

// LOGIN_ATTEMPT 是控制库里的全局表：这里看到的是所有 LPAR 的累计失败计数
export function listLoginAttempts() {
  return request.get('/admin/login-attempts')
}

export function unlockLoginAttempt(username) {
  return request.post(`/admin/login-attempts/${encodeURIComponent(username)}/unlock`)
}
