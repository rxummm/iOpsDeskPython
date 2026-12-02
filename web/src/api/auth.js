import request from './request'

export function login(payload) {
  return request.post('/auth/login', payload)
}

export function logout() {
  return request.post('/auth/logout')
}

// Exposed for completeness; the response interceptor itself uses this shared
// singleton when it needs to recover from a 401.
export { refreshTokens } from './request'
