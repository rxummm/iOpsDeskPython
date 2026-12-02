import { defineStore } from 'pinia'
import { STORAGE_KEYS } from '../constants/storageKeys'
import { readJson, writeJson } from '../utils/storage'

const AFFIX_VIEWS = [{ path: '/', title: '首页', localeKey: 'menu.HOME', icon: 'Home', affix: true }]
// 访问标签只需保留最近若干个：localStorage 无界增长会让首屏解析变慢（L11）
const MAX_STORED_VIEWS = 12

function loadVisited() {
  const saved = readJson(STORAGE_KEYS.visitedViews, [])
  return Array.isArray(saved)
    ? saved.filter((v) => v && v.path && !v.affix && v.path !== '/')
    : []
}

function persist(views) {
  writeJson(STORAGE_KEYS.visitedViews, views.filter((v) => !v.affix))
}

export const useTagsStore = defineStore('tags', {
  state: () => ({
    visitedViews: [...AFFIX_VIEWS.map((v) => ({ ...v })), ...loadVisited()],
    cachedViews: [],
    refreshKeys: {},
  }),

  actions: {
    /** 用当前路由表对账持久化标签的缓存声明 */
    init(resolveMeta) {
      const saved = this.visitedViews
        .filter((v) => !v.affix)
        .map((v) => {
          const meta = resolveMeta ? resolveMeta(v.path) : null
          return { ...v, cacheName: meta?.cacheName || undefined }
        })
      this.visitedViews = [...AFFIX_VIEWS.map((v) => ({ ...v })), ...saved]
      this.syncCache()
    },

    addView(view) {
      const existing = this.visitedViews.find((v) => v.path === view.path)
      if (existing) {
        let changed = false
        if (view.icon && !existing.icon) { existing.icon = view.icon; changed = true }
        if (view.cacheName && !existing.cacheName) { existing.cacheName = view.cacheName; changed = true }
        if (changed) this.syncCache()
        return
      }
      const next = { ...view }
      if (next.affix) {
        const lastAffix = this.visitedViews.reduce((acc, v, i) => (v.affix ? i : acc), -1)
        this.visitedViews.splice(lastAffix + 1, 0, next)
      } else {
        this.visitedViews.push(next)
      }
      if (this.visitedViews.length > MAX_STORED_VIEWS) {
        // 保留全部 affix 标签 + 最近的普通标签
        const affix = this.visitedViews.filter((v) => v.affix)
        const normal = this.visitedViews.filter((v) => !v.affix)
        this.visitedViews = [
          ...affix,
          ...normal.slice(Math.max(0, normal.length - (MAX_STORED_VIEWS - affix.length))),
        ]
      }
      persist(this.visitedViews)
      this.syncCache()
    },

    syncCache() {
      this.cachedViews = this.visitedViews
        .filter((v) => v.cacheName)
        .map((v) => v.cacheName)
    },

    isAffix(view) {
      return Boolean(view?.affix)
    },

    closeView(view) {
      const index = this.visitedViews.findIndex((v) => v.path === view.path)
      if (index === -1 || this.visitedViews[index].affix) return null
      this.visitedViews.splice(index, 1)
      persist(this.visitedViews)
      this.syncCache()
      const remaining = this.visitedViews
      return remaining.length ? remaining[Math.min(index, remaining.length - 1)].path : '/'
    },

    closeOthers(view) {
      this.visitedViews = this.visitedViews.filter((v) => v.path === view.path || v.affix)
      persist(this.visitedViews)
      this.syncCache()
    },

    closeAll() {
      this.visitedViews = this.visitedViews.filter((v) => v.affix)
      persist(this.visitedViews)
      this.syncCache()
      return this.visitedViews[0]?.path || '/'
    },

    refreshView(view) {
      const key = view.path
      this.refreshKeys[key] = (this.refreshKeys[key] || 0) + 1
    },

    clear() {
      this.visitedViews = [...AFFIX_VIEWS.map((v) => ({ ...v }))]
      this.cachedViews = []
      this.refreshKeys = {}
      localStorage.removeItem(STORAGE_KEYS.visitedViews)
    },
  },
})