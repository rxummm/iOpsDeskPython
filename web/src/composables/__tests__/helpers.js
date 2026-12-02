import { createApp } from 'vue'
import { createI18n } from 'vue-i18n'
import zhCN from '../../i18n/zh-CN.json'

/** 在组件上下文里运行 composable，让 onMounted / useI18n 正常工作 */
export function withSetup(composable) {
  let result
  const i18n = createI18n({ legacy: false, locale: 'zh-CN', messages: { 'zh-CN': zhCN } })
  const app = createApp({
    setup() {
      result = composable()
      return () => null
    },
  })
  app.use(i18n)
  app.mount(document.createElement('div'))
  return { result, app }
}

export function flush() {
  return new Promise((resolve) => setTimeout(resolve, 0))
}
