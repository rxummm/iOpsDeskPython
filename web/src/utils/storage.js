/**
 * localStorage 读写封装：浏览器禁用存储 / 配额已满 / 内容被手动改坏时都不抛异常。
 * 原先各模块各自 try/catch（有的还不 catch），行为不一致，统一走这里。
 */
export function readString(key, fallback = null) {
  try {
    const value = localStorage.getItem(key)
    return value === null ? fallback : value
  } catch (_) {
    return fallback
  }
}

export function writeString(key, value) {
  try {
    localStorage.setItem(key, value)
  } catch (_) {
    // 存储不可用时静默降级为「不持久化」，不影响页面功能
  }
}

export function readJson(key, fallback) {
  try {
    const raw = localStorage.getItem(key)
    return raw === null ? fallback : JSON.parse(raw)
  } catch (_) {
    return fallback
  }
}

export function writeJson(key, value) {
  try {
    localStorage.setItem(key, JSON.stringify(value))
  } catch (_) {
    // 同上：无法持久化时忽略
  }
}