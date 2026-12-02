import request from './request'

// 按用户递增令牌版本：该用户所有 access/refresh token 在缓存周期（默认 ≤10 秒）内失效
export function revokeUserSessions(username) {
  return request.post(`/admin/sessions/${encodeURIComponent(username)}/revoke`)
}
