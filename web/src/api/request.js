import axios from 'axios'
import { ElMessage } from 'element-plus'
import { i18n } from '../i18n'

// Authentication is cookie based: no Authorization header is ever added here.
const request = axios.create({
  baseURL: '/api/v1',
  withCredentials: true,
  timeout: 20000,
})

// A single in-flight refresh request shared by every 401 that happens at the
// same time, so a burst of requests cannot trigger a refresh storm.
let refreshPromise = null

export function refreshTokens() {
  if (!refreshPromise) {
    // Use plain axios (full URL) so the refresh call does not re-enter our own
    // response interceptor and recurse on a failing refresh.
    refreshPromise = axios
      .post('/api/v1/auth/refresh', {}, { withCredentials: true })
      .finally(() => {
        refreshPromise = null
      })
  }
  return refreshPromise
}

// 把后端统一信封里的 code/message 挂到 axios 错误上：上层只认 error.code / error.message，
// 不必再各自解包 response.data。
function applyEnvelope(error, body) {
  if (!body || typeof body !== 'object' || typeof body.code !== 'number' || body.code === 0) {
    return
  }
  error.code = body.code
  error.message = body.message || i18n.global.t('common.requestFailed')
  error.data = body.data
}

// responseType: 'blob' 时错误体也是 Blob（导出接口报错时后端仍返回 JSON 信封），
// 必须先读出来才能拿到 code/message，否则用户只会看到 axios 的通用文案。
async function readErrorBody(data) {
  if (data instanceof Blob && data.type.includes('json')) {
    try {
      return JSON.parse(await data.text())
    } catch (_) {
      return null
    }
  }
  return data
}

request.interceptors.response.use(
  (response) => {
    // Binary downloads bypass envelope handling entirely.
    if (response.config.responseType === 'blob') {
      // 导出接口用响应头回传行数/截断标记，而调用方只拿到 blob：
      // 把这几项挂到 blob 上，页面才能提示「已导出前 N 行」。
      const blob = response.data
      const headers = response.headers || {}
      try {
        blob.exportMeta = {
          rows: Number(headers['x-export-rows'] || 0),
          limit: Number(headers['x-export-limit'] || 0),
          truncated: String(headers['x-export-truncated'] || '') === 'true',
        }
      } catch (_) {
        // 极端环境（Blob 不可扩展）下忽略，导出本身仍然成功
      }
      return blob
    }

    const body = response.data
    if (body && typeof body === 'object' && body.code !== 0) {
      const message = body.message || i18n.global.t('common.requestFailed')
      const error = new Error(message)
      error.code = body.code
      error.message = message
      // 后端 TraceIdFilter 会把 X-Trace-Id 回写在响应头，报障时可直接定位。
      error.traceId = response.headers?.['x-trace-id'] || ''
      // Keep structured payloads (e.g. Excel import error rows) on the error.
      error.data = body.data
      return Promise.reject(error)
    }
    return body
  },
  async (error) => {
    const config = error.config
    if (error.response && error.response.status === 401 && config && !config._retry) {
      config._retry = true

      // 未登录态（含主动退出后 / 启动阶段）不要再调 refresh：
      // 匿名访问受保护接口（如头部的 /servers）必然 401，刷新也必然失败；
      // 失败分支里的 clearState() 会把 bootstrap 刚拉取的匿名菜单清空，导致侧边栏空白。
      let wasLoggedIn = false
      try {
        const { useMenuStore } = await import('../stores/menu')
        wasLoggedIn = useMenuStore().loggedIn
      } catch (__) {
        // Pinia 尚未安装（启动阶段）时按未登录处理
      }
      if (!wasLoggedIn) {
        error.handled = true
        error.code = 1002
        return Promise.reject(error)
      }

      try {
        await refreshTokens()
        return request(config)
      } catch (_) {
        // 登录态下会话真正过期：清理本地状态并跳登录页，避免 GROUP 页继续展示敏感数据
        try {
          const { useMenuStore } = await import('../stores/menu')
          useMenuStore().clearState()
        } catch (__) {
          // Pinia 尚未安装（启动阶段）时忽略
        }
        ElMessage.error(i18n.global.t('common.sessionExpired'))
        try {
          const { default: router } = await import('../router')
          const current = router.currentRoute.value
          if (current.name !== 'login') {
            router.replace({ name: 'login', query: { redirect: current.fullPath } })
          }
        } catch (__) {
          // 启动阶段路由尚未就绪时忽略，挂载后会以未登录态进入
        }
        error.handled = true
        error.code = 1002
        return Promise.reject(error)
      }
    }
    const status = error.response?.status
    // 非 2xx 但后端仍返回统一信封（404 / 409 等），优先用信封里的 code/message，
    // 否则用户只能看到 axios 的 “Request failed with status code 409”。
    applyEnvelope(error, await readErrorBody(error.response?.data))
    const traceId = error.response?.headers?.['x-trace-id'] || ''
    if (traceId) {
      error.traceId = traceId
      // 5xx 才把 traceId 拼进文案，避免普通校验错误干扰用户。
      if (status >= 500) error.message = `${error.message} [trace: ${traceId.slice(0, 8)}]`
    }
    return Promise.reject(error)
  },
)

export default request