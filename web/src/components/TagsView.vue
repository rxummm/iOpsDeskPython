<template>
  <div v-if="tagsStore.visitedViews.length" class="tags-view">
    <el-scrollbar class="tags-scrollbar" @wheel="handleWheel">
      <div ref="tagsWrapperRef" class="tags-wrapper">
        <div
          v-for="tag in tagsStore.visitedViews"
          :key="tag.path"
          class="tag-item"
          :class="{ active: isActive(tag.path), 'flash-pop': flashingPath === tag.path }"
          @click="handleTagClick(tag)"
          @contextmenu.prevent="openContextMenu($event, tag)"
          @auxclick="onMiddleClick(tag, $event)"
        >
          <el-icon v-if="iconOf(tag)" :size="12"><component :is="iconOf(tag)" /></el-icon>
          <span class="tag-title">{{ resolveTitle(tag) }}</span>
          <el-icon v-if="!tagsStore.isAffix(tag)" class="tag-close" @click.stop="handleClose(tag)">
            <Close />
          </el-icon>
        </div>
      </div>
    </el-scrollbar>

    <Teleport to="body">
      <ul
        v-show="contextMenuVisible"
        class="tags-context-menu"
        :style="{ left: `${contextMenuLeft}px`, top: `${contextMenuTop}px` }"
        @click="closeContextMenu"
      >
        <li @click="handleRefresh"><el-icon><Refresh /></el-icon>{{ t('tags.refresh') }}</li>
        <li :class="{ disabled: tagsStore.isAffix(selectedTag) }" @click="handleCloseCurrent">
          <el-icon><Close /></el-icon>{{ t('tags.closeCurrent') }}
        </li>
        <li @click="handleCloseOthers"><el-icon><CircleClose /></el-icon>{{ t('tags.closeOthers') }}</li>
        <li @click="handleCloseAll"><el-icon><Remove /></el-icon>{{ t('tags.closeAll') }}</li>
      </ul>
    </Teleport>
  </div>
</template>

<script setup>
import { nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { useI18n } from 'vue-i18n'
import { ElMessage } from 'element-plus'
import { CircleClose, Close, Refresh, Remove } from '@element-plus/icons-vue'
import { useTagsStore } from '../stores/tags'
import { useMenuStore } from '../stores/menu'
import { resolveMenuIcon } from '../utils/menuIcon'

const route = useRoute()
const router = useRouter()
const tagsStore = useTagsStore()
const menuStore = useMenuStore()
const { t, te } = useI18n()

const tagsWrapperRef = ref(null)
const flashingPath = ref('')
let flashTimer
function flashTag(path) {
  flashingPath.value = path
  if (flashTimer) window.clearTimeout(flashTimer)
  flashTimer = window.setTimeout(() => { flashingPath.value = '' }, 1400)
}

const contextMenuVisible = ref(false)
const contextMenuLeft = ref(0)
const contextMenuTop = ref(0)
const selectedTag = ref({ path: '' })

const isActive = (path) => route.path === path
function iconOf(tag) {
  const menu = menuStore.flatMenus.find((m) => m.menuKey === tag.menuKey)
  return resolveMenuIcon(tag.icon || menu?.icon)
}
function resolveTitle(tag) {
  const key = tag.localeKey || (tag.menuKey ? `menu.${tag.menuKey}` : '')
  return key && te(key) ? t(key) : tag.title
}

/** 路由变化时新增标签；点击已激活标签只刷新，不重复导航 */
function addTag() {
  if (!route.name || route.meta?.hideTags || !route.meta?.title) return
  const menu = menuStore.flatMenus.find((m) => m.menuKey === route.meta?.menuKey)
  tagsStore.addView({
    path: route.path,
    title: route.meta.title,
    localeKey: route.meta.localeKey || null,
    menuKey: route.meta.menuKey,
    icon: route.meta.icon || menu?.icon,
    affix: Boolean(route.meta.affix),
    cacheName: route.meta.cached ? (route.name || String(route.name)) : undefined,
  })
}

function handleTagClick(tag) {
  if (isActive(tag.path)) {
    flashTag(tag.path)
    tagsStore.refreshView(tag)
  } else {
    router.push(tag.path)
  }
}

function onMiddleClick(tag, event) {
  if (event.button === 1) handleClose(tag)
}

function handleClose(tag) {
  if (tagsStore.isAffix(tag)) return
  const next = tagsStore.closeView(tag)
  if (next && isActive(tag.path)) router.push(next)
}

function openContextMenu(event, tag) {
  contextMenuVisible.value = true
  contextMenuLeft.value = event.clientX
  contextMenuTop.value = event.clientY
  selectedTag.value = tag
}
function closeContextMenu() {
  contextMenuVisible.value = false
}
function handleClickOutside(event) {
  if (!event.target.closest('.tags-context-menu')) closeContextMenu()
}

function refreshSelected() {
  flashTag(selectedTag.value.path)
  tagsStore.refreshView(selectedTag.value)
  ElMessage.success(t('tags.refreshDone'))
  closeContextMenu()
}
function handleRefresh() { refreshSelected() }
function handleCloseCurrent() {
  if (tagsStore.isAffix(selectedTag.value)) {
    ElMessage.warning(t('tags.affixWarning'))
    closeContextMenu()
    return
  }
  const next = tagsStore.closeView(selectedTag.value)
  if (next && isActive(selectedTag.value.path)) router.push(next)
  closeContextMenu()
}
function handleCloseOthers() {
  tagsStore.closeOthers(selectedTag.value)
  closeContextMenu()
}
function handleCloseAll() {
  const target = tagsStore.closeAll()
  const path = target || '/'
  if (path === route.path) refreshSelectedTag(path)
  else router.push(path)
  closeContextMenu()
}
function refreshSelectedTag(path) {
  flashTag(path)
  tagsStore.refreshView({ path })
}

function getScrollWrap() {
  return tagsWrapperRef.value?.closest('.el-scrollbar')?.querySelector('.el-scrollbar__wrap') || null
}
function handleWheel(event) {
  const wrap = getScrollWrap()
  if (!wrap) return
  const delta = event.deltaY + (event.deltaX || 0)
  if (!delta) return
  const max = wrap.scrollWidth - wrap.clientWidth
  if (max <= 0) return
  const next = wrap.scrollLeft + delta
  if (next <= 0 || next >= max) return
  wrap.scrollLeft = next
  event.preventDefault()
}
function scrollToActiveTag() {
  const wrap = getScrollWrap()
  const activeEl = tagsWrapperRef.value?.querySelector('.tag-item.active')
  if (!wrap || !activeEl) return
  const wrapRect = wrap.getBoundingClientRect()
  const elRect = activeEl.getBoundingClientRect()
  if (elRect.left < wrapRect.left || elRect.right > wrapRect.right) {
    const target = wrap.scrollLeft + (elRect.left - wrapRect.left) - (wrapRect.width - activeEl.offsetWidth) / 2
    wrap.scrollTo({ left: Math.max(0, target), behavior: 'smooth' })
  }
}

watch(() => route.path, () => {
  addTag()
  nextTick(() => scrollToActiveTag())
}, { immediate: true })
watch(() => tagsStore.visitedViews.length, () => nextTick(() => scrollToActiveTag()))

onMounted(() => {
  addTag()
  tagsStore.init((path) => {
    const found = router.getRoutes().find((r) => r.path === path)
    return found ? { cacheName: found.meta?.cached ? String(found.name) : undefined } : null
  })
  document.addEventListener('click', handleClickOutside)
  nextTick(() => scrollToActiveTag())
})
onBeforeUnmount(() => {
  document.removeEventListener('click', handleClickOutside)
  if (flashTimer) window.clearTimeout(flashTimer)
})
</script>

<style scoped>
.tags-view { flex-shrink: 0; background: var(--app-card-bg); border-bottom: 1px solid var(--app-border); }
.tags-scrollbar { height: 36px; white-space: nowrap; }
.tags-wrapper { display: inline-flex; align-items: center; height: 36px; padding: 0 8px; gap: 4px; }
.tag-item {
  display: inline-flex; align-items: center; gap: 4px; height: 26px; padding: 0 8px;
  font-size: 12px; color: var(--app-text-secondary); background: var(--app-card-bg);
  border: 1px solid var(--app-border); border-radius: 4px; cursor: pointer; white-space: nowrap;
}
.tag-item:hover { color: var(--app-primary); border-color: var(--app-primary); }
.tag-item.active { color: var(--app-text-on-primary); background: var(--app-primary); border-color: var(--app-primary); }
.tag-item.flash-pop { animation: tag-flash 1.4s ease; }
@keyframes tag-flash { 0%, 100% { opacity: 1; } 50% { opacity: 0.35; } }
.tag-close { font-size: 12px; border-radius: 50%; padding: 1px; }
.tag-close:hover { background: var(--app-hover-bg); }
</style>

<style>
.tags-context-menu {
  position: fixed; z-index: 3000; min-width: 150px; margin: 0; padding: 4px;
  list-style: none; background: var(--app-card-bg); border: 1px solid var(--app-border);
  border-radius: 6px; box-shadow: var(--app-shadow-md);
}
.tags-context-menu li {
  display: flex; align-items: center; gap: 6px; padding: 7px 12px; font-size: 13px;
  color: var(--app-text-secondary); cursor: pointer; border-radius: 4px;
}
.tags-context-menu li:hover { background: var(--app-hover-bg); color: var(--app-primary); }
.tags-context-menu li.disabled { color: var(--app-text-muted); cursor: not-allowed; }
</style>