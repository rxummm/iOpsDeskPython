<template>
  <div class="page-container">
    <DataTable
      :title="t('pages.location')"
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
      </template>

      <template #toolbar>
      <QueryBar
        v-model:keyword="params.warehouse"
        :placeholder="t('location.warehouse')"
        @force-search="search"
        @reset="resetSearch"
      >
        <template #right>
          <span class="count">{{ t('common.total') }} {{ total }}</span>
        </template>
      </QueryBar>

      </template>

          <el-table-column v-if="isColumnVisible('locationId')" prop="locationId" label="ID" width="80" />
          <el-table-column
            v-if="isColumnVisible('warehouse')"
            prop="warehouse"
            :label="t('location.warehouse')"
            min-width="170"
          />
          <el-table-column
            v-if="isColumnVisible('locationCode')"
            prop="locationCode"
            :label="t('location.locationCode')"
            width="130"
          />
          <el-table-column
            v-if="isColumnVisible('locationName')"
            prop="locationName"
            :label="t('location.locationName')"
            min-width="140"
          />
          <el-table-column
            v-if="isColumnVisible('capacity')"
            prop="capacity"
            :label="t('location.capacity')"
            width="100"
          />
          <el-table-column
            v-if="isColumnVisible('usedQty')"
            prop="usedQty"
            :label="t('location.usedQty')"
            width="100"
          />
          <el-table-column v-if="isColumnVisible('status')" :label="t('common.status')" width="110">
            <template #default="{ row }">
              <StatusTag :value="row.status" :map="commonStatusMap" />
            </template>
          </el-table-column>
          <el-table-column :label="t('common.actions')" width="140" fixed="right">
            <template #default="{ row }">
              <TableActions :row="row" :actions="rowActions" />
            </template>
          </el-table-column>
    </DataTable>

    <el-dialog v-model="dialogVisible" :title="dialogTitle" width="520px" destroy-on-close>
      <el-form ref="formRef" :model="form" :rules="formRules" label-width="90px">
        <el-form-item :label="t('location.warehouse')" prop="warehouse">
          <el-input v-model="form.warehouse" />
        </el-form-item>
        <el-form-item :label="t('location.locationCode')" prop="locationCode">
          <el-input v-model="form.locationCode" />
        </el-form-item>
        <el-form-item :label="t('location.locationName')">
          <el-input v-model="form.locationName" />
        </el-form-item>
        <el-form-item :label="t('location.capacity')">
          <el-input-number v-model="form.capacity" :min="0" :precision="2" />
        </el-form-item>
        <el-form-item :label="t('location.usedQty')">
          <el-input-number v-model="form.usedQty" :min="0" :precision="2" />
        </el-form-item>
        <el-form-item :label="t('common.status')">
          <DictSelect v-model="form.status" dict="LOCATION_STATUS" :clearable="false" style="width: 100%" />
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
defineOptions({ name: 'location' })

import { computed } from 'vue'
import { useI18n } from 'vue-i18n'
import QueryBar from '../components/QueryBar.vue'
import DictSelect from '../components/DictSelect.vue'
import TableActions from '../components/TableActions.vue'
import DataTable from '../components/DataTable.vue'
import StatusTag from '../components/StatusTag.vue'
import { getLocations, getLocation, createLocation, updateLocation, deleteLocation } from '../api/inventory'
import { useServerReload } from '../utils/useServerReload'
import { COMMON_STATUS_TAG_MAP as commonStatusMap } from '../utils/tagType'
import { useColumnSettings } from '../composables/useColumnSettings'
import { useTablePage } from '../composables/useTablePage'
import { useFormDialog } from '../composables/useFormDialog'
import { useConfirmDelete } from '../composables/useConfirmDelete'

const { t } = useI18n()

const columnOptions = computed(() => [
  { key: 'locationId', label: 'ID' },
  { key: 'warehouse', label: t('location.warehouse') },
  { key: 'locationCode', label: t('location.locationCode') },
  { key: 'locationName', label: t('location.locationName') },
  { key: 'capacity', label: t('location.capacity') },
  { key: 'usedQty', label: t('location.usedQty') },
  { key: 'status', label: t('common.status') },
])
const { visible: visibleColumns, isVisible: isColumnVisible, reset: resetColumns } =
  useColumnSettings('location', columnOptions.value.map((column) => column.key))

const {
  rows, total, loading, params, page, size, hasFilters,
  load, search, resetSearch, onPageChange, onSizeChange,
} = useTablePage({
  fetchApi: (query) => getLocations(query),
  defaultParams: () => ({ warehouse: '' }),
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
    locationId: null,
    warehouse: '',
    locationCode: '',
    locationName: '',
    capacity: 0,
    usedQty: 0,
    status: 'ENABLED',
    version: undefined,
  }),
  rules: (mode) => ({
    warehouse: [{ required: true, message: t('common.pleaseInput'), trigger: 'blur' }],
    locationCode: [{ required: true, message: t('common.pleaseInput'), trigger: 'blur' }],
    version: [
      { required: mode === 'edit', type: 'number', message: t('common.pleaseInput'), trigger: 'change' },
    ],
  }),
  createTitleKey: 'location.createTitle',
  editTitleKey: 'location.editTitle',
  save: async ({ mode, form: data }) => {
    const payload = {
      warehouse: data.warehouse,
      locationCode: data.locationCode,
      locationName: data.locationName,
      capacity: data.capacity,
      usedQty: data.usedQty,
      status: data.status,
    }
    if (mode === 'create') await createLocation(payload)
    else await updateLocation(data.locationId, { ...payload, version: data.version })
  },
  onSuccess: () => load(),
})

async function handleEdit(row) {
  let detail = row
  try {
    const response = await getLocation(row.locationId)
    if (response?.data) detail = response.data
  } catch (_) {
    // 退回到表格行数据
  }
  await openEditDialog(detail)
}

const { removeLoading, confirmRemove } = useConfirmDelete({
  deleteApi: (row) => deleteLocation(row.locationId),
  confirmMessage: (row) => t('location.deleteConfirm', { code: row.locationCode }),
  onSuccess: () => load(),
})

const rowActions = computed(() => [
  { key: 'edit', label: t('common.edit'), onClick: handleEdit },
  {
    key: 'delete',
    label: t('common.delete'),
    type: 'danger',
    loading: (row) => removeLoading.value === row.locationId,
    onClick: confirmRemove,
  },
])

useServerReload(load)
</script>
