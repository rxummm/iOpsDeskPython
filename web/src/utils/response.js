import { ElMessage } from 'element-plus'
import { i18n } from '../i18n'
import { ERROR_CODES } from '../constants/errorCode'

/**
 * 响应信封解包。响应拦截器返回的是 ApiResponse 信封（{ code, data, message }），
 * 这里统一取出 data；同时兼容未经过拦截器的裸 axios 响应（{ data }）
 * 以及直接返回裸值的场景（如 blob）。
 */
export function unwrap(response) {
  if (response && typeof response === 'object') {
    if ('code' in response) {
      return response.data
    }
    const keys = Object.keys(response)
    if (keys.length === 1 && keys[0] === 'data') {
      return response.data
    }
  }
  return response
}

/**
 * 列表信封解包：统一取出数组。
 * 后端分页返回 { records, total }，部分接口直接返回数组，两种形态都在此收敛。
 */
export function unwrapList(response) {
  const data = unwrap(response)
  if (Array.isArray(data)) {
    return data
  }
  return Array.isArray(data?.records) ? data.records : []
}

/**
 * 错误文案解析（P2-3）：按错误码 / 失败类型分别给出可操作文案，
 * 而不是一律把 axios 的 "Request failed with status code 500" 甩给用户。
 */
function resolveMessage(error, fallbackKey) {
  // 拦截器已提示过（如 401 续期失败），此处不再重复弹窗
  if (error?.handled) {
    return null
  }
  const code = typeof error?.code === 'number' ? error.code : null
  if (code === ERROR_CODES.UNAUTHORIZED) {
    return i18n.global.t('common.sessionExpired')
  }
  if (code === ERROR_CODES.NO_PERMISSION) {
    return i18n.global.t('common.noPermission')
  }
  if (error?.code === 'ECONNABORTED') {
    return i18n.global.t('common.timeoutError')
  }
  // 没有信封 code 且没有响应体：断网 / 服务未启动
  if (!code && !error?.response) {
    return i18n.global.t('common.networkError')
  }
  // 有响应但后端没给信封（网关 502、代理错误页等）
  if (!code && error?.response) {
    return i18n.global.t('common.serverError')
  }
  return error?.message || i18n.global.t(fallbackKey)
}

/**
 * 统一错误提示：优先后端 message（拦截器已把 code/traceId 结构化挂到 error 上），
 * 缺失时回退到 i18n key，避免各页面各写一套 `error?.message || t(...)`。
 */
export function showError(error, fallbackKey = 'common.loadFailed') {
  const message = resolveMessage(error, fallbackKey)
  if (message) ElMessage.error(message)
}

/**
 * 统一警告提示：语义同 showError，用于「失败但不阻断流程」的场景（如列表加载失败）。
 */
export function showWarning(error, fallbackKey = 'common.loadFailed') {
  const message = resolveMessage(error, fallbackKey)
  if (message) ElMessage.warning(message)
}