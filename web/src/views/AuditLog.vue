<template>
  <div class="page-container">
    <DataTable
      :title="t('pages.auditLog')"
      :data="rows"
      :loading="loading"
      :total="total"
      v-model:page="page"
      v-model:size="size"
      v-model:visible-columns="visibleColumns"
      :columns="columnOptions"
      :has-filters="hasFilters"
      @reset-columns="resetColumns"
      @reset-search="resetSearch"
      @change="onPageChange"
      @size-change="onSizeChange"
    >
      <template #actions>
        <span class="count">{{ t('common.total') }} {{ total }}</span>
        <el-button type="primary" size="small" @click="search">{{ t('common.search') }}</el-button>
        <el-button size="small" @click="resetSearch">{{ t('common.reset') }}</el-button>
      </template>

      <template #toolbar>
        <div class="audit-filters">
          <el-input
            v-model="params.username"
            :placeholder="t('audit.usernamePlaceholder')"
            clearable
            style="width: 170px"
            @keyup.enter="search"
            @clear="search"
          />
          <el-input
            v-model="params.action"
            :placeholder="t('audit.actionPlaceholder')"
            clearable
            style="width: 190px"
            @keyup.enter="search"
            @clear="search"
          />
          <el-input
            v-model="params.traceId"
            :placeholder="t('audit.traceIdPlaceholder')"
            clearable
            style="width: 210px"
            @keyup.enter="search"
            @clear="search"
          />
          <el-select
            v-model="params.server"
            :placeholder="t('audit.serverPlaceholder')"
            clearable
            style="width: 150px"
          >
            <el-option v-for="item in serverOptions" :key="item" :label="item" :value="item" />
          </el-select>
          <el-date-picker
            v-model="dateRange"
            type="datetimerange"
            value-format="YYYY-MM-DDTHH:mm:ss"
            :default-time="defaultTime"
            :shortcuts="rangeShortcuts"
            :start-placeholder="t('audit.fromPlaceholder')"
            :end-placeholder="t('audit.toPlaceholder')"
            unlink-panels
            style="width: 360px"
          />
        </div>
        <div class="audit-hint">{{ t('audit.timeRangeHint') }}</div>
        <div class="audit-hint">{{ t('audit.readonlyHint') }}</div>
      </template>

      <el-table-column v-if="isColumnVisible('time')" :label="t('audit.time')" width="170">
        <template #default="{ row }"><TimeText :value="row.createTime" /></template>
      </el-table-column>
      <el-table-column
        v-if="isColumnVisible('username')"
        prop="username"
        :label="t('audit.username')"
        width="130"
      />
      <el-table-column
        v-if="isColumnVisible('action')"
        prop="action"
        :label="t('audit.action')"
        min-width="170"
        show-overflow-tooltip
      />
      <el-table-column
        v-if="isColumnVisible('target')"
        prop="target"
        :label="t('audit.target')"
        width="130"
        show-overflow-tooltip
      />
      <el-table-column v-if="isColumnVisible('server')" :label="t('audit.server')" width="120">
        <template #default="{ row }">{{ row.server || '-' }}</template>
      </el-table-column>
      <el-table-column
        v-if="isColumnVisible('ip')"
        prop="ip"
        :label="t('audit.ip')"
        width="130"
      />
      <el-table-column v-if="isColumnVisible('result')" :label="t('audit.result')" width="130">
        <template #default="{ row }">
          <el-tag size="small" :type="resultType(row.result)">{{ row.result }}</el-tag>
        </template>
      </el-table-column>
      <el-table-column
        v-if="isColumnVisible('detail')"
        prop="detail"
        :label="t('audit.detail')"
        min-width="240"
        show-overflow-tooltip
      />
      <el-table-column v-if="isColumnVisible('traceId')" :label="t('audit.traceId')" min-width="190">
        <template #default="{ row }">
          <span class="trace-id">{{ row.traceId || '-' }}</span>
        </template>
      </el-table-column>
    </DataTable>
  </div>
</template>

<script setup>
defineOptions({ name: 'audit-log' })

import { computed } from 'vue'
import { useI18n } from 'vue-i18n'
import DataTable from '../components/DataTable.vue'
import TimeText from '../components/TimeText.vue'
import { listAuditLogs } from '../api/audit'
import { useColumnSettings } from '../composables/useColumnSettings'
import { useTablePage } from '../composables/useTablePage'
import { useServerStore } from '../stores/server'

const { t } = useI18n()
const serverStore = useServerStore()

const columnOptions = computed(() => [
  { key: 'time', label: t('audit.time') },
  { key: 'username', label: t('audit.username') },
  { key: 'action', label: t('audit.action') },
  { key: 'target', label: t('audit.target') },
  { key: 'server', label: t('audit.server') },
  { key: 'ip', label: t('audit.ip') },
  { key: 'result', label: t('audit.result') },
  { key: 'detail', label: t('audit.detail') },
  { key: 'traceId', label: t('audit.traceId') },
])
const { visible: visibleColumns, isVisible: isColumnVisible, reset: resetColumns } =
  useColumnSettings('audit-log', columnOptions.value.map((column) => column.key))

const {
  rows, total, loading, params, page, size, hasFilters,
  search, resetSearch, onPageChange, onSizeChange,
} = useTablePage({
  fetchApi: (query) => listAuditLogs(query),
  defaultSize: 50,
  // 审计表全局集中（自带 SERVER 列），不随 LPAR 切换，所以不使用 useServerReload
  defaultParams: () => ({ username: '', action: '', server: '', traceId: '', from: '', to: '' }),
})

/** LPAR 下拉直接用服务端下发的全集，未加载时退回可切换列表 */
const serverOptions = computed(() =>
  serverStore.allServers.length ? serverStore.allServers : serverStore.servers,
)

/**
 * 时间范围与 params.from/to 双向映射，交给 useTablePage 一起发给后端。
 *
 * 结束时间默认 23:59:59：默认 00:00:00 时选「今天」会把当天数据整段排除，
 * 用户很容易误以为筛选坏了（后端是包含边界的闭区间比较）。
 */
const defaultTime = [new Date(2000, 0, 1, 0, 0, 0), new Date(2000, 0, 1, 23, 59, 59)]

function startOfDay(daysAgo) {
  const date = new Date()
  date.setDate(date.getDate() - daysAgo)
  date.setHours(0, 0, 0, 0)
  return date
}

function endOfDay(daysAgo) {
  const date = startOfDay(daysAgo)
  date.setHours(23, 59, 59, 0)
  return date
}

/** 常用区间快捷项，避免用户手选到 00:00 之后查不到当天数据 */
const rangeShortcuts = computed(() => [
  { text: t('audit.today'), value: () => [startOfDay(0), endOfDay(0)] },
  { text: t('audit.last7Days'), value: () => [startOfDay(6), endOfDay(0)] },
  { text: t('audit.last30Days'), value: () => [startOfDay(29), endOfDay(0)] },
])

const dateRange = computed({
  get: () => (params.from && params.to ? [params.from, params.to] : null),
  set: (value) => {
    params.from = value?.[0] || ''
    params.to = value?.[1] || ''
  },
})

function resultType(result) {
  return String(result || '').toUpperCase() === 'SUCCESS' ? 'success' : 'danger'
}
</script>

<style scoped>
.audit-filters {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  align-items: center;
}
.audit-hint {
  margin-top: 8px;
  color: var(--app-text-muted, #909399);
  font-size: 12px;
}
.count {
  margin-right: 12px;
}
.trace-id {
  font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace;
  font-size: 12px;
}
</style>
