import { onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { showError, unwrapList } from '../utils/response'
import { useServerReload } from '../utils/useServerReload'

/**
 * 只读列表页的通用数据加载（监控页等）：一次性拉全量、不分页、切服务器后重载。
 * 原先 4 个监控页各写一遍 load() + catch + ElMessage，收敛到这里。
 *
 * options.pollMs > 0 时开启定时轮询（监控数据只有轮询才有意义）：
 * 页面不可见时跳过，避免后台标签页空跑请求；组件卸载时自动清理定时器。
 */
export function useSimpleList(fetchApi, errorKey = 'common.loadFailed', options = {}) {
  const pollMs = Number(options.pollMs) || 0
  const rows = ref([])
  const loading = ref(false)
  // 轮询页需要时间锚点：用户看不到「这批数据是什么时候取的」就无法判断新旧
  const lastUpdatedAt = ref(null)
  const autoRefresh = ref(pollMs > 0)
  let timer = null

  async function load() {
    loading.value = true
    try {
      rows.value = unwrapList(await fetchApi())
      lastUpdatedAt.value = new Date()
    } catch (error) {
      rows.value = []
      showError(error, errorKey)
    } finally {
      loading.value = false
    }
  }

  function stopPolling() {
    if (timer) {
      clearInterval(timer)
      timer = null
    }
  }

  function startPolling() {
    stopPolling()
    if (!pollMs || !autoRefresh.value) return
    timer = setInterval(() => {
      // 上一次还没回来就跳过本轮，避免慢接口堆积请求
      if (!document.hidden && !loading.value) load()
    }, pollMs)
  }

  watch(autoRefresh, (enabled) => (enabled ? startPolling() : stopPolling()))

  onMounted(() => {
    load()
    startPolling()
  })
  useServerReload(load)
  onBeforeUnmount(stopPolling)

  return { rows, loading, load, autoRefresh, pollMs, lastUpdatedAt }
}