<template>
  <div class="page-container">
    <DataTable
      :title="t('menuManage.list')"
      :data="tree"
      :loading="loading"
      row-key="menuKey"
      :tree-props="{ children: 'children' }"
      default-expand-all
      skeleton
      v-model:visible-columns="visibleColumns"
      :columns="columnOptions"
      :has-filters="hasFilters"
      @reset-columns="resetColumns"
      @reset-search="resetKeyword"
    >
      <template #actions>
        <el-button type="primary" size="small" @click="openCreate({ parentKey: 'ROOT_WORK' })">
          {{ t('menuManage.add') }}
        </el-button>
      </template>

      <template #toolbar>
      <QueryBar
        v-model:keyword="keyword"
        :placeholder="t('menuManage.keyword')"
        @force-search="load"
        @reset="resetKeyword"
      >
        <template #right>
          <span class="count">{{ t('common.total') }} {{ rows.length }}</span>
        </template>
      </QueryBar>

      </template>
            <el-table-column v-if="isColumnVisible('menuName')" :label="t('admin.menuName')" min-width="220">
              <template #default="{ row }">
                <el-icon v-if="iconOf(row.icon)" :size="14"><component :is="iconOf(row.icon)" /></el-icon>
                <span style="margin-left: 6px">{{ row.menuName }}</span>
                <span class="menu-key"> {{ row.menuKey }}</span>
              </template>
            </el-table-column>
            <el-table-column v-if="isColumnVisible('menuType')" :label="t('menuManage.type')" width="100">
              <template #default="{ row }">
                <StatusTag :value="row.menuType" :map="menuTypeMap" :label="menuTypeLabel(row.menuType)" />
              </template>
            </el-table-column>
            <el-table-column v-if="isColumnVisible('zone')" :label="t('admin.zone')" width="100">
              <template #default="{ row }">
                <el-tag size="small" effect="plain">{{ row.zone }}</el-tag>
              </template>
            </el-table-column>
            <el-table-column v-if="isColumnVisible('ownerGroup')" :label="t('admin.ownerGroup')" min-width="150">
              <template #default="{ row }"><span class="text-muted">{{ row.ownerGroup || '-' }}</span></template>
            </el-table-column>
            <el-table-column
              v-if="isColumnVisible('routeName')"
              prop="routeName"
              :label="t('common.route')"
              min-width="130"
            />
            <el-table-column v-if="isColumnVisible('enabled')" :label="t('menuManage.enabled')" width="90">
              <template #default="{ row }">
                <el-switch :model-value="row.enabled !== false" @change="(value) => toggleField(row, 'enabled', value)" />
              </template>
            </el-table-column>
            <el-table-column v-if="isColumnVisible('visible')" :label="t('menuManage.visible')" width="90">
              <template #default="{ row }">
                <el-switch :model-value="row.visible !== false" @change="(value) => toggleField(row, 'visible', value)" />
              </template>
            </el-table-column>
            <el-table-column :label="t('common.actions')" width="230" fixed="right">
              <template #default="{ row }">
                <TableActions :row="row" :actions="rowActions" />
              </template>
            </el-table-column>
    </DataTable>

    <el-dialog v-model="dialogVisible" :title="dialogTitle" width="720px" destroy-on-close>
      <el-form ref="formRef" :model="form" :rules="formRules" label-width="120px" size="small">
        <el-form-item :label="t('admin.menuKey')" prop="menuKey">
          <el-input v-model="form.menuKey" :disabled="isEdit" />
        </el-form-item>
        <el-form-item :label="t('admin.menuName')" prop="menuName">
          <el-input v-model="form.menuName" />
        </el-form-item>
        <el-form-item :label="t('menuManage.parent')" prop="parentKey">
          <el-tree-select
            v-model="form.parentKey"
            :data="treeSelectData"
            node-key="menuKey"
            :props="{ label: 'menuName', children: 'children' }"
            check-strictly
            clearable
            style="width: 100%"
          />
        </el-form-item>
        <el-form-item :label="t('menuManage.type')">
          <el-radio-group v-model="form.menuType">
            <el-radio value="DIR">DIR</el-radio>
            <el-radio value="MENU">MENU</el-radio>
          </el-radio-group>
        </el-form-item>
        <el-form-item :label="t('admin.zone')">
          <el-select v-model="form.zone" style="width: 100%">
            <el-option :label="t('admin.zonePublic')" value="PUBLIC" />
            <el-option :label="t('admin.zoneWork')" value="WORK" />
            <el-option :label="t('admin.zoneOps')" value="OPS" />
          </el-select>
        </el-form-item>
        <el-form-item :label="t('admin.ownerGroup')">
          <el-input v-model="form.ownerGroup" :placeholder="t('admin.ownerGroupPlaceholder')" />
        </el-form-item>
        <el-form-item :label="t('common.route')"><el-input v-model="form.routeName" /></el-form-item>
        <el-form-item :label="t('common.path')"><el-input v-model="form.path" /></el-form-item>
        <el-form-item label="Component"><el-input v-model="form.component" /></el-form-item>
        <el-form-item :label="t('menuManage.icon')"><IconPicker v-model="form.icon" /></el-form-item>
        <el-form-item :label="t('common.sort')">
          <el-input-number v-model="form.sortOrder" :min="0" :max="999" />
        </el-form-item>
        <el-form-item :label="t('menuManage.enabled')">
          <el-switch v-model="form.enabled" :active-value="1" :inactive-value="0" />
        </el-form-item>
        <el-form-item :label="t('menuManage.visible')">
          <el-switch v-model="form.visible" :active-value="1" :inactive-value="0" />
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
defineOptions({ name: 'menu-manage' })

import { computed, onMounted, ref } from 'vue'
import { useI18n } from 'vue-i18n'
import QueryBar from '../components/QueryBar.vue'
import TableActions from '../components/TableActions.vue'
import DataTable from '../components/DataTable.vue'
import StatusTag from '../components/StatusTag.vue'
import IconPicker from '../components/IconPicker.vue'
import { createMenu, updateMenu, deleteMenu, listMenus, reloadPermissions } from '../api/admin'
import { useMenuStore } from '../stores/menu'
import { resolveMenuIcon } from '../utils/menuIcon'
import { MENU_TYPE_TAG_MAP } from '../utils/tagType'
import { useServerReload } from '../utils/useServerReload'
import { useColumnSettings } from '../composables/useColumnSettings'
import { useDict } from '../composables/useDict'
import { useFormDialog } from '../composables/useFormDialog'
import { useConfirmDelete } from '../composables/useConfirmDelete'
import { showError, unwrapList } from '../utils/response'

const { t } = useI18n()
const { labelOf: menuTypeLabel } = useDict('MENU_TYPE')
const menuStore = useMenuStore()

const rows = ref([])
const keyword = ref('')
const loading = ref(false)
const hasFilters = computed(() => Boolean(keyword.value.trim()))
const menuTypeMap = MENU_TYPE_TAG_MAP

const columnOptions = computed(() => [
  { key: 'menuName', label: t('admin.menuName') },
  { key: 'menuType', label: t('menuManage.type') },
  { key: 'zone', label: t('admin.zone') },
  { key: 'ownerGroup', label: t('admin.ownerGroup') },
  { key: 'routeName', label: t('common.route') },
  { key: 'enabled', label: t('menuManage.enabled') },
  { key: 'visible', label: t('menuManage.visible') },
])
const { visible: visibleColumns, isVisible: isColumnVisible, reset: resetColumns } =
  useColumnSettings('menu-manage', columnOptions.value.map((column) => column.key))

function iconOf(name) {
  return resolveMenuIcon(name)
}

function emptyForm(parentKey = null) {
  return {
    menuKey: '',
    menuName: '',
    parentKey,
    menuType: 'MENU',
    zone: 'WORK',
    ownerGroup: '',
    routeName: '',
    path: '',
    component: '',
    icon: '',
    sortOrder: 0,
    enabled: 1,
    visible: 1,
  }
}

const tree = computed(() => {
  const kw = keyword.value.trim().toLowerCase()
  const map = new Map()
  rows.value.forEach((item) => map.set(item.menuKey, { ...item, children: [] }))

  const roots = []
  rows.value.forEach((item) => {
    const node = map.get(item.menuKey)
    const parent = item.parentKey ? map.get(item.parentKey) : null
    if (parent) parent.children.push(node)
    else roots.push(node)
  })

  if (!kw) return roots

  const filter = (list) =>
    list.reduce((acc, node) => {
      const children = filter(node.children)
      const hit =
        node.menuName?.toLowerCase().includes(kw) ||
        node.menuKey?.toLowerCase().includes(kw) ||
        node.routeName?.toLowerCase().includes(kw) ||
        children.length
      if (hit) acc.push({ ...node, children })
      return acc
    }, [])

  return filter(roots)
})

const treeSelectData = computed(() => tree.value)

/** 原始数据判断是否有子节点：搜索过滤后的 children 不可靠 */
function hasChildren(row) {
  return rows.value.some((item) => item.parentKey === row.menuKey)
}

async function load() {
  loading.value = true
  try {
    const response = await listMenus()
    rows.value = unwrapList(response)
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

async function afterChange() {
  await reloadPermissions()
  await menuStore.fetchMenus()
  await load()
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
  createEmpty: () => emptyForm(null),
  toEditForm: (row) => ({
    ...row,
    enabled: row.enabled === false ? 0 : 1,
    visible: row.visible === false ? 0 : 1,
  }),
  // 三个固定根不允许新增；新建菜单必须选父节点，与后端 validateZone 保持一致
  rules: (mode) => ({
    menuKey: [{ required: true, message: t('menuManage.keyRequired'), trigger: 'blur' }],
    menuName: [{ required: true, message: t('menuManage.nameRequired'), trigger: 'blur' }],
    ...(mode === 'create'
      ? { parentKey: [{ required: true, message: t('menuManage.parentRequired'), trigger: 'change' }] }
      : {}),
  }),
  createTitleKey: 'menuManage.add',
  editTitleKey: 'common.edit',
  save: async ({ mode, form: data }) => {
    if (mode === 'create') await createMenu(data)
    else await updateMenu(data.menuKey, data)
  },
  onSuccess: afterChange,
})

const { removeLoading, confirmRemove } = useConfirmDelete({
  deleteApi: (row) => deleteMenu(row.menuKey),
  confirmMessage: (row) => t('menuManage.deleteConfirm', { key: row.menuKey }),
  idField: 'menuKey',
  onSuccess: afterChange,
})

const rowActions = computed(() => [
  {
    key: 'addChild',
    label: t('menuManage.addChild'),
    onClick: (row) => openCreate({ parentKey: row.menuKey }),
  },
  {
    key: 'edit',
    label: t('common.edit'),
    onClick: (row) => openEditDialog(row),
  },
  {
    key: 'delete',
    label: t('common.delete'),
    type: 'danger',
    disabled: hasChildren,
    loading: (row) => removeLoading.value === row.menuKey,
    onClick: confirmRemove,
  },
])

async function toggleField(row, field, value) {
  try {
    await updateMenu(row.menuKey, {
      menuName: row.menuName,
      zone: row.zone,
      ownerGroup: row.ownerGroup,
      parentKey: row.parentKey,
      menuType: row.menuType,
      routeName: row.routeName,
      path: row.path,
      component: row.component,
      icon: row.icon,
      sortOrder: row.sortOrder,
      enabled: row.enabled === false ? 0 : 1,
      visible: row.visible === false ? 0 : 1,
      [field]: value ? 1 : 0,
    })
    await afterChange()
  } catch (error) {
    showError(error, 'common.saveFailed')
  }
}

onMounted(load)
useServerReload(load)
</script>

<style scoped>
.menu-key {
  color: var(--app-text-muted);
  font-size: 11px;
}
</style>