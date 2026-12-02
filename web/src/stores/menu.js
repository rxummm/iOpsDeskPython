import { defineStore } from 'pinia'
import { getMenus } from '../api/menus'
import { logout as logoutApi } from '../api/auth'
import { unwrap } from '../utils/response'

function bySort(a, b) {
  return (Number(a.sortOrder) || 0) - (Number(b.sortOrder) || 0)
}

export const useMenuStore = defineStore('menu', {
  state: () => ({
    loggedIn: false,
    username: null,
    groups: [],
    superAdmin: false,
    menus: [],
    // 后端下发的“全部菜单键 -> level”，包含不出现在侧边栏的隐藏权限键
    capabilities: {},
    loading: false,
  }),

  getters: {
    // Used for the sidebar when the visitor is anonymous.
    // 匿名侧边栏只展示 PUBLIC 区，判定依据为后端下发的 zone
    publicMenus: (state) =>
      state.menus.filter((menu) => menu.zone === 'PUBLIC').sort(bySort),
    // Used for the sidebar once the visitor is authenticated.
    allMenus: (state) => [...state.menus].sort(bySort),
    // Backend returns a tree; guards need a flat list keyed by menuKey.
    flatMenus: (state) => {
      const result = []
      const walk = (items) => {
        for (const item of items || []) {
          result.push(item)
          walk(item.children)
        }
      }
      walk(state.menus)
      return result.sort(bySort)
    },
    levelOf: (state) => (menuKey) => Number(state.capabilities?.[menuKey] ?? 0),
    canUse: (state) => (menuKey) => Number(state.capabilities?.[menuKey] ?? 0) >= 2,
  },

  actions: {
    async fetchMenus() {
      this.loading = true
      try {
        const data = unwrap(await getMenus()) || {}
        this.loggedIn = Boolean(data.loggedIn)
        this.username = data.username ?? null
        this.groups = Array.isArray(data.groups) ? [...data.groups] : []
        this.superAdmin = Boolean(data.superAdmin)
        this.menus = Array.isArray(data.menus) ? [...data.menus] : []
        this.capabilities = data.capabilities && typeof data.capabilities === 'object'
          ? { ...data.capabilities }
          : {}
        return data
      } finally {
        this.loading = false
      }
    },

    async logout() {
      // 先清本地登录态：退出期间的在途请求若返回 401，拦截器会据 loggedIn=false
      // 判定为"主动退出"而非"会话过期"，不会把用户踢到登录页。
      this.clearState()
      try {
        await logoutApi()
      } catch (_) {
        // 服务端登出失败（网络/会话已失效）也必须清理本地会话，不能停留在"已登录"（F-04）
      }
      // 菜单拉取失败不能阻断登出流程，调用方仍需继续跳转（F-04）
      try {
        await this.fetchMenus()
      } catch (_) {
        // 后端不可用时保持已清空的匿名态即可
      }
    },

    clearState() {
      this.loggedIn = false
      this.username = null
      this.groups = []
      this.superAdmin = false
      this.menus = []
      this.capabilities = {}
      // loading 也必须复位，否则 401 刷新失败后骨架屏/按钮一直转（F-10）
      this.loading = false
    },
  },
})