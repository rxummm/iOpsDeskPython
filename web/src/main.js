import { createApp } from 'vue'
import { createPinia } from 'pinia'
import { ElMessage } from 'element-plus'
import App from './App.vue'
import router from './router'
import { useMenuStore } from './stores/menu'
import { i18n } from './i18n'

// Element Plus components are auto-imported on demand by the unplugin in
// vite.config.js; the global stylesheet is still imported explicitly here.
import 'element-plus/dist/index.css'
import 'element-plus/theme-chalk/dark/css-vars.css'
import '@wangeditor/editor/dist/css/style.css'
import './styles.css'
import './styles/common.css'
import './styles/responsive.css'

const app = createApp(App)
const pinia = createPinia()
app.use(pinia)
app.use(i18n)

// Load the authoritative login/menu state from the backend before mounting so
// route guards never have to make decisions from an uninitialised store.
// Login state is NEVER derived from localStorage.
const menuStore = useMenuStore(pinia)
menuStore
  .fetchMenus()
  .catch((error) => {
    // 后端不可用时不能静默以"未登录"态挂载：否则用户会把故障误判成"没有权限"（F-05）
    console.error('[bootstrap] fetchMenus failed', error)
    // 401 已由拦截器提示过，避免启动期连弹两条
    if (!error?.handled) ElMessage.warning(i18n.global.t('common.backendUnavailable'))
  })
  .finally(() => {
    app.use(router)
    app.mount('#app')
  })