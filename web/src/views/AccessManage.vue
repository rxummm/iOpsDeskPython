<template>
  <div class="page-container">
    <!-- 每台 LPAR 一套独立的菜单/授权/申请数据，这里只展示当前 LPAR 的 -->
    <div class="access-scope">
      {{ t('access.currentServer') }}
      <el-tag size="small" effect="plain">{{ serverStore.current }}</el-tag>
      <span class="access-scope-hint">{{ t('access.currentServerHint') }}</span>
    </div>
    <el-tabs v-model="activeTab" type="card" class="access-tabs" @tab-change="onTabChange">
      <el-tab-pane :label="t('access.menuTree')" name="tree">
        <div class="card">
          <el-tree
            :data="menuTree"
            node-key="menuKey"
            default-expand-all
            :props="{ label: 'menuName', children: 'children' }"
          >
            <template #default="{ data }">
              <span class="tree-node">
                <el-icon v-if="iconOf(data.icon)" :size="14"><component :is="iconOf(data.icon)" /></el-icon>
                <span style="margin-left: 6px">{{ data.menuName }}</span>
                <el-tag size="small" effect="plain" class="zone-tag" :type="zoneType(data.zone)">
                  {{ zoneLabel(data.zone) }}
                </el-tag>
                <el-tag v-if="data.canAccess === false || data.level === 1" type="danger" size="small" class="level-tag">
                  {{ t('access.levelView') }}
                </el-tag>
              </span>
            </template>
          </el-tree>
        </div>
      </el-tab-pane>

      <el-tab-pane :label="t('access.catalog')" name="catalog">
        <div class="card">
          <el-input v-model="catalogKeyword" :placeholder="t('access.searchMenu')" clearable style="width: 240px; margin-bottom: 12px" />
          <el-table :data="filteredCatalog" style="width: 100%">
            <el-table-column prop="menuKey" :label="t('access.menuKey')" width="160" />
            <el-table-column prop="menuName" :label="t('access.menuName')" min-width="160" />
            <el-table-column prop="zone" :label="t('access.zone')" width="80">
              <template #default="{ row }">
                <el-tag size="small" effect="plain" :type="zoneType(row.zone)">{{ zoneLabel(row.zone) }}</el-tag>
              </template>
            </el-table-column>
            <el-table-column prop="ownerGroup" :label="t('access.ownerGroup')" width="120" />
            <el-table-column :label="t('common.actions')" width="120">
              <template #default="{ row }">
                <el-button size="small" type="primary" @click="openApply(row)">{{ t('access.apply') }}</el-button>
              </template>
            </el-table-column>
          </el-table>
        </div>
      </el-tab-pane>

      <el-tab-pane :label="t('access.myRequests')" name="mine">
        <div class="card">
          <el-radio-group v-model="mineStatus" style="margin-bottom: 12px" @change="onMineStatusChange">
            <el-radio-button label="">{{ t('access.all') }}</el-radio-button>
            <el-radio-button label="PENDING">{{ t('access.status.PENDING') }}</el-radio-button>
            <el-radio-button label="APPROVED">{{ t('access.status.APPROVED') }}</el-radio-button>
            <el-radio-button label="REJECTED">{{ t('access.status.REJECTED') }}</el-radio-button>
          </el-radio-group>
          <el-table :data="myRequests" style="width: 100%">
            <el-table-column prop="id" label="ID" width="70" />
            <el-table-column prop="menuKey" :label="t('access.menuKey')" width="160" />
            <el-table-column prop="status" :label="t('common.status')" width="100">
              <template #default="{ row }">
                <el-tag size="small" :type="statusType(row.status)">{{ row.status }}</el-tag>
              </template>
            </el-table-column>
            <el-table-column prop="reason" :label="t('access.reason')" min-width="200" />
            <el-table-column :label="t('orders.createTime')" width="180">
              <template #default="{ row }"><TimeText :value="row.createTime" /></template>
            </el-table-column>
            <el-table-column :label="t('access.decideTime')" width="180">
              <template #default="{ row }"><TimeText :value="row.decideTime" /></template>
            </el-table-column>
            <el-table-column :label="t('common.actions')" width="100">
              <template #default="{ row }">
                <el-button v-if="row.status === 'PENDING'" size="small" type="danger" @click="cancel(row.id)">
                  {{ t('access.cancel') }}
                </el-button>
              </template>
            </el-table-column>
          </el-table>
          <AppPagination
            v-model:current="minePage"
            v-model:size="mineSize"
            :total="mineTotal"
            @change="loadMine"
            @size-change="loadMine"
          />
        </div>
      </el-tab-pane>

      <el-tab-pane :label="t('access.inbox')" name="inbox">
        <div class="card">
          <el-table :data="inboxRequests" style="width: 100%">
            <el-table-column prop="id" label="ID" width="70" />
            <el-table-column prop="username" :label="t('access.username')" width="120" />
            <el-table-column prop="menuKey" :label="t('access.menuKey')" width="160" />
            <el-table-column prop="reason" :label="t('access.reason')" min-width="200" />
            <el-table-column :label="t('orders.createTime')" width="180">
              <template #default="{ row }"><TimeText :value="row.createTime" /></template>
            </el-table-column>
            <el-table-column prop="scope" :label="t('access.scopeType')" width="100">
              <template #default="{ row }">
                <el-tag size="small" :type="row.scope === 'PRIMARY' ? 'primary' : 'warning'">{{ row.scope }}</el-tag>
              </template>
            </el-table-column>
            <el-table-column :label="t('access.hint')" min-width="160">
              <template #default="{ row }">
                <el-tag v-if="row.banned" type="danger" size="small">{{ t('access.bannedHint') }}</el-tag>
                <span v-else-if="row.level === 1">{{ t('access.levelHint') }}</span>
                <span v-else>{{ t('access.noHint') }}</span>
              </template>
            </el-table-column>
            <el-table-column :label="t('common.actions')" width="200">
              <template #default="{ row }">
                <el-button size="small" type="success" @click="openApprove(row)">{{ t('access.approve') }}</el-button>
                <el-button size="small" type="danger" @click="openReject(row)">{{ t('access.reject') }}</el-button>
              </template>
            </el-table-column>
          </el-table>
          <AppPagination
            v-model:current="inboxPage"
            v-model:size="inboxSize"
            :total="inboxTotal"
            @change="loadInbox"
            @size-change="loadInbox"
          />
        </div>
      </el-tab-pane>

      <el-tab-pane v-if="canManage" :label="t('access.grants')" name="grants">
        <div class="card">
          <el-form :inline="true" :model="grantQuery" style="margin-bottom: 12px">
            <el-form-item :label="t('access.subjectType')">
              <el-select v-model="grantQuery.subjectType" clearable :placeholder="t('access.all')" style="width: 140px">
                <el-option v-for="type in ['USER', 'GROUP', 'EVERYONE']" :key="type" :label="type" :value="type" />
              </el-select>
            </el-form-item>
            <el-form-item :label="t('access.subject')"><el-input v-model="grantQuery.subjectId" :placeholder="t('access.username')" /></el-form-item>
            <el-form-item :label="t('access.menuKey')"><el-input v-model="grantQuery.menuKey" :placeholder="t('access.menuKey')" /></el-form-item>
            <el-form-item><el-button type="primary" @click="loadGrants">{{ t('access.query') }}</el-button></el-form-item>
            <el-form-item><el-button type="success" @click="openGrantDialog">{{ t('access.grantDialogTitle') }}</el-button></el-form-item>
          </el-form>
          <el-table :data="grants" style="width: 100%">
            <el-table-column prop="id" label="ID" width="70" />
            <el-table-column prop="subjectType" :label="t('access.subjectType')" width="110" />
            <el-table-column prop="subjectId" :label="t('access.subject')" width="130" />
            <el-table-column prop="menuKey" :label="t('access.menuKey')" width="160" />
            <el-table-column prop="cap" :label="t('access.cap')" width="90" />
            <el-table-column prop="source" :label="t('access.source')" width="100" />
            <el-table-column :label="t('common.status')" width="110">
              <template #default="{ row }">
                <el-tag size="small" :type="row.expired ? 'warning' : statusType(row.status)">
                  {{ row.expired ? t('access.expired') : row.status }}
                </el-tag>
              </template>
            </el-table-column>
            <el-table-column :label="t('access.expireAt')" width="180">
              <template #default="{ row }"><TimeText :value="row.expireAt" /></template>
            </el-table-column>
            <el-table-column :label="t('common.actions')" width="100">
              <template #default="{ row }">
                <el-button v-if="row.status === 'ACTIVE'" size="small" type="danger" @click="revokeGrant(row.id)">
                  {{ t('access.revoke') }}
                </el-button>
              </template>
            </el-table-column>
          </el-table>
        </div>
      </el-tab-pane>

      <el-tab-pane v-if="canManage" :label="t('access.approvers')" name="approvers">
        <div class="card">
          <el-button type="primary" style="margin-bottom: 12px" @click="openApproverDialog">{{ t('access.approverDialogTitle') }}</el-button>
          <el-table :data="approvers" style="width: 100%">
            <el-table-column prop="id" label="ID" width="70" />
            <el-table-column prop="scopeType" :label="t('access.scopeType')" width="100" />
            <el-table-column prop="scopeId" :label="t('access.scopeId')" width="140" />
            <el-table-column prop="username" :label="t('access.username')" width="140" />
            <el-table-column prop="remark" :label="t('access.remark')" min-width="180" />
            <el-table-column :label="t('common.actions')" width="100">
              <template #default="{ row }">
                <el-button size="small" type="danger" @click="removeApprover(row.id)">{{ t('access.remove') }}</el-button>
              </template>
            </el-table-column>
          </el-table>
        </div>
      </el-tab-pane>
    </el-tabs>

    <!-- 批量授权弹窗 -->
    <el-dialog v-model="grantDialogVisible" :title="t('access.grantDialogTitle')" width="520px">
      <el-form :model="grantForm" label-width="100px">
        <el-form-item :label="t('access.subjectType')">
          <el-select v-model="grantForm.subjectType" style="width: 100%">
            <el-option v-for="type in ['USER', 'GROUP', 'EVERYONE']" :key="type" :label="type" :value="type" />
          </el-select>
        </el-form-item>
        <el-form-item :label="t('access.subjectIds')">
          <el-input v-model="grantForm.subjectIds" :placeholder="t('access.subjectIds')" :disabled="grantForm.subjectType === 'EVERYONE'" />
        </el-form-item>
        <el-form-item :label="t('access.menuKeys')">
          <el-input v-model="grantForm.menuKeys" :placeholder="t('access.menuKeys')" />
          <div class="form-hint">{{ t('access.menuKeysHint') }}</div>
        </el-form-item>
        <el-form-item :label="t('access.cap')">
          <el-select v-model="grantForm.cap" style="width: 100%">
            <el-option v-for="option in capOptions" :key="option.value" :label="option.label" :value="option.value" />
          </el-select>
        </el-form-item>
        <el-form-item :label="t('access.reason')"><el-input v-model="grantForm.reason" /></el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="grantDialogVisible = false">{{ t('common.cancel') }}</el-button>
        <el-button type="primary" @click="submitGrant">{{ t('common.save') }}</el-button>
      </template>
    </el-dialog>

    <!-- 审批人弹窗 -->
    <el-dialog v-model="approverDialogVisible" :title="t('access.approverDialogTitle')" width="460px">
      <el-form :model="approverForm" label-width="90px">
        <el-form-item :label="t('access.scopeType')">
          <el-select v-model="approverForm.scopeType" style="width: 100%">
            <el-option v-for="type in ['GROUP', 'ZONE', 'ALL']" :key="type" :label="type" :value="type" />
          </el-select>
        </el-form-item>
        <el-form-item :label="t('access.scopeId')"><el-input v-model="approverForm.scopeId" :placeholder="t('access.scopeId')" /></el-form-item>
        <el-form-item :label="t('access.username')"><el-input v-model="approverForm.username" /></el-form-item>
        <el-form-item :label="t('access.remark')"><el-input v-model="approverForm.remark" /></el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="approverDialogVisible = false">{{ t('common.cancel') }}</el-button>
        <el-button type="primary" @click="submitApprover">{{ t('common.save') }}</el-button>
      </template>
    </el-dialog>

    <!-- 申请表单弹窗 -->
    <el-dialog v-model="applyDialogVisible" :title="t('access.applyTitle')" width="500px">
      <el-form :model="applyForm" label-width="90px">
        <el-form-item :label="t('access.menuKey')">
          <el-input v-model="applyForm.menuKey" disabled />
        </el-form-item>
        <el-form-item :label="t('access.reason')" required>
          <el-input v-model="applyForm.reason" type="textarea" :rows="3" :placeholder="t('access.reasonPlaceholder')" />
        </el-form-item>
        <el-form-item :label="t('access.expireDays')">
          <el-input-number v-model="applyForm.expireDays" :min="1" :max="365" />
        </el-form-item>
      </el-form>
      <template #footer>
        <el-button @click="applyDialogVisible = false">{{ t('common.cancel') }}</el-button>
        <el-button type="primary" :loading="submitting" @click="submitApply">{{ t('access.submit') }}</el-button>
      </template>
    </el-dialog>

    <!-- 批准弹窗 -->
    <el-dialog v-model="approveDialogVisible" :title="t('access.approveTitle')" width="400px">
      <el-input v-model="approveNote" type="textarea" :placeholder="t('access.approveNote')" />
      <template #footer>
        <el-button @click="approveDialogVisible = false">{{ t('common.cancel') }}</el-button>
        <el-button type="primary" @click="doApprove">{{ t('access.approve') }}</el-button>
      </template>
    </el-dialog>

    <!-- 拒绝弹窗 -->
    <el-dialog v-model="rejectDialogVisible" :title="t('access.rejectTitle')" width="400px">
      <el-input v-model="rejectNote" type="textarea" :placeholder="t('access.rejectNote')" />
      <template #footer>
        <el-button @click="rejectDialogVisible = false">{{ t('common.cancel') }}</el-button>
        <el-button type="danger" @click="doReject">{{ t('access.reject') }}</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup>
// keep-alive 的 include 用的是路由 name，组件不声明同名会匹配不上导致页面不被缓存（F-02）
defineOptions({ name: 'access-manage' })

import { computed, onMounted, ref, watch } from 'vue'
import { useRoute } from 'vue-router'
import { useI18n } from 'vue-i18n'
import { ElMessage, ElMessageBox } from 'element-plus'
import AppPagination from '../components/AppPagination.vue'
import TimeText from '../components/TimeText.vue'
import { resolveMenuIcon } from '../utils/menuIcon'
import { useMenuStore } from '../stores/menu'
import { useServerStore } from '../stores/server'
import { useServerReload } from '../utils/useServerReload'
import { showError, unwrap, unwrapList } from '../utils/response'
import {
  getAccessMenus,
  getAccessCatalog,
  submitAccessRequest,
  getMyAccessRequests,
  cancelAccessRequest,
  getAccessInbox,
  approveAccessRequest,
  rejectAccessRequest,
  listAccessGrants,
  batchAccessGrants,
  revokeAccessGrant,
  listAccessApprovers,
  addAccessApprover,
  removeAccessApprover,
} from '../api/access'

const { t, te } = useI18n()
const route = useRoute()
const menuStore = useMenuStore()
const serverStore = useServerStore()

const activeTab = ref('tree')
const menuTree = ref([])
const catalog = ref([])
const catalogKeyword = ref('')
const myRequests = ref([])
const mineStatus = ref('')
const minePage = ref(1)
const mineSize = ref(20)
const mineTotal = ref(0)
const inboxRequests = ref([])
const inboxPage = ref(1)
const inboxSize = ref(20)
const inboxTotal = ref(0)

// 管理 Tab 只对 SYSTEM level=2 的用户可见；按 Tab 懒加载，普通用户不发管理请求
const canManage = computed(() =>
  menuStore.superAdmin || menuStore.flatMenus.some((m) => m.menuKey === 'SYSTEM' && m.level === 2),
)
const loadedTabs = ref(new Set(['tree']))

// 授权管理 / 审批人
const grantQuery = ref({ subjectType: '', subjectId: '', menuKey: '' })
const grants = ref([])
const approvers = ref([])
const grantDialogVisible = ref(false)
const approverDialogVisible = ref(false)
const grantForm = ref({ subjectType: 'USER', subjectIds: '', menuKeys: '', cap: 'USE', reason: '' })
const approverForm = ref({ scopeType: 'GROUP', scopeId: '', username: '', remark: '' })

// 申请弹窗
const applyDialogVisible = ref(false)
const applyForm = ref({ menuKey: '', reason: '', expireDays: 30 })
const submitting = ref(false)

// 批准/拒绝
const approveDialogVisible = ref(false)
const rejectDialogVisible = ref(false)
const currentRequest = ref(null)
const approveNote = ref('')
const rejectNote = ref('')

const capOptions = computed(() => {
  const allowed = grantForm.value.subjectType === 'GROUP'
    ? ['USE', 'VIEW']
    : grantForm.value.subjectType === 'EVERYONE' ? ['VIEW'] : ['USE', 'VIEW', 'NONE']
  return allowed.map((value) => ({ value, label: `${value} - ${t(`access.capLabel.${value}`)}` }))
})

watch(() => grantForm.value.subjectType, (type) => {
  const allowed = capOptions.value.map((option) => option.value)
  if (!allowed.includes(grantForm.value.cap)) grantForm.value.cap = allowed[0]
})

const filteredCatalog = computed(() => {
  const kw = catalogKeyword.value.trim().toLowerCase()
  if (!kw) return catalog.value
  return catalog.value.filter(
    (m) => m.menuName?.toLowerCase().includes(kw) || m.menuKey?.toLowerCase().includes(kw),
  )
})

function iconOf(name) {
  return resolveMenuIcon(name)
}

function zoneType(zone) {
  if (zone === 'PUBLIC') return 'success'
  if (zone === 'WORK') return 'primary'
  if (zone === 'OPS') return 'danger'
  return ''
}

function zoneLabel(zone) {
  const key = `access.zoneType.${zone}`
  return te(key) ? t(key) : zone
}

function statusType(status) {
  if (status === 'APPROVED' || status === 'ACTIVE') return 'success'
  if (status === 'REJECTED') return 'danger'
  if (status === 'PENDING') return 'warning'
  return 'info'
}

async function loadMenus() {
  try {
    const res = await getAccessMenus()
    menuTree.value = unwrapList(res)
  } catch (e) {
    showError(e, 'access.loadMenusFailed')
  }
}

async function loadCatalog() {
  try {
    const res = await getAccessCatalog()
    catalog.value = unwrapList(res)
  } catch (e) {
    showError(e, 'access.loadCatalogFailed')
  }
}

async function loadMine() {
  try {
    const res = await getMyAccessRequests(mineStatus.value || undefined, minePage.value, mineSize.value)
    const page = unwrap(res) || {}
    myRequests.value = Array.isArray(page.records) ? page.records : []
    mineTotal.value = Number(page.total) || 0
  } catch (e) {
    showError(e, 'access.loadMineFailed')
  }
}

function onMineStatusChange() {
  minePage.value = 1
  loadMine()
}

async function loadInbox() {
  try {
    const res = await getAccessInbox(inboxPage.value, inboxSize.value)
    const page = unwrap(res) || {}
    inboxRequests.value = Array.isArray(page.records) ? page.records : []
    inboxTotal.value = Number(page.total) || 0
  } catch (e) {
    showError(e, 'access.loadInboxFailed')
  }
}

function openApply(row) {
  applyForm.value = { menuKey: row.menuKey, reason: '', expireDays: 30 }
  applyDialogVisible.value = true
}

async function submitApply() {
  if (!applyForm.value.reason || applyForm.value.reason.trim().length < 10) {
    ElMessage.warning(t('access.applyReasonRequired'))
    return
  }
  submitting.value = true
  try {
    await submitAccessRequest({
      menuKey: applyForm.value.menuKey,
      reason: applyForm.value.reason,
      expireDays: applyForm.value.expireDays,
    })
    ElMessage.success(t('access.submitSuccess'))
    applyDialogVisible.value = false
    await loadMine()
  } catch (e) {
    showError(e, 'access.submitFailed')
  } finally {
    submitting.value = false
  }
}

async function cancel(id) {
  try {
    await cancelAccessRequest(id)
    ElMessage.success(t('access.cancelSuccess'))
    await loadMine()
  } catch (e) {
    showError(e, 'access.cancelFailed')
  }
}

function openApprove(row) {
  currentRequest.value = row
  approveNote.value = ''
  approveDialogVisible.value = true
}

async function doApprove() {
  try {
    await approveAccessRequest(currentRequest.value.id, approveNote.value)
    ElMessage.success(t('access.approveSuccess'))
    approveDialogVisible.value = false
    await loadInbox()
  } catch (e) {
    showError(e, 'access.approveFailed')
  }
}

function openReject(row) {
  currentRequest.value = row
  rejectNote.value = ''
  rejectDialogVisible.value = true
}

async function doReject() {
  if (!rejectNote.value.trim()) {
    ElMessage.warning(t('access.rejectReasonRequired'))
    return
  }
  try {
    await rejectAccessRequest(currentRequest.value.id, rejectNote.value)
    ElMessage.success(t('access.rejectSuccess'))
    rejectDialogVisible.value = false
    await loadInbox()
  } catch (e) {
    showError(e, 'access.rejectFailed')
  }
}

async function loadGrants() {
  try {
    const q = grantQuery.value
    const params = {}
    if (q.subjectType) params.subjectType = q.subjectType
    if (q.subjectId) params.subjectId = q.subjectId
    if (q.menuKey) params.menuKey = q.menuKey
    const res = await listAccessGrants(params)
    const now = Date.now()
    grants.value = unwrapList(res).map((row) => ({
      ...row,
      expired: Boolean(row.expireAt) && new Date(row.expireAt).getTime() <= now,
    }))
  } catch (e) {
    if (e.code !== 2003 && e.response?.status !== 403) {
      showError(e, 'access.loadGrantsFailed')
    }
  }
}

async function loadApprovers() {
  try {
    const res = await listAccessApprovers()
    approvers.value = unwrapList(res)
  } catch (e) {
    if (e.code !== 2003 && e.response?.status !== 403) {
      showError(e, 'access.loadApproversFailed')
    }
  }
}

function onTabChange(name) {
  if (loadedTabs.value.has(name)) return
  loadedTabs.value.add(name)
  if (name === 'catalog') loadCatalog()
  else if (name === 'mine') loadMine()
  else if (name === 'inbox') loadInbox()
  else if (name === 'grants') loadGrants()
  else if (name === 'approvers') loadApprovers()
}

function openGrantDialog() {
  grantForm.value = { subjectType: 'USER', subjectIds: '', menuKeys: '', cap: 'USE', reason: '' }
  grantDialogVisible.value = true
}

function splitList(value) {
  return (value || '').split(/[,，\s]+/).map((v) => v.trim()).filter(Boolean)
}

async function submitGrant() {
  const f = grantForm.value
  const subjectIds = f.subjectType === 'EVERYONE' ? ['*'] : splitList(f.subjectIds)
  const menuKeys = splitList(f.menuKeys)
  if (!subjectIds.length || !menuKeys.length) {
    ElMessage.warning(t('common.pleaseInput'))
    return
  }
  // 目录节点没有"使用/可见"语义，前端先拦一道，避免把无效授权写进库（后端仍有同样校验）。
  const dirKeys = new Set(
    menuStore.flatMenus.filter((m) => m.menuType === 'DIR').map((m) => String(m.menuKey).toUpperCase()),
  )
  const invalid = menuKeys.filter((key) => dirKeys.has(key.toUpperCase()))
  if (invalid.length) {
    ElMessage.warning(`${t('access.dirNotGrantable')}: ${invalid.join(', ')}`)
    return
  }
  try {
    await batchAccessGrants({
      subjectType: f.subjectType,
      subjectIds,
      menuKeys,
      cap: f.cap,
      reason: f.reason,
    })
    ElMessage.success(t('common.saveSuccess'))
    grantDialogVisible.value = false
    await loadGrants()
    await loadMenus()
  } catch (e) {
    showError(e, 'access.submitFailed')
  }
}

async function revokeGrant(id) {
  // 撤销立即生效且不可一键恢复，先做二次确认（误点成本高于一次点击）
  try {
    await ElMessageBox.confirm(t('access.revokeConfirm'), t('access.revoke'), {
      type: 'warning',
      confirmButtonText: t('common.confirm'),
      cancelButtonText: t('common.cancel'),
    })
  } catch {
    return
  }
  try {
    await revokeAccessGrant(id)
    ElMessage.success(t('access.revokeSuccess'))
    await loadGrants()
    await loadMenus()
  } catch (e) {
    showError(e, 'access.revokeFailed')
  }
}

function openApproverDialog() {
  approverForm.value = { scopeType: 'GROUP', scopeId: '', username: '', remark: '' }
  approverDialogVisible.value = true
}

async function submitApprover() {
  const f = approverForm.value
  if (!f.scopeId || !f.username) {
    ElMessage.warning(t('common.pleaseInput'))
    return
  }
  try {
    await addAccessApprover(f)
    ElMessage.success(t('access.addSuccess'))
    approverDialogVisible.value = false
    await loadApprovers()
  } catch (e) {
    showError(e, 'access.addFailed')
  }
}

async function removeApprover(id) {
  try {
    await removeAccessApprover(id)
    ElMessage.success(t('access.removeSuccess'))
    await loadApprovers()
  } catch (e) {
    showError(e, 'access.removeFailed')
  }
}

function openPrefilledApply() {
  const menuKey = String(route.query.menuKey || '').trim().toUpperCase()
  if (menuKey) openApply({ menuKey })
}

onMounted(async () => {
  await loadMenus()
  // N-13：通知携带 ?tab=inbox / ?tab=mine，登录后直达对应页签
  const requestedTab = String(route.query.tab || '').trim()
  if (['catalog', 'mine', 'inbox', 'grants', 'approvers'].includes(requestedTab)) {
    activeTab.value = requestedTab
    onTabChange(requestedTab)
  }
  openPrefilledApply()
  if (!menuStore.menus.length) {
    try { await menuStore.fetchMenus() } catch (_) { /* 守卫会再试一次 */ }
  }
})

// 切换 LPAR 后菜单/授权/申请全部换了一套数据，这里整体重取并回到当前 tab
useServerReload(async () => {
  loadedTabs.value = new Set(['tree'])
  minePage.value = 1
  inboxPage.value = 1
  await menuStore.fetchMenus().catch(() => {})
  await loadMenus()
  onTabChange(activeTab.value)
})
</script>

<style scoped>
.card {
  padding: 16px;
  background: var(--app-card-bg, #fff);
  border-radius: 8px;
}
.tree-node {
  display: flex;
  align-items: center;
  gap: 6px;
}
.zone-tag,
.level-tag {
  margin-left: 6px;
}
.access-tabs {
  margin-bottom: 16px;
}
.access-scope {
  display: flex;
  align-items: center;
  gap: 6px;
  margin-bottom: 12px;
  font-size: 13px;
  color: var(--el-text-color-regular);
}
.access-scope-hint {
  color: var(--el-text-color-secondary);
  font-size: 12px;
}
.form-hint {
  font-size: 12px;
  line-height: 1.4;
  color: var(--el-text-color-secondary);
}
</style>