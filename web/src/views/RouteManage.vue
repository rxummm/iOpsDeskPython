<template>
  <DataTable
    :title="t('admin.routeList')"
    :data="filtered"
    v-model:visible-columns="visibleColumns"
    :columns="columnOptions"
    :has-filters="hasFilters"
    @reset-columns="resetColumns"
    @reset-search="resetKeyword"
  >
    <template #actions>
      <span class="count">{{ t('common.total') }} {{ filtered.length }}</span>
      <el-button type="primary" size="small" @click="openCreate()">{{ t('route.create') }}</el-button>
      <el-button size="small" @click="sync">{{ t('route.sync') }}</el-button>
    </template>

    <template #toolbar>
      <QueryBar
        v-model:keyword="keyword"
        placeholder="path / name / menuKey"
        :show-refresh="false"
        @force-search="load"
        @reset="resetKeyword"
      />
    </template>

        <el-table-column v-if="isColumnVisible('path')" prop="path" :label="t('common.path')" min-width="170" show-overflow-tooltip />
        <el-table-column v-if="isColumnVisible('name')" prop="name" :label="t('common.name')" min-width="140" />
        <el-table-column v-if="isColumnVisible('zone')" :label="t('admin.zone')" width="100">
          <template #default="{ row }">
            <el-tag size="small" effect="plain">{{ row.zone }}</el-tag>
          </template>
        </el-table-column>
        <el-table-column
          v-if="isColumnVisible('menuKey')"
          prop="menuKey"
          :label="t('admin.menuKey')"
          min-width="150"
        />
        <el-table-column v-if="isColumnVisible('title')" prop="title" :label="t('route.title')" min-width="130" />
        <el-table-column v-if="isColumnVisible('configured')" :label="t('route.configured')" width="110">
          <template #default="{ row }">
            <el-tag :type="row.configured ? 'success' : 'warning'" size="small">
              {{ row.configured ? t('route.yes') : t('route.no') }}
            </el-tag>
          </template>
        </el-table-column>
        <el-table-column :label="t('common.actions')" width="120" fixed="right">
          <template #default="{ row }">
            <el-button link type="primary" size="small" @click="openEdit(row)">
              {{ t('common.edit') }}
            </el-button>
          </template>
        </el-table-column>
  </DataTable>

  <!-- 弹窗必须放在 DataTable 之外：DataTable 默认插槽的内容会被塞进 el-table 内部（F-03） -->
  <el-dialog v-model="dialogVisible" :title="dialogTitle" width="640px" destroy-on-close>
    <el-form ref="formRef" :model="form" :rules="rules" label-width="120px" size="small">
      <el-form-item label="Menu Key" prop="menuKey">
        <el-input v-model="form.menuKey" :disabled="isEdit" />
      </el-form-item>
      <el-form-item :label="t('admin.menuName')" prop="menuName"><el-input v-model="form.menuName" /></el-form-item>
      <el-form-item :label="t('common.route')"><el-input v-model="form.routeName" /></el-form-item>
      <el-form-item :label="t('common.path')" prop="path"><el-input v-model="form.path" /></el-form-item>
      <el-form-item label="Component"><el-input v-model="form.component" /></el-form-item>
      <el-form-item :label="t('menuManage.parent')">
        <el-select v-model="form.parentKey" clearable style="width: 100%">
          <el-option v-for="menu in menuRows" :key="menu.menuKey" :label="menu.menuName" :value="menu.menuKey" />
        </el-select>
      </el-form-item>
      <el-form-item :label="t('admin.zone')">
        <el-select v-model="form.zone" style="width: 100%">
          <el-option label="PUBLIC" value="PUBLIC" />
          <el-option label="WORK" value="WORK" />
          <el-option label="OPS" value="OPS" />
        </el-select>
      </el-form-item>
      <el-form-item :label="t('admin.ownerGroup')"><el-input v-model="form.ownerGroup" /></el-form-item>
      <el-form-item :label="t('menuManage.icon')"><IconPicker v-model="form.icon" /></el-form-item>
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
</template>

<script setup>
defineOptions({ name: 'route-manage' })

import { computed, onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import { useI18n } from 'vue-i18n'
import { ElMessage } from 'element-plus'
import QueryBar from '../components/QueryBar.vue'
import DataTable from '../components/DataTable.vue'
import IconPicker from '../components/IconPicker.vue'
import { listMenus, createMenu, updateMenu, syncRoutes, reloadPermissions } from '../api/admin'
import { useMenuStore } from '../stores/menu'
import { useColumnSettings } from '../composables/useColumnSettings'
import { useFormDialog } from '../composables/useFormDialog'
import { useServerReload } from '../utils/useServerReload'
import { showError, unwrapList } from '../utils/response'

const { t } = useI18n()
const router = useRouter()
const menuStore = useMenuStore()

const keyword = ref('')
const hasFilters = computed(() => Boolean(keyword.value.trim()))
const menuRows = ref([])

const columnOptions = computed(() => [
  { key: 'path', label: t('common.path') },
  { key: 'name', label: t('common.name') },
  { key: 'zone', label: t('admin.zone') },
  { key: 'menuKey', label: t('admin.menuKey') },
  { key: 'title', label: t('route.title') },
  { key: 'configured', label: t('route.configured') },
])
const { visible: visibleColumns, isVisible: isColumnVisible, reset: resetColumns } =
  useColumnSettings('route-manage', columnOptions.value.map((column) => column.key))

const routes = computed(() =>
  router
    .getRoutes()
    .filter((route) => route.name && route.name !== 'not-found' && route.name !== 'login')
    .map((route) => ({
      path: route.path,
      name: String(route.name),
      // 分区直接取路由的 zone；没有声明时 PUBLIC 路由归 PUBLIC，其余按 WORK 处理
      zone: route.meta?.zone || (route.meta?.accessLevel === 'PUBLIC' ? 'PUBLIC' : 'WORK'),
      ownerGroup: '',
      menuKey: route.meta?.menuKey || String(route.name).toUpperCase(),
      title: route.meta?.title || '',
      localeKey: route.meta?.localeKey,
      icon: route.meta?.icon,
      cached: Boolean(route.meta?.cached),
      component: route.components?.default?.name || String(route.name),
    })),
)

const menuMap = computed(() => new Map(menuRows.value.map((menu) => [menu.menuKey, menu])))

const tableRows = computed(() =>
  routes.value.map((route) => ({ ...route, configured: menuMap.value.has(route.menuKey) })),
)

const filtered = computed(() => {
  const kw = keyword.value.trim().toLowerCase()
  if (!kw) return tableRows.value
  return tableRows.value.filter((row) =>
    [row.path, row.name, row.menuKey, row.title].some((value) =>
      String(value).toLowerCase().includes(kw),
    ),
  )
})

async function load() {
  try {
    const response = await listMenus()
    menuRows.value = unwrapList(response)
  } catch (error) {
    showError(error, 'common.loadFailed')
  }
}

function resetKeyword() {
  keyword.value = ''
  return load()
}

const {
  visible: dialogVisible,
  saving,
  isEdit,
  title: dialogTitle,
  formRef,
  form,
  rules,
  openCreate,
  openEdit,
  submit: submitForm,
} = useFormDialog({
  createEmpty: () => ({
    menuKey: '',
    menuName: '',
    routeName: '',
    path: '',
    component: '',
    parentKey: null,
    zone: 'WORK',
    ownerGroup: '',
    icon: '',
    enabled: 1,
    visible: 1,
    menuType: 'MENU',
    sortOrder: 50,
  }),
  toEditForm: (row) => {
    const existing = menuMap.value.get(row.menuKey)
    return {
      menuKey: row.menuKey,
      menuName: existing?.menuName || row.title || row.name,
      routeName: existing?.routeName || row.name,
      path: existing?.path || row.path,
      component: existing?.component || row.component,
      parentKey: existing?.parentKey || null,
      zone: existing?.zone || row.zone,
      ownerGroup: existing?.ownerGroup || '',
      icon: existing?.icon || row.icon || '',
      enabled: existing?.enabled === false ? 0 : 1,
      visible: existing?.visible === false ? 0 : 1,
      menuType: existing?.menuType || 'MENU',
      sortOrder: existing?.sortOrder ?? 50,
    }
  },
  editTitleKey: 'route.editConfig',
  createTitleKey: 'route.create',
  rules: () => ({
    menuKey: [{ required: true, message: t('route.keyRequired'), trigger: 'blur' }],
    menuName: [{ required: true, message: t('menuManage.nameRequired'), trigger: 'blur' }],
    path: [{ required: true, message: t('route.pathRequired'), trigger: 'blur' }],
  }),
  save: async ({ mode: formMode, form: data }) => {
    // 以弹窗模式判断新增/编辑：不能靠 menuKey 是否已存在，否则手填一个已存在的 key 会静默变成覆盖
    if (formMode === 'edit') await updateMenu(data.menuKey, data)
    else await createMenu(data)
  },
  onSuccess: async () => {
    await reloadPermissions()
    await menuStore.fetchMenus()
    await load()
  },
})

async function sync() {
  try {
    const missing = tableRows.value
      .filter((row) => !row.configured)
      .map((row) => ({
        menuKey: row.menuKey,
        menuName: row.title || row.name,
        routeName: row.name,
        path: row.path,
        component: row.component,
        zone: row.zone,
        ownerGroup: '',
        parentKey: row.zone === 'PUBLIC' ? 'ROOT_PUBLIC'
          : row.zone === 'OPS' ? 'ROOT_OPS' : 'ROOT_WORK',
      }))

    if (!missing.length) {
      ElMessage.info(t('route.allConfigured'))
      return
    }

    const response = await syncRoutes(missing)
    ElMessage.success(`${t('route.synced')}: ${response?.data || 0}`)
    await reloadPermissions()
    await menuStore.fetchMenus()
    await load()
  } catch (error) {
    showError(error, 'route.syncFailed')
  }
}

onMounted(load)
useServerReload(load)
</script>