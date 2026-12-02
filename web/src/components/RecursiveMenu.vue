<template>
  <template v-for="menu in normalizedMenus" :key="menu.menuKey || menu.menuName">
    <el-sub-menu
      v-if="menu.children && menu.children.length"
      :index="indexOf(menu)"
      :class="{ 'menu-denied': isDenied(menu) }"
    >
      <template #title>
        <el-icon v-if="iconOf(menu)"><component :is="iconOf(menu)" /></el-icon>
        <el-icon v-else><Menu /></el-icon>
        <span>{{ labelOf(menu) }}</span>
        <el-tag v-if="isDenied(menu)" type="danger" size="small" class="menu-tag">
          {{ t('common.needAuth') }}
        </el-tag>
      </template>
      <RecursiveMenu :menus="menu.children" />
    </el-sub-menu>

    <el-menu-item
      v-else
      :index="indexOf(menu)"
      :class="{ 'menu-denied': isDenied(menu) }"
      :aria-disabled="isDenied(menu) ? 'true' : 'false'"
      @click="handleClick(menu)"
    >
      <el-icon v-if="iconOf(menu)"><component :is="iconOf(menu)" /></el-icon>
      <el-icon v-else><Menu /></el-icon>
      <span>{{ labelOf(menu) }}</span>
      <el-tag v-if="isDenied(menu)" type="danger" size="small" class="menu-tag">
        {{ t('common.needAuth') }}
      </el-tag>
    </el-menu-item>
  </template>
</template>

<script setup>
import { computed } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { useI18n } from 'vue-i18n'
import { ElMessage } from 'element-plus'
import { Menu } from '@element-plus/icons-vue'
import { reasonText } from '../utils/access'
import { resolveMenuIcon } from '../utils/menuIcon'
import { resolveMenuIndex, resolveMenuPath } from '../utils/menuRoutes'

/**
 * 递归侧边栏菜单（参考 RXAS400ADM 的 SubMenu）。
 * index 使用「路由 path」，与 layout 的 :default-active="route.path" 对齐，
 * 不再维护 nameToKey 常量表；目录菜单没有 path 时用 menuKey 兜底。
 */
defineOptions({ name: 'RecursiveMenu' })

const props = defineProps({
  menus: { type: Array, default: () => [] },
})

const router = useRouter()
const route = useRoute()
const { t, te } = useI18n()

const normalizedMenus = computed(() =>
  [...props.menus].sort((a, b) => (Number(a.sortOrder) || 0) - (Number(b.sortOrder) || 0)),
)

function labelOf(menu) {
  const key = `menu.${menu.menuKey}`
  return te(key) ? t(key) : menu.menuName
}

function iconOf(menu) {
  return resolveMenuIcon(menu.icon)
}

function indexOf(menu) {
  return resolveMenuIndex(router, menu)
}

function isDenied(menu) {
  // 只认后端下发的 zone / level，不再读已下线的 accessLevel 兼容字段。
  // 只有叶子菜单（MENU）才有「可用 / 需授权」语义；DIR 仅作容器，
  // 它的 level=1 来自「子项可见则祖先可见」的向上继承，不能当作缺权限。
  return menu.menuType === 'MENU' && menu.zone !== 'PUBLIC'
    && (menu.canAccess === false || menu.level === 1)
}

function handleClick(menu) {
  if (menu.menuType === 'MENU' && menu.zone !== 'PUBLIC' && menu.level === 1) {
    // 可见但不可用：直接跳到申请页并预填菜单键（复查 P1-9）
    router.push({ path: '/access', query: { menuKey: menu.menuKey } })
    return
  }
  if (menu.canAccess === false) {
    ElMessage.warning(reasonText(menu.reason))
    return
  }
  const path = resolveMenuPath(router, menu)
  if (path && path !== route.path) router.push(path)
}
</script>

<style scoped>
/*
 * 不可访问的菜单在组件层就置为禁用态（降低不透明度 + 禁用光标 + aria-disabled），
 * 让「看得见但点不进去」一眼可辨；点击仍导向权限申请页，所以不用 el-menu 的
 * disabled 属性（那会吞掉 click，丢掉「申请授权」这个唯一出路）。
 */
.menu-denied {
  opacity: 0.55;
  cursor: not-allowed;
}

.menu-denied:hover {
  opacity: 0.7;
}
</style>