<template>
  <div>
    <el-row :gutter="16">
      <el-col v-for="card in cards" :key="card.key" :xs="12" :sm="12" :md="8" :lg="6">
        <el-card shadow="never" class="stat-card">
          <div class="stat">
            <div class="stat-icon" :style="{ background: card.color }">
              <el-icon :size="24"><component :is="card.iconComponent" /></el-icon>
            </div>
            <div>
              <div class="stat-value">{{ card.value }}</div>
              <div class="stat-title">{{ t(card.title) }}</div>
            </div>
          </div>
        </el-card>
      </el-col>
    </el-row>

    <el-card shadow="never" class="mt16">
      <template #header>{{ t('dashboard.servers') }}</template>
      <RxSkeleton :loading="loading" type="table" :rows="4" :columns="4">
        <el-table :data="servers" size="small" border>
          <el-table-column prop="name" :label="t('admin.username')" min-width="140" />
          <el-table-column prop="database" :label="t('dashboard.database')" min-width="180" />
          <el-table-column :label="t('dashboard.status')" width="120">
            <template #default="{ row }">
              <el-tag :type="row.current ? 'success' : 'info'" size="small">
                {{ row.current ? t('dashboard.current') : t('dashboard.standby') }}
              </el-tag>
            </template>
          </el-table-column>
          <el-table-column :label="t('dashboard.environment')" width="110">
            <template #default>
              <el-tag type="warning" size="small">{{ t('header.mock') }}</el-tag>
            </template>
          </el-table-column>
        </el-table>
      </RxSkeleton>
    </el-card>

    <el-card shadow="never" class="mt16">
      <template #header>{{ t('dashboard.quickAccess') }}</template>
      <div class="quick-links">
        <el-button v-for="link in links" :key="link.name" @click="router.push({ name: link.name })">
          <el-icon><component :is="link.icon" /></el-icon>
          {{ t(link.title) }}
        </el-button>
      </div>
    </el-card>
  </div>
</template>

<script setup>
/**
 * 工作台：登录后才能访问的统计概览。
 * 原首页（Dashboard.vue）改为纯公共页，所有需要登录的接口调用都收敛到这里。
 */
defineOptions({ name: 'workbench' })
import { computed, onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import { useI18n } from 'vue-i18n'
import { Box, DataBoard, Document, Monitor, Setting } from '@element-plus/icons-vue'
import { getServers } from '../api/servers'
import { getOrders } from '../api/orders'
import { getInventories } from '../api/inventory'
import { getMonitorJobs } from '../api/monitor'
import { useServerReload } from '../utils/useServerReload'
import { useMenuStore } from '../stores/menu'
import { showWarning } from '../utils/response'

const { t } = useI18n()
const router = useRouter()
const menuStore = useMenuStore()
const loading = ref(false)
const servers = ref([])
const counts = ref({ orders: 0, inventory: 0, jobs: 0 })

const cards = computed(() => [
  { key: 'servers', title: 'dashboard.servers', value: servers.value.length, iconComponent: Monitor, color: 'var(--app-primary)' },
  { key: 'orders', title: 'dashboard.orders', value: counts.value.orders, iconComponent: Document, color: 'var(--app-success)' },
  { key: 'inventory', title: 'dashboard.inventory', value: counts.value.inventory, iconComponent: Box, color: 'var(--app-warning)' },
  { key: 'jobs', title: 'dashboard.jobs', value: counts.value.jobs, iconComponent: Setting, color: 'var(--app-info)' },
])

const links = computed(() => [
  { name: 'orders', title: 'pages.orders', icon: Document, permission: 'ORDER' },
  { name: 'inventory-query', title: 'pages.inventoryQuery', icon: Box, permission: 'INVENTORY_QUERY' },
  { name: 'monitor-job', title: 'pages.monitorJob', icon: Monitor, permission: 'MONITOR_JOB' },
  { name: 'system', title: 'pages.system', icon: Setting, permission: 'SYSTEM' },
  { name: 'tabs-demo', title: 'pages.tabsDemo', icon: Box },
  { name: 'showcase', title: 'pages.showcase', icon: DataBoard },
].filter((link) => !link.permission || menuStore.canUse(link.permission)))

async function load() {
  loading.value = true
  counts.value = { orders: 0, inventory: 0, jobs: 0 }
  // 直接刷新到工作台时，父布局的菜单请求可能还没返回；先补齐 capabilities 再判权
  if (!menuStore.capabilities || Object.keys(menuStore.capabilities).length === 0) {
    await menuStore.fetchMenus().catch(() => {})
  }
  let firstError = null
  try {
    const res = await getServers()
    const data = res?.data || {}
    servers.value = (data.servers || []).map((name) => ({
      name,
      // fake-mode 下每个逻辑 LPAR 对应一个 MySQL 库；真实 IBM i 下没有“库别名”，只显示平台
      database: data.fakeMode
        ? (name === 'US400CND' ? 'iopsdeskdb' : `iopsdesk_${name.toLowerCase()}`)
        : 'Db2 for i',
      current: name === data.current,
    }))
  } catch (error) {
    servers.value = []
    firstError = error
  }
  const safeFetch = async (fn, key, permission) => {
    // 无权限时直接跳过请求，避免工作台对普通用户刷出 403 告警
    if (permission && !menuStore.canUse(permission)) {
      counts.value[key] = 0
      return
    }
    try {
      const res = await fn()
      const data = res?.data
      counts.value[key] = data?.total ?? (Array.isArray(data) ? data.length : 0)
    } catch (error) {
      counts.value[key] = 0
      firstError = firstError || error
    }
  }
  await Promise.all([
    safeFetch(() => getOrders({ page: 1, size: 1 }), 'orders', 'ORDER'),
    safeFetch(() => getInventories({ page: 1, size: 1 }), 'inventory', 'INVENTORY_QUERY'),
    safeFetch(() => getMonitorJobs(), 'jobs', 'MONITOR_JOB'),
  ])
  loading.value = false
  if (firstError) showWarning(firstError, 'dashboard.partialLoadFailed')
}

onMounted(load)
useServerReload(load)
</script>

<style scoped>
.stat-card { margin-bottom: 0; }
.stat { display: flex; align-items: center; gap: 14px; }
.stat-icon {
  width: 48px; height: 48px; border-radius: 8px; display: flex;
  align-items: center; justify-content: center; color: var(--app-text-on-primary); flex-shrink: 0;
}
.stat-value { font-size: 22px; font-weight: 700; color: var(--app-text); }
.stat-title { font-size: 12px; color: var(--app-text-muted); margin-top: 4px; }
.mt16 { margin-top: 16px; }
.quick-links { display: flex; flex-wrap: wrap; gap: 10px; }
</style>
