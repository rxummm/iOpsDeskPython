<template>
  <el-card>
    <template #header>
      <span>{{ t('pages.system') }}</span>
    </template>

    <el-descriptions :column="1" border>
      <el-descriptions-item :label="t('system.currentUser')">{{ menuStore.username || t('system.notLoggedIn') }}</el-descriptions-item>
      <el-descriptions-item :label="t('system.groups')">
        {{ menuStore.groups.length ? menuStore.groups.join(t('system.groupSeparator')) : t('system.noGroups') }}
      </el-descriptions-item>
      <el-descriptions-item :label="t('system.superAdmin')">
        <el-tag :type="menuStore.superAdmin ? 'success' : 'info'" size="small">
          {{ menuStore.superAdmin ? t('dict.yesNo.YES') : t('dict.yesNo.NO') }}
        </el-tag>
      </el-descriptions-item>
    </el-descriptions>

    <div class="system-actions">
      <el-button type="primary" :loading="reloadingPermissions" @click="reloadPerms">
        {{ t('admin.reloadPermissions') }}
      </el-button>
      <el-button :loading="reloadingCodes" @click="reloadCodes">{{ t('admin.reloadErrorCodes') }}</el-button>
    </div>

    <div class="system-actions">
      <el-button @click="router.push({ name: 'menu-manage' })">{{ t('pages.menuManage') }}</el-button>
      <el-button @click="router.push({ name: 'permission-manage' })">{{ t('pages.permissionManage') }}</el-button>
      <el-button @click="router.push({ name: 'route-manage' })">{{ t('pages.routeManage') }}</el-button>
      <el-button @click="router.push({ name: 'audit-log' })">{{ t('pages.auditLog') }}</el-button>
      <el-button @click="openLockDialog">{{ t('system.loginLock.open') }}</el-button>
    </div>

    <el-divider />

    <div class="session-block">
      <div class="lock-hint">{{ t('system.session.hint') }}</div>
      <div class="session-row">
        <el-input
          v-model="revokeUsername"
          :placeholder="t('system.session.username')"
          clearable
          style="width: 220px"
          @keyup.enter="revokeSession"
        />
        <el-button type="danger" plain :loading="revoking" @click="revokeSession">
          {{ t('system.session.revoke') }}
        </el-button>
      </div>
    </div>

    <el-dialog v-model="lockDialog" :title="t('system.loginLock.title')" width="620px">
      <div class="lock-toolbar">
        <span class="lock-hint">{{ t('system.loginLock.hint') }}</span>
        <el-button size="small" :loading="loadingLocked" @click="loadLocked">
          {{ t('common.refresh') }}
        </el-button>
      </div>
      <el-table v-loading="loadingLocked" :data="lockedRows" size="small" border>
        <el-table-column prop="server" :label="t('system.loginLock.server')" width="110" />
        <el-table-column prop="username" :label="t('system.loginLock.username')" min-width="120" />
        <el-table-column prop="failCount" :label="t('system.loginLock.failCount')" width="90" />
        <el-table-column :label="t('system.loginLock.lockedUntil')" width="170">
          <template #default="{ row }">{{ formatTime(row.lockedUntil) }}</template>
        </el-table-column>
        <el-table-column :label="t('system.loginLock.status')" width="110">
          <template #default="{ row }">
            <el-tag :type="row.locked ? 'danger' : 'warning'" size="small">
              {{ row.locked ? t('system.loginLock.locked') : t('system.loginLock.counting') }}
            </el-tag>
          </template>
        </el-table-column>
        <el-table-column :label="t('system.loginLock.action')" width="90">
          <template #default="{ row }">
            <el-button link type="primary" size="small" @click="unlock(row)">
              {{ t('system.loginLock.unlock') }}
            </el-button>
          </template>
        </el-table-column>
        <template #empty>{{ t('system.loginLock.empty') }}</template>
      </el-table>
    </el-dialog>
  </el-card>
</template>

<script setup>
defineOptions({ name: 'system' })
import { ref } from 'vue'
import { useRouter } from 'vue-router'
import { useI18n } from 'vue-i18n'
import { ElMessage, ElMessageBox } from 'element-plus'
import { reloadPermissions, reloadErrorCodes } from '../api/admin'
import { listLoginAttempts, unlockLoginAttempt } from '../api/loginAttempts'
import { revokeUserSessions } from '../api/sessions'
import { useMenuStore } from '../stores/menu'
import { showError } from '../utils/response'
import { formatDateTime } from '../utils/datetime'

const router = useRouter()
const { t } = useI18n()
const menuStore = useMenuStore()
const reloadingPermissions = ref(false)
const reloadingCodes = ref(false)
const lockDialog = ref(false)
const loadingLocked = ref(false)
const lockedRows = ref([])
const revokeUsername = ref('')
const revoking = ref(false)

async function reloadPerms() {
  reloadingPermissions.value = true
  try {
    await reloadPermissions()
    await menuStore.fetchMenus()
    ElMessage.success(t('admin.reloadPermissionsDone'))
  } catch (e) {
    showError(e, 'admin.reloadPermissionsFailed')
  } finally {
    reloadingPermissions.value = false
  }
}

async function reloadCodes() {
  reloadingCodes.value = true
  try {
    await reloadErrorCodes()
    ElMessage.success(t('admin.reloadErrorCodesDone'))
  } catch (e) {
    showError(e, 'admin.reloadErrorCodesFailed')
  } finally {
    reloadingCodes.value = false
  }
}

function openLockDialog() {
  lockDialog.value = true
  loadLocked()
}

async function loadLocked() {
  loadingLocked.value = true
  try {
    const res = await listLoginAttempts()
    lockedRows.value = res.data || []
  } catch (e) {
    showError(e, 'system.loginLock.loadFailed')
  } finally {
    loadingLocked.value = false
  }
}

async function unlock(row) {
  try {
    await ElMessageBox.confirm(
      t('system.loginLock.unlockConfirm', { user: row.username, server: row.server || '—' }),
      t('system.loginLock.title'),
      { type: 'warning' }
    )
  } catch {
    return
  }
  try {
    await unlockLoginAttempt(row.username, row.server)
    ElMessage.success(t('system.loginLock.unlocked'))
    await loadLocked()
  } catch (e) {
    showError(e, 'system.loginLock.unlockFailed')
  }
}

async function revokeSession() {
  const username = revokeUsername.value.trim()
  if (!username) {
    ElMessage.warning(t('system.session.empty'))
    return
  }
  try {
    await ElMessageBox.confirm(
      t('system.session.confirm', { user: username }),
      t('system.session.title'),
      { type: 'warning' }
    )
  } catch {
    return
  }
  revoking.value = true
  try {
    await revokeUserSessions(username)
    ElMessage.success(t('system.session.done', { user: username }))
    revokeUsername.value = ''
  } catch (e) {
    showError(e, 'system.session.failed')
  } finally {
    revoking.value = false
  }
}

// 后端返回 ISO-8601（本地时间、无时区）；只做展示格式化，不做时区换算
function formatTime(value) {
  return formatDateTime(value, '—')
}
</script>

<style scoped>
.lock-toolbar {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-bottom: 8px;
}

.lock-hint {
  color: var(--el-text-color-secondary);
  font-size: 12px;
}

.session-row {
  display: flex;
  align-items: center;
  gap: 8px;
  margin-top: 8px;
}
</style>
