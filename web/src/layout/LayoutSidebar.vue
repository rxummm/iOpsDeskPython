<template>
  <el-aside :width="collapsed ? '64px' : '220px'" class="app-aside">
    <div class="brand" @click="router.push('/')">
      <el-icon v-if="collapsed" :size="20"><Monitor /></el-icon>
      <span v-else>{{ t('common.appName') }}</span>
    </div>

    <el-scrollbar class="menu-scroll">
      <el-menu
        class="app-menu"
        :default-active="route.path"
        :collapse="collapsed"
        :collapse-transition="false"
        unique-opened
      >
        <RecursiveMenu :menus="menus" />
      </el-menu>
    </el-scrollbar>
  </el-aside>
</template>

<script setup>
import { computed } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { useI18n } from 'vue-i18n'
import { Monitor } from '@element-plus/icons-vue'
import RecursiveMenu from '../components/RecursiveMenu.vue'
import { useMenuStore } from '../stores/menu'

/**
 * 侧边栏（参考 RXAS400ADM 的 LayoutSidebar）：
 * 折叠宽度、路由驱动的 active、手风琴展开（unique-opened）。
 * 登录入口与用户菜单统一放在顶部右侧操作区，侧边栏不再占用底部空间。
 */
const props = defineProps({
  collapsed: { type: Boolean, default: false },
})

const route = useRoute()
const router = useRouter()
const { t } = useI18n()
const menuStore = useMenuStore()

/**
 * 「权限申请」入口已移到顶部用户下拉菜单，不再出现在侧边栏业务菜单下。
 * 这里只过滤展示树，不影响 store.flatMenus（路由守卫仍需它做授权判断）。
 */
function stripUserMenuEntries(items) {
  return (items || [])
    .filter((menu) => menu.menuKey !== 'ACCESS')
    .map((menu) => ({
      ...menu,
      children: menu.children ? stripUserMenuEntries(menu.children) : [],
    }))
    .filter((menu) => menu.menuType !== 'DIR' || menu.children?.length)
}

const menus = computed(() =>
  stripUserMenuEntries(menuStore.loggedIn ? menuStore.allMenus : menuStore.publicMenus),
)
</script>
