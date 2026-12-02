<template>
  <div class="header-right">
    <span class="server-label">{{ t('header.server') }}</span>
    <el-select
      v-model="serverStore.current"
      size="small"
      style="width: 140px"
      :loading="serverStore.loading"
      :disabled="serverStore.selectDisabled"
      @change="handleServerChange"
    >
      <el-option v-for="server in serverStore.servers" :key="server" :label="server" :value="server" />
    </el-select>
    <el-tooltip v-if="serverStore.fakeMode" :content="t('header.mock')" placement="bottom">
      <el-tag type="warning" size="small" effect="plain">{{ t('header.mock') }}</el-tag>
    </el-tooltip>

    <el-tooltip :content="t('header.refresh')" placement="bottom">
      <button type="button" class="header-action-btn" :aria-label="t('header.refresh')" @click="refreshCurrent">
        <el-icon :size="16"><Refresh /></el-icon>
      </button>
    </el-tooltip>

    <el-tooltip :content="t('header.themeColor')" placement="bottom">
      <el-dropdown trigger="click" @command="handleThemeColor">
        <button type="button" class="header-action-btn" :aria-label="t('header.themeColor')">
          <el-icon :size="16"><Brush /></el-icon>
        </button>
        <template #dropdown>
          <el-dropdown-menu>
            <el-dropdown-item v-for="option in themeColors" :key="option.name" :command="option.name">
              <span class="theme-color-dot" :style="{ background: option.color }" />
              <span :class="{ 'theme-active': themeColor === option.name }">{{ t(option.labelKey) }}</span>
              <el-icon v-if="themeColor === option.name" class="theme-checked"><Check /></el-icon>
            </el-dropdown-item>
          </el-dropdown-menu>
        </template>
      </el-dropdown>
    </el-tooltip>

    <el-tooltip :content="isFullscreen ? t('header.exitFullscreen') : t('header.fullscreen')" placement="bottom">
      <button
        type="button"
        class="header-action-btn"
        :aria-label="isFullscreen ? t('header.exitFullscreen') : t('header.fullscreen')"
        @click="toggleFullscreen"
      >
        <el-icon :size="16"><FullScreen /></el-icon>
      </button>
    </el-tooltip>

    <el-tooltip :content="isDark ? t('header.light') : t('header.dark')" placement="bottom">
      <button
        type="button"
        class="header-action-btn"
        :aria-label="isDark ? t('header.light') : t('header.dark')"
        @click="toggleTheme"
      >
        <el-icon :size="16"><component :is="isDark ? Sunny : Moon" /></el-icon>
      </button>
    </el-tooltip>

    <el-tooltip :content="t('header.languageSwitch')" placement="bottom">
      <button
        type="button"
        class="header-action-btn header-locale"
        :aria-label="t('header.language')"
        @click="toggleLocale"
      >
        <span class="locale-badge">{{ locale === 'en-US' ? 'EN' : '中' }}</span>
      </button>
    </el-tooltip>

    <el-popover placement="bottom-end" :width="320" trigger="click" @show="loadNotifications">
      <template #reference>
        <button
          type="button"
          class="header-action-btn"
          :aria-label="`${t('notifications.title')} (${unreadCount})`"
        >
          <el-badge :value="unreadCount" :hidden="!unreadCount">
            <el-icon :size="16"><Bell /></el-icon>
          </el-badge>
        </button>
      </template>
      <div class="notification-panel">
        <div class="notification-head">
          <span class="notification-title">{{ t('notifications.title') }}</span>
          <el-button link type="primary" size="small" :disabled="!unreadCount" @click="markAllRead">
            {{ t('notifications.markAll') }}
          </el-button>
        </div>
        <div v-if="!notifications.length" class="notification-empty">{{ t('notifications.empty') }}</div>
        <div
          v-for="item in notifications"
          :key="item.id"
          class="notification-item"
          :class="{ 'is-unread': !item.readFlag }"
          role="button"
          tabindex="0"
          @click="openNotification(item)"
          @keyup.enter="openNotification(item)"
        >
          <div class="notification-meta">
            <el-tag :type="tagType(item.type)" size="small">{{ item.title }}</el-tag>
            <span class="notification-time"><TimeText :value="item.createTime" relative /></span>
          </div>
          <div class="notification-content">{{ item.content }}</div>
        </div>
      </div>
    </el-popover>

    <el-button
      v-if="!menuStore.loggedIn"
      type="primary"
      size="small"
      class="header-login-btn"
      @click="emit('login')"
    >
      {{ t('common.login') }}
    </el-button>

    <el-dropdown v-if="menuStore.loggedIn" trigger="click" @command="(command) => emit('user-command', command)">
      <span class="user-dropdown">
        <el-avatar :size="28" class="user-avatar">
          {{ menuStore.username?.charAt(0).toUpperCase() }}
        </el-avatar>
        <span class="header-user">{{ menuStore.username }}</span>
        <el-icon :size="12"><ArrowDown /></el-icon>
      </span>
      <template #dropdown>
        <el-dropdown-menu>
          <el-dropdown-item disabled class="user-meta">
            <div>{{ menuStore.username }}</div>
            <div class="user-meta-sub">
              {{ t('common.groups') }}：{{ menuStore.groups.join('、') || '-' }}
              <el-tag v-if="menuStore.superAdmin" type="warning" size="small">{{ t('common.superAdmin') }}</el-tag>
            </div>
          </el-dropdown-item>
          <el-dropdown-item divided command="profile">
            <el-icon><User /></el-icon>{{ t('profile.title') }}
          </el-dropdown-item>
          <el-dropdown-item command="permissions">
            <el-icon><Key /></el-icon>{{ t('profile.myMenus') }}
          </el-dropdown-item>
          <el-dropdown-item command="access">
            <el-icon><Lock /></el-icon>{{ t('pages.access') }}
          </el-dropdown-item>
          <el-dropdown-item divided command="logout">
            <el-icon><SwitchButton /></el-icon>{{ t('common.logout') }}
          </el-dropdown-item>
        </el-dropdown-menu>
      </template>
    </el-dropdown>
  </div>
</template>

<script setup>
import { onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { useI18n } from 'vue-i18n'
import { ElMessage } from 'element-plus'
import {
  ArrowDown, Bell, Brush, Check, FullScreen, Key, Lock, Moon, Refresh, Sunny, SwitchButton, User,
} from '@element-plus/icons-vue'
import { useMenuStore } from '../stores/menu'
import { useServerStore } from '../stores/server'
import { useTagsStore } from '../stores/tags'
import { useTheme } from '../composables/useTheme'
import { setLocale } from '../i18n'
import { showError, showWarning, unwrap, unwrapList } from '../utils/response'
import { APP_EVENTS } from '../constants/events'
import TimeText from '../components/TimeText.vue'
import {
  getNotifications,
  getUnreadCount,
  markAllNotificationsRead,
  markNotificationRead,
} from '../api/notifications'

/**
 * 顶部右侧操作区（参考 RXAS400ADM 的 LayoutHeaderActions）：
 * 统一 32px 图标按钮 + tooltip，服务器切换、刷新、主题色、全屏、明暗、语言、通知、用户菜单。
 */
const emit = defineEmits(['user-command', 'login'])

const route = useRoute()
const router = useRouter()
const menuStore = useMenuStore()
const serverStore = useServerStore()
const tagsStore = useTagsStore()
const { t, locale } = useI18n()
const { isDark, themeColor, themeColors, toggleTheme, setThemeColor } = useTheme()

const isFullscreen = ref(false)

const notifications = ref([])
const unreadCount = ref(0)

const NOTIFICATION_TAG_TYPES = { INFO: 'info', SUCCESS: 'success', WARNING: 'warning', ERROR: 'danger' }
const tagType = (type) => NOTIFICATION_TAG_TYPES[type] || 'info'

async function loadNotifications() {
  if (!menuStore.loggedIn) {
    notifications.value = []
    unreadCount.value = 0
    return
  }
  try {
    const [listResponse, countResponse] = await Promise.all([
      getNotifications({ page: 1, size: 20 }),
      getUnreadCount(),
    ])
    notifications.value = unwrapList(listResponse)
    unreadCount.value = Number(unwrap(countResponse)) || 0
  } catch (error) {
    showWarning(error, 'notifications.loadFailed')
  }
}

async function markRead(item) {
  if (item.readFlag) return
  try {
    await markNotificationRead(item.id)
    item.readFlag = true
    unreadCount.value = Math.max(0, unreadCount.value - 1)
  } catch (error) {
    showError(error, 'notifications.loadFailed')
  }
}

/** N-13：通知可携带目标路由，点击后跳转；老通知无 link 时仅标记已读。 */
async function openNotification(item) {
  await markRead(item)
  if (item.link) {
    router.push(item.link)
  }
}

async function markAllRead() {
  try {
    await markAllNotificationsRead()
    notifications.value.forEach((item) => { item.readFlag = true })
    unreadCount.value = 0
  } catch (error) {
    showError(error, 'notifications.loadFailed')
  }
}

/* ---------------- 通知实时通道（SSE） ---------------- */
// 服务端推送的只是“未读数”，通知列表仍在打开面板时拉取，避免推送大对象。
// 断线策略：主动关闭 + 指数退避重建（EventSource 自带的重连会带着同一张失效 Cookie 反复失败），
// 连续失败 3 次后叠加 60s 轮询兜底，保证徽标最终一致。
const STREAM_MAX_BACKOFF = 30_000
let stream = null
let streamRetry = 0
let streamTimer = null
let pollTimer = null

function stopStream() {
  if (stream) {
    stream.close()
    stream = null
  }
  if (streamTimer) {
    clearTimeout(streamTimer)
    streamTimer = null
  }
  if (pollTimer) {
    clearInterval(pollTimer)
    pollTimer = null
  }
}

async function refreshUnread() {
  if (!menuStore.loggedIn) return
  try {
    const response = await getUnreadCount()
    unreadCount.value = Number(unwrap(response)) || 0
  } catch {
    // 轮询失败静默：下一轮再试，不要用错误弹窗打断用户
  }
}

function startPolling() {
  if (pollTimer) return
  pollTimer = setInterval(refreshUnread, 60_000)
}

function connectStream() {
  if (!menuStore.loggedIn) return
  if (typeof window === 'undefined' || typeof window.EventSource !== 'function') {
    startPolling()
    return
  }
  stopStream()
  stream = new window.EventSource('/api/v1/notifications/stream')
  stream.addEventListener('connected', () => {
    streamRetry = 0
  })
  stream.addEventListener('unread', (event) => {
    try {
      const payload = JSON.parse(event.data)
      unreadCount.value = Math.max(0, Number(payload.unread) || 0)
    } catch {
      // 忽略无法解析的事件，不影响其他消息
    }
  })
  stream.onerror = () => {
    if (stream) {
      stream.close()
      stream = null
    }
    streamRetry += 1
    if (streamRetry >= 3) startPolling()
    const delay = Math.min(STREAM_MAX_BACKOFF, 1_000 * 2 ** Math.min(streamRetry, 5))
    if (streamTimer) clearTimeout(streamTimer)
    streamTimer = setTimeout(connectStream, delay)
  }
}

watch(() => menuStore.loggedIn, (loggedIn) => {
  loadNotifications()
  // /servers 是受保护接口：未登录时不要请求，避免 401 触发无谓的刷新流程
  if (loggedIn) {
    serverStore.fetchServers().catch(() => {})
    connectStream()
    // N-08：SSE 是进程内状态，多实例部署时其他节点不会推送本节点的连接。
    // 始终保留 60s 轮询兜底，保证徽标最终一致（SSE 到达时仍由事件实时更新）。
    startPolling()
  } else {
    stopStream()
  }
}, { immediate: true })

async function handleServerChange(server) {
  try {
    // switchTo 内部已经重新拉取菜单：每台 LPAR 的菜单/权限是独立一套
    await serverStore.switchTo(server)
    ElMessage.success(`${t('notifications.serverSwitched')}: ${server}`)
    // 当前页面在目标 LPAR 上可能根本不存在（演示环境故意做了差异），
    // 这时不能停在原地，否则用户看到的是“空页面 + 无权限菜单”。
    const menuKey = route.meta?.menuKey
    if (menuKey) {
      const menu = menuStore.flatMenus.find((item) => item.menuKey === menuKey)
      if (!menu || menu.canAccess === false) {
        ElMessage.warning(t('header.serverMenuMissing'))
        router.replace('/')
      }
    }
    window.dispatchEvent(new CustomEvent(APP_EVENTS.SERVER_CHANGED, { detail: server }))
  } catch (error) {
    showError(error, 'common.requestFailed')
    await serverStore.fetchServers().catch(() => {})
  }
}

function refreshCurrent() {
  tagsStore.refreshView({ path: route.path })
  ElMessage.success(t('header.refreshDone'))
}

function handleThemeColor(name) {
  setThemeColor(name)
  ElMessage.success(t('theme.changed'))
}

function toggleFullscreen() {
  if (!document.fullscreenElement) {
    document.documentElement.requestFullscreen?.()
  } else {
    document.exitFullscreen?.()
  }
}

function syncFullscreen() {
  isFullscreen.value = Boolean(document.fullscreenElement)
}

/** 点击直接切换中英文，无需下拉选择 */
function toggleLocale() {
  setLocale(locale.value === 'en-US' ? 'zh-CN' : 'en-US')
}

onMounted(() => {
  // 登录态由上面的 watch（immediate）处理，这里不再无条件请求受保护的 /servers
  document.addEventListener('fullscreenchange', syncFullscreen)
})
onBeforeUnmount(() => {
  document.removeEventListener('fullscreenchange', syncFullscreen)
  stopStream()
})
</script>

<style scoped>
.header-locale {
  width: 28px;
  height: 28px;
  padding: 0;
  justify-content: center;
}

.locale-badge {
  display: inline-flex;
  align-items: center;
  justify-content: center;
  min-width: 22px;
  height: 22px;
  padding: 0 5px;
  border-radius: 6px;
  font-size: 12px;
  font-weight: 600;
  letter-spacing: 0.5px;
  color: var(--app-primary);
  background: var(--app-primary-soft, rgba(64, 158, 255, 0.12));
  border: 1px solid var(--app-border);
}
.theme-color-dot {
  display: inline-block;
  width: 14px;
  height: 14px;
  border-radius: 50%;
  margin-right: 8px;
  vertical-align: middle;
  border: 1px solid var(--app-border);
}
.theme-active {
  font-weight: 600;
}
.theme-checked {
  margin-left: auto;
  font-size: 14px;
  color: var(--app-primary);
}
.notification-panel {
  max-height: 320px;
  overflow: auto;
}
.notification-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  margin-bottom: 8px;
}
.notification-title {
  font-weight: 600;
}
.notification-meta {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
}
.notification-time {
  color: var(--app-text-muted);
  font-size: 11px;
  white-space: nowrap;
}
.notification-content {
  color: var(--app-text-secondary);
  font-size: 12px;
  line-height: 1.5;
  margin-top: 4px;
}
.notification-item.is-unread .notification-content {
  color: var(--app-text);
  font-weight: 500;
}
.notification-empty {
  color: var(--app-text-muted);
  font-size: 12px;
}
.notification-item {
  margin: 6px 0;
}
.header-login-btn {
  height: 32px;
  margin-left: 4px;
  padding: 0 12px;
}
.user-dropdown {
  display: flex;
  align-items: center;
  gap: 6px;
  cursor: pointer;
  padding: 4px 8px;
  margin-left: 4px;
  border-radius: 6px;
  color: var(--app-text-secondary);
  transition: background 0.15s;
}
.user-dropdown:hover {
  background: var(--app-hover-bg);
}
.user-avatar {
  background: var(--app-primary);
  font-size: 12px;
}
.header-user {
  font-size: 13px;
  max-width: 100px;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.user-meta {
  line-height: 1.6;
}
.user-meta-sub {
  color: var(--app-text-muted);
  font-size: 12px;
  display: flex;
  align-items: center;
  gap: 4px;
}
</style>