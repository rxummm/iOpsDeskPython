import { createRouter, createWebHistory } from 'vue-router'
import { ElMessage } from 'element-plus'
import Layout from '../layout/index.vue'
import { i18n } from '../i18n'
import { useMenuStore } from '../stores/menu'
import { reasonText } from '../utils/access'

const routes = [
  {
    path: '/',
    component: Layout,
    children: [
      {
        path: '',
        name: 'home',
        component: () => import('../views/Dashboard.vue'),
        meta: { accessLevel: 'PUBLIC', zone: 'PUBLIC', title: '首页', localeKey: 'menu.HOME', cached: true, affix: true, icon: 'Home' },
      },
      {
        path: 'workbench',
        name: 'workbench',
        component: () => import('../views/Workbench.vue'),
        meta: { accessLevel: 'LOGIN', zone: 'WORK', menuKey: 'WORKBENCH', title: '工作台', localeKey: 'pages.workbench', cached: true, icon: 'DataBoard' },
      },
      {
        path: 'login',
        name: 'login',
        component: () => import('../views/Login.vue'),
        meta: { accessLevel: 'PUBLIC', zone: 'PUBLIC', title: '登录', hideTags: true },
      },
      {
        path: 'help',
        name: 'help',
        component: () => import('../views/Help.vue'),
        meta: { accessLevel: 'PUBLIC', zone: 'PUBLIC', title: '帮助', localeKey: 'menu.HELP' },
      },
      {
        path: 'about',
        name: 'about',
        component: () => import('../views/About.vue'),
        meta: { accessLevel: 'PUBLIC', zone: 'PUBLIC', title: '关于', localeKey: 'menu.ABOUT' },
      },
      {
        path: 'orders',
        name: 'orders',
        component: () => import('../views/Orders.vue'),
        meta: { accessLevel: 'LOGIN', zone: 'WORK', menuKey: 'ORDER', title: '订单管理', localeKey: 'pages.orders', cached: true, icon: 'Document' },
      },
      {
        path: 'inventory-query',
        name: 'inventory-query',
        component: () => import('../views/InventoryQuery.vue'),
        meta: { accessLevel: 'LOGIN', zone: 'WORK', menuKey: 'INVENTORY_QUERY', title: '库存查询', localeKey: 'pages.inventoryQuery', cached: true, icon: 'Box' },
      },
      {
        path: 'location',
        name: 'location',
        component: () => import('../views/LocationManage.vue'),
        meta: { accessLevel: 'LOGIN', zone: 'WORK', menuKey: 'LOCATION', title: '库位管理', localeKey: 'pages.location', cached: true, icon: 'Location' },
      },
      {
        path: 'sales-report',
        name: 'sales-report',
        component: () => import('../views/SalesReport.vue'),
        meta: { accessLevel: 'GROUP', zone: 'WORK', menuKey: 'SALES_REPORT', title: '销售报表', localeKey: 'pages.salesReport', cached: true, icon: 'DataAnalysis' },
      },
      {
        path: 'fin-report',
        name: 'fin-report',
        component: () => import('../views/FinReport.vue'),
        meta: { accessLevel: 'GROUP', zone: 'WORK', menuKey: 'FIN_REPORT', title: '财务对账', localeKey: 'pages.finReport', cached: true, icon: 'Wallet' },
      },
      // 4 个监控页共用 MonitorPage.vue，由 meta.monitorKind 决定列与数据源；
      // 组件名统一为 monitor-page，与路由 name 不一致，因此不声明 cached，
      // 每次进入都重新拉取，保证监控数据是实时的。
      {
        path: 'monitor/job',
        name: 'monitor-job',
        component: () => import('../views/MonitorPage.vue'),
        meta: { accessLevel: 'GROUP', zone: 'OPS', menuKey: 'MONITOR_JOB', title: '作业监控', localeKey: 'pages.monitorJob', monitorKind: 'job', icon: 'Cpu' },
      },
      {
        path: 'monitor/performance',
        name: 'monitor-perf',
        component: () => import('../views/MonitorPage.vue'),
        meta: { accessLevel: 'GROUP', zone: 'OPS', menuKey: 'MONITOR_PERF', title: '性能监控', localeKey: 'pages.monitorPerf', monitorKind: 'perf', icon: 'TrendCharts' },
      },
      {
        path: 'monitor/messages',
        name: 'monitor-msg',
        component: () => import('../views/MonitorPage.vue'),
        meta: { accessLevel: 'GROUP', zone: 'OPS', menuKey: 'MONITOR_MSG', title: '消息队列', localeKey: 'pages.monitorMsg', monitorKind: 'msg', icon: 'Message' },
      },
      {
        path: 'monitor/system',
        name: 'monitor-sys',
        component: () => import('../views/MonitorPage.vue'),
        meta: { accessLevel: 'GROUP', zone: 'OPS', menuKey: 'MONITOR_SYS', title: '系统状态', localeKey: 'pages.monitorSys', monitorKind: 'sys', icon: 'Monitor' },
      },
      {
        path: 'access',
        name: 'access-manage',
        component: () => import('../views/AccessManage.vue'),
        meta: { accessLevel: 'LOGIN', zone: 'WORK', menuKey: 'ACCESS', title: '权限申请', localeKey: 'pages.access', cached: true, icon: 'Lock' },
      },
      {
        path: 'tabs-demo',
        name: 'tabs-demo',
        component: () => import('../views/TabsDemo.vue'),
        meta: { accessLevel: 'LOGIN', zone: 'WORK', menuKey: 'TABS_DEMO', title: 'Tab 示例', localeKey: 'pages.tabsDemo', cached: true, icon: 'Folder' },
      },
      {
        path: 'showcase',
        name: 'showcase',
        component: () => import('../views/Showcase.vue'),
        meta: { accessLevel: 'PUBLIC', zone: 'PUBLIC', title: '组件示例', localeKey: 'pages.showcase', cached: true, icon: 'DataBoard' },
      },
      {
        path: 'system/menu',
        name: 'menu-manage',
        component: () => import('../views/MenuManage.vue'),
        meta: { accessLevel: 'GROUP', zone: 'OPS', menuKey: 'SYSTEM', title: '菜单管理', localeKey: 'pages.menuManage', cached: true },
      },
      {
        path: 'system/permission',
        name: 'permission-manage',
        component: () => import('../views/PermissionManage.vue'),
        meta: { accessLevel: 'GROUP', zone: 'OPS', menuKey: 'SYSTEM', title: '权限管理', localeKey: 'pages.permissionManage', cached: true },
      },
      {
        path: 'system/route',
        name: 'route-manage',
        component: () => import('../views/RouteManage.vue'),
        meta: { accessLevel: 'GROUP', zone: 'OPS', menuKey: 'SYSTEM', title: '路由管理', localeKey: 'pages.routeManage', cached: true },
      },
      {
        path: 'system/audit',
        name: 'audit-log',
        component: () => import('../views/AuditLog.vue'),
        meta: { accessLevel: 'GROUP', zone: 'OPS', menuKey: 'SYSTEM', title: '审计日志', localeKey: 'pages.auditLog', cached: true },
      },
      {
        path: 'system',
        name: 'system',
        component: () => import('../views/System.vue'),
        meta: { accessLevel: 'GROUP', zone: 'OPS', menuKey: 'SYSTEM', title: '系统管理', localeKey: 'pages.system', cached: true, icon: 'Setting' },
      },
      {
        path: '/:pathMatch(.*)*',
        name: 'not-found',
        component: () => import('../views/NotFound.vue'),
        meta: { accessLevel: 'PUBLIC', zone: 'PUBLIC', title: '页面不存在', localeKey: 'pages.notFound' },
      },
    ],
  },
]

const router = createRouter({
  history: createWebHistory(),
  routes,
})

router.beforeEach(async (to, from, next) => {
  if (to.name === 'login') return next()

  // Login state comes exclusively from the backend-backed store, never from
  // localStorage or a client-side guess.
  const menuStore = useMenuStore()
  const level = to.meta.accessLevel || 'PUBLIC'

  if (level === 'PUBLIC') return next()

  if (level === 'LOGIN') {
    if (!menuStore.loggedIn) {
      return next({ name: 'login', query: { redirect: to.fullPath } })
    }
    // 用户级单独授权的场景：LOGIN 菜单也可能未下发，统一按菜单结果为准
    // 工作台/Tab 示例是登录即可访问的固定页，数据库中没有对应菜单行，不走菜单判权
    const LOGIN_ONLY_WITHOUT_MENU_ROW = new Set(['WORKBENCH', 'TABS_DEMO'])
    if (!to.meta.menuKey || LOGIN_ONLY_WITHOUT_MENU_ROW.has(to.meta.menuKey)) return next()
    // fail-closed：菜单未下发（无权限/已删除/隐藏）或 level<2 都拒绝，
    // 不能因为 find() 返回 undefined 就放行。
    const menu = menuStore.flatMenus.find((item) => item.menuKey === to.meta.menuKey)
    if (!menu || menu.canAccess === false) {
      ElMessage.warning(reasonText(menu?.reason))
      return next(false)
    }
    return next()
  }

  if (level === 'GROUP') {
    if (!menuStore.loggedIn) {
      return next({ name: 'login', query: { redirect: to.fullPath } })
    }

    // Never trust the snapshot: re-fetch permissions for GROUP routes.
    try {
      await menuStore.fetchMenus()
    } catch (_) {
      // Fall through with the last known state if the network call failed.
    }

    // If the session expired during the refresh, go back to login.
    if (!menuStore.loggedIn) {
      return next({ name: 'login', query: { redirect: to.fullPath } })
    }

    const menu = menuStore.flatMenus.find((item) => item.menuKey === to.meta.menuKey)
    if (!menu) {
      ElMessage.warning(i18n.global.t('common.noPermission'))
      return next(false)
    }
    if (menu.canAccess === false) {
      ElMessage.warning(reasonText(menu.reason))
      return next(false)
    }
    return next()
  }

  return next()
})

router.afterEach((to) => {
  document.title = `${to.meta?.title || 'iOpsDesk'} - iOpsDesk`
})

export default router