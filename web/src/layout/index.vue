<template>
  <el-container class="app-layout">
    <LayoutSidebar :collapsed="collapsed" />

    <el-container class="app-body">
      <el-header class="app-header">
        <div class="header-left">
          <el-tooltip :content="collapsed ? t('header.expand') : t('header.collapse')" placement="bottom">
            <div class="header-action-btn" @click="toggleCollapsed">
              <el-icon :size="18"><component :is="collapsed ? Expand : Fold" /></el-icon>
            </div>
          </el-tooltip>

          <el-breadcrumb separator="/" class="breadcrumb">
            <el-breadcrumb-item :to="{ name: 'home' }">{{ t('header.home') }}</el-breadcrumb-item>
            <el-breadcrumb-item v-for="item in breadcrumbTrail" :key="item.key">
              {{ item.label }}
            </el-breadcrumb-item>
            <el-breadcrumb-item v-if="showCurrentBreadcrumb">
              {{ currentTitle }}
            </el-breadcrumb-item>
          </el-breadcrumb>
        </div>

        <LayoutHeaderActions @user-command="handleUserCommand" @login="goLogin" />
      </el-header>

      <TagsView />

      <el-main class="app-main">
        <router-view v-slot="{ Component, route: currentRoute }">
          <keep-alive :include="tagsStore.cachedViews" :max="20">
            <component
              :is="Component"
              :key="currentRoute.path + '-' + (tagsStore.refreshKeys[currentRoute.path] || 0)"
            />
          </keep-alive>
        </router-view>
      </el-main>
    </el-container>
  </el-container>

  <UserProfileDialog v-model="profileVisible" />
</template>

<script setup>
import { computed, ref, watchEffect } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { useI18n } from 'vue-i18n'
import { ElMessage } from 'element-plus'
import { Expand, Fold } from '@element-plus/icons-vue'
import LayoutSidebar from './LayoutSidebar.vue'
import LayoutHeaderActions from './LayoutHeaderActions.vue'
import TagsView from '../components/TagsView.vue'
import UserProfileDialog from '../components/UserProfileDialog.vue'
import { useMenuStore } from '../stores/menu'
import { useTagsStore } from '../stores/tags'
import { resolveMenuTrail } from '../utils/menuRoutes'
import { STORAGE_KEYS } from '../constants/storageKeys'
import { readString, writeString } from '../utils/storage'
import { showError } from '../utils/response'

const route = useRoute()
const router = useRouter()
const { t, te } = useI18n()
const menuStore = useMenuStore()
const tagsStore = useTagsStore()

const collapsed = ref(readString(STORAGE_KEYS.collapsed) === '1')
watchEffect(() => writeString(STORAGE_KEYS.collapsed, collapsed.value ? '1' : '0'))

function toggleCollapsed() {
  collapsed.value = !collapsed.value
}

const currentTitle = computed(() =>
  route.meta?.localeKey ? t(route.meta.localeKey) : route.meta?.title || '',
)

/** 面包屑祖先链来自菜单树 PARENT_KEY，平铺路由也能显示「业务管理 / 库存管理 / 库存查询」 */
const breadcrumbTrail = computed(() =>
  resolveMenuTrail(menuStore.flatMenus, route.meta?.menuKey).map((menu) => {
    const key = `menu.${menu.menuKey}`
    return { key: menu.menuKey, label: te(key) ? t(key) : menu.menuName }
  }),
)

const showCurrentBreadcrumb = computed(
  () => Boolean(currentTitle.value) && route.name !== 'home' && route.name !== 'login',
)

function goLogin() {
  router.push({ name: 'login', query: { redirect: route.fullPath } })
}

async function handleLogout() {
  try {
    await menuStore.logout()
  } catch (error) {
    showError(error, 'common.logoutFailed')
  } finally {
    // 无论登出接口结果如何都要清理标签页并跳转，避免停在已登出的页面（F-04）
    tagsStore.clear()
    ElMessage.success(t('common.logout'))
    // 主动退出一律回公共首页；不能依赖 401 拦截器跳转（那条路径只处理"登录态下会话过期"）
    router.replace({ name: 'home' })
  }
}

const profileVisible = ref(false)

function handleUserCommand(command) {
  if (command === 'logout') handleLogout()
  else if (command === 'profile' || command === 'permissions') profileVisible.value = true
  else if (command === 'access') router.push({ name: 'access-manage' })
}
</script>

<style scoped>
.app-body {
  min-width: 0;
  display: flex;
  flex-direction: column;
}
.header-left {
  display: flex;
  align-items: center;
  gap: 8px;
  min-width: 0;
}
</style>