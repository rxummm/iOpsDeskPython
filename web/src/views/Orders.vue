<template>
  <div class="page-container">
    <DataTable
      :title="t('pages.orders')"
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
        <el-button type="primary" @click="openCreate()">{{ t('common.create') }}</el-button>
        <el-button @click="doExport('excel')">{{ t('common.exportExcel') }}</el-button>
        <el-button @click="doExport('pdf')">{{ t('common.exportPdf') }}</el-button>
        <el-upload
          class="import-upload"
          :show-file-list="false"
          :before-upload="handleBeforeUpload"
          accept=".xlsx,.xls"
        >
          <el-button>{{ t('common.importExcel') }}</el-button>
        </el-upload>
      </template>

      <template #toolbar>
      <QueryBar
        v-model:keyword="params.customerName"
        :placeholder="t('orders.customerName')"
        @force-search="search"
        @reset="resetSearch"
      >
        <DictSelect
          v-model="params.status"
          dict="ORDER_STATUS"
          :placeholder="t('orders.allStatus')"
          style="width: 160px"
        />
        <template #right>
          <span class="count">{{ t('common.total') }} {{ total }}</span>
        </template>
      </QueryBar>

      <div v-if="stats.length" class="stats-row">
        <div v-for="item in stats" :key="item.status" class="stat-item">
          {{ labelOf(item.status) }}：{{ item.count }}
          <span class="stat-amount">¥{{ item.totalAmount }}</span>
        </div>
      </div>
      </template>

          <el-table-column v-if="isColumnVisible('orderId')" prop="orderId" label="ID" width="90" />
          <el-table-column
            v-if="isColumnVisible('customerName')"
            prop="customerName"
            :label="t('orders.customerName')"
            min-width="140"
          />
          <el-table-column
            v-if="isColumnVisible('amount')"
            prop="amount"
            :label="t('orders.amount')"
            width="120"
          />
          <el-table-column v-if="isColumnVisible('status')" :label="t('common.status')" width="120">
            <template #default="{ row }">
              <StatusTag :value="row.status" :map="orderStatusMap" />
            </template>
          </el-table-column>
          <el-table-column v-if="isColumnVisible('remarkHtml')" :label="t('orders.remark')" min-width="220">
            <template #default="{ row }">
              <div class="remark-preview" v-html="sanitizeHtml(row.remarkHtml) || '-'"></div>
            </template>
          </el-table-column>
          <el-table-column
            v-if="isColumnVisible('version')"
            prop="version"
            :label="t('common.version')"
            width="80"
          />
          <el-table-column v-if="isColumnVisible('createTime')" :label="t('orders.createTime')" min-width="170">
            <template #default="{ row }"><TimeText :value="row.createTime" /></template>
          </el-table-column>
          <el-table-column :label="t('common.actions')" width="150" fixed="right">
            <template #default="{ row }">
              <TableActions :row="row" :actions="rowActions" />
            </template>
          </el-table-column>
    </DataTable>

    <el-dialog v-model="dialogVisible" :title="dialogTitle" width="720px" destroy-on-close>
      <el-form ref="formRef" :model="form" :rules="formRules" label-width="84px">
        <el-form-item :label="t('orders.customerName')" prop="customerName">
          <el-input v-model="form.customerName" :placeholder="t('common.pleaseInput')" />
        </el-form-item>
        <el-form-item :label="t('orders.amount')" prop="amount">
          <el-input-number v-model="form.amount" :precision="2" :min="0" style="width: 100%" />
        </el-form-item>
        <el-form-item :label="t('common.status')" prop="status">
          <DictSelect
            v-model="form.status"
            dict="ORDER_STATUS"
            :clearable="false"
            filterable
            allow-create
            style="width: 100%"
          />
        </el-form-item>
        <el-form-item v-if="isEdit" :label="t('common.version')" prop="version">
          <!-- 版本号由后端乐观锁维护，客户端只读展示，避免手改导致并发校验失真 -->
          <el-input :model-value="String(form.version ?? '')" disabled />
        </el-form-item>
        <el-form-item :label="t('orders.remark')">
          <RichEditor v-model="form.remarkHtml" />
        </el-form-item>
      </el-form>

      <template #footer>
        <el-button @click="dialogVisible = false">{{ t('common.cancel') }}</el-button>
        <el-button type="primary" :loading="saving" @click="submitForm">{{ t('common.save') }}</el-button>
      </template>
    </el-dialog>

    <el-dialog v-model="importVisible" :title="t('orders.importTitle')" width="520px">
      <template v-if="importResult">
        <p>
          {{ t('orders.importSummary', {
            total: importResult.total || 0,
            success: importResult.success || 0,
            fail: importResult.errors?.length || 0,
          }) }}
        </p>
        <el-table
          v-if="importResult.errors?.length"
          :data="importResult.errors"
          size="small"
          border
        >
          <el-table-column prop="row" :label="t('orders.rowNo')" width="80" />
          <el-table-column prop="message" :label="t('orders.errorMessage')" />
        </el-table>
        <el-alert
          v-else
          :title="t('orders.importAllSuccess')"
          type="success"
          :closable="false"
          show-icon
        />
      </template>
    </el-dialog>
  </div>
</template>

<script setup>
defineOptions({ name: 'orders' })

import { computed, onMounted, ref } from 'vue'
import { useI18n } from 'vue-i18n'
import { ElMessage } from 'element-plus'
import RichEditor from '../components/RichEditor.vue'
import QueryBar from '../components/QueryBar.vue'
import DictSelect from '../components/DictSelect.vue'
import TableActions from '../components/TableActions.vue'
import DataTable from '../components/DataTable.vue'
import StatusTag from '../components/StatusTag.vue'
import TimeText from '../components/TimeText.vue'
import {
  getOrders,
  getOrder,
  createOrder,
  updateOrder,
  deleteOrder,
  getOrderStats,
  exportExcel,
  exportPdf,
  importExcel,
} from '../api/orders'
import { downloadBlob } from '../utils/download'
import { useServerReload } from '../utils/useServerReload'
import { ORDER_STATUS_TAG_MAP as orderStatusMap } from '../utils/tagType'
import { useColumnSettings } from '../composables/useColumnSettings'
import { useDict } from '../composables/useDict'
import { cleanParams, useTablePage } from '../composables/useTablePage'
import { useFormDialog } from '../composables/useFormDialog'
import { useConfirmDelete } from '../composables/useConfirmDelete'
import { showError, unwrap } from '../utils/response'
import { sanitizeHtml } from '../utils/sanitizeHtml'

const { t } = useI18n()
const { labelOf } = useDict('ORDER_STATUS')

const columnOptions = computed(() => [
  { key: 'orderId', label: 'ID' },
  { key: 'customerName', label: t('orders.customerName') },
  { key: 'amount', label: t('orders.amount') },
  { key: 'status', label: t('common.status') },
  { key: 'remarkHtml', label: t('orders.remark') },
  { key: 'version', label: t('common.version') },
  { key: 'createTime', label: t('orders.createTime') },
])
const { visible: visibleColumns, isVisible: isColumnVisible, reset: resetColumns } =
  useColumnSettings('orders', columnOptions.value.map((column) => column.key))

const {
  rows, total, loading, params, page, size, hasFilters,
  load, search, resetSearch, onPageChange, onSizeChange,
} = useTablePage({
  fetchApi: (query) => getOrders(query),
  defaultParams: () => ({ customerName: '', status: '' }),
  syncQuery: true,
})

const stats = ref([])
async function loadStats() {
  try {
    const data = unwrap(await getOrderStats())
    stats.value = Array.isArray(data) ? data : []
  } catch (_) {
    stats.value = []
  }
}

function refreshAll() {
  return Promise.all([load(), loadStats()])
}

const {
  visible: dialogVisible,
  saving,
  isEdit,
  title: dialogTitle,
  formRef,
  form,
  rules: formRules,
  openCreate,
  openEdit: openEditDialog,
  submit: submitForm,
} = useFormDialog({
  createEmpty: () => ({
    orderId: undefined,
    customerName: '',
    amount: null,
    status: '',
    remarkHtml: '',
    version: undefined,
  }),
  rules: (mode) => ({
    customerName: [{ required: true, message: t('common.pleaseInput'), trigger: 'blur' }],
    amount: [{ required: true, type: 'number', message: t('common.pleaseInput'), trigger: 'change' }],
    status: [{ required: true, message: t('common.pleaseSelect'), trigger: 'change' }],
    version: [
      {
        required: mode === 'edit',
        type: 'number',
        message: t('common.pleaseInput'),
        trigger: 'change',
      },
    ],
  }),
  createTitleKey: 'orders.createTitle',
  editTitleKey: 'orders.editTitle',
  save: async ({ mode, form: data }) => {
    const payload = {
      customerName: data.customerName,
      amount: data.amount,
      status: data.status,
      remarkHtml: data.remarkHtml || '',
    }
    if (mode === 'create') await createOrder(payload)
    else await updateOrder(data.orderId, { ...payload, version: data.version })
  },
  onSuccess: refreshAll,
})

async function handleEdit(row) {
  let detail = row
  try {
    const response = await getOrder(row.orderId)
    if (response?.data) detail = response.data
  } catch (_) {
    // 退回到表格行数据
  }
  await openEditDialog(detail)
}

const { removeLoading, confirmRemove } = useConfirmDelete({
  deleteApi: (row) => deleteOrder(row.orderId),
  confirmMessage: (row) => t('orders.deleteConfirm', { id: row.orderId }),
  onSuccess: refreshAll,
})

const rowActions = computed(() => [
  { key: 'edit', label: t('common.edit'), onClick: handleEdit },
  {
    key: 'delete',
    label: t('common.delete'),
    type: 'danger',
    loading: (row) => removeLoading.value === row.orderId,
    onClick: confirmRemove,
  },
])

async function doExport(type) {
  try {
    // 导出使用与列表相同的筛选条件（空值会被清掉），保证“筛什么就导什么”
    const query = cleanParams({ ...params })
    const blob = type === 'pdf' ? await exportPdf(query) : await exportExcel(query)
    downloadBlob(blob, type === 'pdf' ? 'orders.pdf' : 'orders.xlsx')
    // 导出有行数上限，超限是截断而不是报错：不提示的话用户会以为导出了全量
    const meta = blob?.exportMeta
    if (meta?.truncated) {
      ElMessage.warning(t('orders.exportTruncated', { rows: meta.rows, limit: meta.limit }))
    } else if (meta?.rows) {
      ElMessage.success(t('orders.exportDone', { rows: meta.rows }))
    }
  } catch (error) {
    showError(error, 'common.exportFailed')
  }
}

const importVisible = ref(false)
const importResult = ref(null)

// Returning false prevents Element Plus from auto-uploading; the multipart
// request is posted manually below.
async function handleBeforeUpload(file) {
  try {
    const response = await importExcel(file)
    const result = unwrap(response) || {}
    importResult.value = result
    importVisible.value = true
    ElMessage.success(t('common.importSuccess', { count: result.success || 0 }))
    await refreshAll()
  } catch (error) {
    const errorRows = error.data?.errors
    if (Array.isArray(errorRows) && errorRows.length) {
      importResult.value = {
        total: error.data.total || 0,
        success: 0,
        errors: errorRows,
      }
      importVisible.value = true
    }
    showError(error, 'common.importFailed')
  }
  return false
}

onMounted(loadStats)
useServerReload(refreshAll)
</script>