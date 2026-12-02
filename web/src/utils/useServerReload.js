import { onBeforeUnmount, onMounted } from 'vue'
import { APP_EVENTS } from '../constants/events'

/** 切换 AS400 服务器后重新加载当前页面数据。 */
export function useServerReload(load) {
  const handler = () => load()
  onMounted(() => window.addEventListener(APP_EVENTS.SERVER_CHANGED, handler))
  onBeforeUnmount(() => window.removeEventListener(APP_EVENTS.SERVER_CHANGED, handler))
}