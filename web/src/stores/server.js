import { defineStore } from 'pinia'
import { getServerOptions, getServers } from '../api/servers'
import { unwrap } from '../utils/response'

/**
 * 当前会话所在的 LPAR。
 *
 * 一个会话只属于一台 LPAR：菜单、权限、业务数据都来自这台。
 * 各 LPAR 的简名与口令互相独立，切换 LPAR 就是重新登录，
 * 所以这里只有读取状态，没有「切换」动作。
 */
export const useServerStore = defineStore('server', {
  state: () => ({
    current: 'US400CND',
    // 下拉框可选的 LPAR 列表（登录页与顶栏共用）
    servers: [],
    loading: false,
  }),

  getters: {
    // 只有一台 LPAR 时没有可切换的目标
    selectDisabled: (state) => state.servers.length <= 1,
  },

  actions: {
    apply(data, fallbackServer) {
      this.current = data.current || fallbackServer || this.current
      this.servers = Array.isArray(data.servers) ? [...data.servers] : this.servers
      return data
    },

    /** 登录页用：未登录状态下只拿 LPAR 列表 */
    async fetchOptions() {
      const data = unwrap(await getServerOptions()) || {}
      this.current = data.current || this.current
      this.servers = Array.isArray(data.servers) ? [...data.servers] : []
      return data
    },

    async fetchServers() {
      const data = unwrap(await getServers()) || {}
      return this.apply(data)
    },

  },
})
