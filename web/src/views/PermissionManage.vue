<template>
  <div class="page-container">
    <DataTable
      :title="t('admin.permissionList')"
      :data="rows"
      :loading="loading"
      v-model:visible-columns="visibleColumns"
      :columns="columnOptions"
      @reset-columns="resetColumns"
    >
      <template #actions>
        <span class="count">{{ t('common.total') }} {{ rows.length }}</span>
        <el-button size="small" @click="load">{{ t('common.refresh') }}</el-button>
      </template>

      <template #toolbar>
        <div class="grant-hint">{{ t('access.readonlyHint') }}</div>
        <QueryBar
          v-model:keyword="keyword"
          :placeholder="t('menuManage.keyword')"
          :show-refresh="false"
          @force-search="load"
          @reset="resetKeyword"
        />
      </template>

      <el-table-column v-if="isColumnVisible('id')" prop="id" label="ID" width="70" />
      <el-table-column v-if="isColumnVisible('subjectType')" prop="subjectType" :label="t('access.subjectType')" width="110" />
      <el-table-column v-if="isColumnVisible('subjectId')" prop="subjectId" :label="t('access.subject')" min-width="130" />
      <el-table-column v-if="isColumnVisible('menuKey')" prop="menuKey" :label="t('access.menuKey')" min-width="150" />
      <el-table-column v-if="isColumnVisible('cap')" prop="cap" :label="t('access.cap')" width="90" />
      <el-table-column v-if="isColumnVisible('source')" prop="source" :label="t('access.source')" width="100" />
      <el-table-column v-if="isColumnVisible('status')" :label="t('common.status')" width="110">
        <template #default="{ row }">
          <el-tag size="small" :type="row.expired ? 'warning' : statusType(row.status)">
            {{ row.expired ? t('access.expired') : row.status }}
          </el-tag>
        </template>
      </el-table-column>
      <el-table-column v-if="isColumnVisible('expireAt')" :label="t('access.expireAt')" width="180">
        <template #default="{ row }"><TimeText :value="row.expireAt" /></template>
      </el-table-column>
    </DataTable>
  </div>
</template>

<script setup>
defineOptions({ name: 'permission-manage' })

import { computed, onMounted, ref } from 'vue'
import { useI18n } from 'vue-i18n'
import QueryBar from '../components/QueryBar.vue'
import DataTable from '../components/DataTable.vue'
import TimeText from '../components/TimeText.vue'
import { listAccessGrants } from '../api/access'
import { useColumnSettings } from '../composables/useColumnSettings'
import { useServerReload } from '../utils/useServerReload'
import { showError, unwrapList } from '../utils/response'

const { t } = useI18n()

const keyword = ref('')
const loading = ref(false)
const allRows = ref([])

const columnOptions = computed(() => [
  { key: 'id', label: 'ID' },
  { key: 'subjectType', label: t('access.subjectType') },
  { key: 'subjectId', label: t('access.subject') },
  { key: 'menuKey', label: t('access.menuKey') },
  { key: 'cap', label: t('access.cap') },
  { key: 'source', label: t('access.source') },
  { key: 'status', label: t('common.status') },
  { key: 'expireAt', label: t('access.expireAt') },
])
const { visible: visibleColumns, isVisible: isColumnVisible, reset: resetColumns } =
  useColumnSettings('permission-grants', columnOptions.value.map((column) => column.key))

const rows = computed(() => {
  const kw = keyword.value.trim().toLowerCase()
  if (!kw) return allRows.value
  return allRows.value.filter((row) =>
    [row.subjectId, row.menuKey, row.subjectType, row.source].some((value) =>
      String(value ?? '').toLowerCase().includes(kw),
    ),
  )
})

function statusType(status) {
  if (status === 'ACTIVE') return 'success'
  if (status === 'REVOKED') return 'info'
  return 'warning'
}

async function load() {
  loading.value = true
  try {
    const res = await listAccessGrants()
    const now = Date.now()
    allRows.value = unwrapList(res).map((row) => ({
      ...row,
      // 求值层按 EXPIRE_AT 过滤，这里只做展示派生，避免管理员把已过期行误读为仍生效
      expired: Boolean(row.expireAt) && new Date(row.expireAt).getTime() <= now,
    }))
  } catch (error) {
    showError(error, 'common.loadFailed')
  } finally {
    loading.value = false
  }
}

function resetKeyword() {
  keyword.value = ''
  return load()
}

onMounted(load)
useServerReload(load)
</script>

<style scoped>
.grant-hint {
  margin-bottom: 12px;
  color: var(--app-text-muted, #909399);
  font-size: 12px;
}
.count {
  margin-right: 12px;
}
</style>