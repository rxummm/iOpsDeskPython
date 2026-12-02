import { defineStore } from 'pinia'
import { getServerOptions, getServers, switchServer } from '../api/servers'
import { unwrap } from '../utils/response'

export const useServerStore = defineStore('server', {
  state: () => ({
    current: 'US400CND',
    // 登录时选择的 LPAR：切回这里永远放行（不校验目标机用户状态）
    loginServer: null,
    // 下拉框实际可选项。后端始终下发全部 LPAR，
    // 能否真正进入由切换时「目标机用户是否存在且启用」决定。
    servers: [],
    allServers: [],
    fakeMode: true,
    canSwitch: false,
    loading: false,
  }),

  getters: {
    // 只有「没有可切换的目标」时才禁用下拉框（例如配置里只有一台 LPAR）
    selectDisabled: (state) => state.servers.length <= 1,
  },

  actions: {
    apply(data, fallbackServer) {
      this.current = data.current || fallbackServer || this.current
      this.loginServer = data.loginServer ?? this.loginServer
      this.allServers = Array.isArray(data.servers) ? [...data.servers] : this.allServers
      const selectable = data.switchable ?? data.servers
      this.servers = Array.isArray(selectable) ? [...selectable] : this.servers
      this.fakeMode = Boolean(data.fakeMode)
      this.canSwitch = Boolean(data.canSwitch)
      return data
    },

    /** 登录页用：未登录状态下只拿 LPAR 列表 */
    async fetchOptions() {
      const data = unwrap(await getServerOptions()) || {}
      this.current = data.current || this.current
      this.loginServer = data.current || this.loginServer
      this.allServers = Array.isArray(data.servers) ? [...data.servers] : []
      this.servers = [...this.allServers]
      this.fakeMode = Boolean(data.fakeMode)
      this.canSwitch = false
      return data
    },

    async fetchServers() {
      const data = unwrap(await getServers()) || {}
      return this.apply(data)
    },

    async switchTo(server) {
      this.loading = true
      // 先暂存旧状态：切换后拉菜单失败时必须回滚，不能只改 current 留下错配的菜单
      const before = {
        current: this.current,
        loginServer: this.loginServer,
        servers: [...this.servers],
        allServers: [...this.allServers],
        fakeMode: this.fakeMode,
        canSwitch: this.canSwitch,
      }
      try {
        const data = unwrap(await switchServer(server)) || {}
        this.apply(data, server)
        // 菜单 / 权限 / 用户组都随 LPAR 换了一套；用新 current 重新拉取，失败则回滚
        const { useMenuStore } = await import('./menu')
        try {
          await useMenuStore().fetchMenus()
        } catch (error) {
          Object.assign(this, before)
          // 回滚后尽量恢复旧 LPAR 的菜单；失败则交给路由守卫处理
          await useMenuStore().fetchMenus().catch(() => {})
          throw error
        }
        return data
      } finally {
        this.loading = false
      }
    },
  },
})