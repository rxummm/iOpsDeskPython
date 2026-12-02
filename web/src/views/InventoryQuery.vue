<template>
  <div class="page-container">
    <DataTable
      :title="t('pages.inventoryQuery')"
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
        <el-button v-if="canManage" type="primary" @click="openCreate()">{{ t('common.create') }}</el-button>
      </template>

      <template #toolbar>
      <QueryBar
        v-model:keyword="params.itemNo"
        :placeholder="t('inventory.itemNo')"
        @force-search="search"
        @reset="resetSearch"
      >
        <el-input
          v-model="params.warehouse"
          clearable
          :placeholder="t('inventory.warehouse')"
          style="width: 180px"
          @keyup.enter="search"
        />
        <DictSelect
          v-model="params.status"
          dict="INVENTORY_STATUS"
          :placeholder="t('common.all')"
          style="width: 140px"
        />
        <template #right>
          <span class="count">{{ t('common.total') }} {{ total }}</span>
        </template>
      </QueryBar>

      </template>

          <el-table-column v-if="isColumnVisible('inventoryId')" prop="inventoryId" label="ID" width="80" />
          <el-table-column
            v-if="isColumnVisible('itemNo')"
            prop="itemNo"
            :label="t('inventory.itemNo')"
            width="130"
          />
          <el-table-column
            v-if="isColumnVisible('itemName')"
            prop="itemName"
            :label="t('inventory.itemName')"
            min-width="140"
          />
          <el-table-column
            v-if="isColumnVisible('warehouse')"
            prop="warehouse"
            :label="t('inventory.warehouse')"
            min-width="160"
          />
          <el-table-column
            v-if="isColumnVisible('locationCode')"
            prop="locationCode"
            :label="t('inventory.locationCode')"
            width="110"
          />
          <el-table-column v-if="isColumnVisible('qty')" prop="qty" :label="t('inventory.qty')" width="100" />
          <el-table-column
            v-if="isColumnVisible('safetyQty')"
            prop="safetyQty"
            :label="t('inventory.safetyQty')"
            width="110"
          />
          <el-table-column v-if="isColumnVisible('status')" :label="t('common.status')" width="100">
            <template #default="{ row }">
              <StatusTag :value="row.status" :map="commonStatusMap" />
            </template>
          </el-table-column>
          <el-table-column v-if="canManage" :label="t('common.actions')" width="140" fixed="right">
            <template #default="{ row }">
              <TableActions :row="row" :actions="rowActions" />
            </template>
          </el-table-column>
    </DataTable>

    <el-dialog v-model="dialogVisible" :title="dialogTitle" width="560px" destroy-on-close>
      <el-form ref="formRef" :model="form" :rules="formRules" label-width="90px">
        <el-form-item :label="t('inventory.itemNo')" prop="itemNo">
          <el-input v-model="form.itemNo" />
        </el-form-item>
        <el-form-item :label="t('inventory.itemName')" prop="itemName">
          <el-input v-model="form.itemName" />
        </el-form-item>
        <el-form-item :label="t('inventory.warehouse')" prop="warehouse">
          <el-input v-model="form.warehouse" />
        </el-form-item>
        <el-form-item :label="t('inventory.locationCode')">
          <el-input v-model="form.locationCode" />
        </el-form-item>
        <el-form-item :label="t('inventory.qty')" prop="qty">
          <el-input-number v-model="form.qty" :min="0" :precision="2" />
        </el-form-item>
        <el-form-item :label="t('inventory.safetyQty')">
          <el-input-number v-model="form.safetyQty" :min="0" :precision="2" />
        </el-form-item>
        <el-form-item :label="t('inventory.unit')">
          <el-input v-model="form.unit" />
        </el-form-item>
        <el-form-item :label="t('common.status')">
          <DictSelect v-model="form.status" dict="INVENTORY_STATUS" :clearable="false" style="width: 100%" />
        </el-form-item>
        <el-form-item v-if="isEdit" :label="t('common.version')" prop="version">
          <el-input :model-value="String(form.version ?? '')" disabled />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="dialogVisible = false">{{ t('common.cancel') }}</el-button>
        <el-button type="primary" :loading="saving" @click="submitForm">{{ t('common.save') }}</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup>
defineOptions({ name: 'inventory-query' })

import { computed } from 'vue'
import { useI18n } from 'vue-i18n'
import QueryBar from '../components/QueryBar.vue'
import DictSelect from '../components/DictSelect.vue'
import TableActions from '../components/TableActions.vue'
import DataTable from '../components/DataTable.vue'
import StatusTag from '../components/StatusTag.vue'
import {
  getInventories, getInventory, createInventory, updateInventory, deleteInventory,
} from '../api/inventory'
import { useServerReload } from '../utils/useServerReload'
import { useMenuStore } from '../stores/menu'
import { COMMON_STATUS_TAG_MAP as commonStatusMap } from '../utils/tagType'
import { useColumnSettings } from '../composables/useColumnSettings'
import { useTablePage } from '../composables/useTablePage'
import { useFormDialog } from '../composables/useFormDialog'
import { useConfirmDelete } from '../composables/useConfirmDelete'

const { t } = useI18n()
const menuStore = useMenuStore()
// 读接口要 INVENTORY_QUERY 的 VIEW/USE，写接口单独要隐藏键 INVENTORY_MANAGE
const canManage = computed(() => menuStore.canUse('INVENTORY_MANAGE'))

const columnOptions = computed(() => [
  { key: 'inventoryId', label: 'ID' },
  { key: 'itemNo', label: t('inventory.itemNo') },
  { key: 'itemName', label: t('inventory.itemName') },
  { key: 'warehouse', label: t('inventory.warehouse') },
  { key: 'locationCode', label: t('inventory.locationCode') },
  { key: 'qty', label: t('inventory.qty') },
  { key: 'safetyQty', label: t('inventory.safetyQty') },
  { key: 'status', label: t('common.status') },
])
const { visible: visibleColumns, isVisible: isColumnVisible, reset: resetColumns } =
  useColumnSettings('inventory', columnOptions.value.map((column) => column.key))

const {
  rows, total, loading, params, page, size, hasFilters,
  load, search, resetSearch, onPageChange, onSizeChange,
} = useTablePage({
  fetchApi: (query) => getInventories(query),
  defaultParams: () => ({ itemNo: '', warehouse: '', status: '' }),
  syncQuery: true,
})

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
    inventoryId: null,
    itemNo: '',
    itemName: '',
    warehouse: '',
    locationCode: '',
    qty: 0,
    safetyQty: 0,
    unit: 'EA',
    status: 'NORMAL',
    version: undefined,
  }),
  rules: (mode) => ({
    itemNo: [{ required: true, message: t('common.pleaseInput'), trigger: 'blur' }],
    itemName: [{ required: true, message: t('common.pleaseInput'), trigger: 'blur' }],
    warehouse: [{ required: true, message: t('common.pleaseInput'), trigger: 'blur' }],
    qty: [{ required: true, type: 'number', message: t('common.pleaseInput'), trigger: 'change' }],
    version: [
      { required: mode === 'edit', type: 'number', message: t('common.pleaseInput'), trigger: 'change' },
    ],
  }),
  createTitleKey: 'inventory.createTitle',
  editTitleKey: 'inventory.editTitle',
  save: async ({ mode, form: data }) => {
    const payload = {
      itemNo: data.itemNo,
      itemName: data.itemName,
      warehouse: data.warehouse,
      locationCode: data.locationCode,
      qty: data.qty,
      safetyQty: data.safetyQty,
      unit: data.unit,
      status: data.status,
    }
    if (mode === 'create') await createInventory(payload)
    else await updateInventory(data.inventoryId, { ...payload, version: data.version })
  },
  onSuccess: () => load(),
})

async function handleEdit(row) {
  let detail = row
  try {
    const response = await getInventory(row.inventoryId)
    if (response?.data) detail = response.data
  } catch (_) {
    // 退回到表格行数据
  }
  await openEditDialog(detail)
}

const { removeLoading, confirmRemove } = useConfirmDelete({
  deleteApi: (row) => deleteInventory(row.inventoryId),
  confirmMessage: (row) => t('inventory.deleteConfirm', { itemNo: row.itemNo }),
  onSuccess: () => load(),
})

const rowActions = computed(() => {
  if (!canManage.value) return []
  return [
    { key: 'edit', label: t('common.edit'), onClick: handleEdit },
    {
      key: 'delete',
      label: t('common.delete'),
      type: 'danger',
      loading: (row) => removeLoading.value === row.inventoryId,
      onClick: confirmRemove,
    },
  ]
})

useServerReload(load)
</script>
