<template>
  <el-card class="data-table" :class="{ 'data-table--fit': fit }">
    <template v-if="title || $slots.actions || columns.length" #header>
      <div class="card-header">
        <span>{{ title }}</span>
        <div class="header-actions">
          <slot name="actions" />
          <TableColumnSettings
            v-if="columns.length"
            v-model="visibleColumns"
            :columns="columns"
            @reset="emit('reset-columns')"
          />
        </div>
      </div>
    </template>

    <div v-if="$slots.toolbar" class="data-table__toolbar">
      <slot name="toolbar" />
    </div>

    <div ref="wrapperRef" class="table-wrapper">
      <RxSkeleton :loading="skeleton && loading" type="table" :rows="8" :columns="columns.length || 6">
      <el-table
        v-loading="loading"
        :data="renderedRows"
        :row-key="rowKey"
        :tree-props="treeProps"
        :default-expand-all="defaultExpandAll"
        :max-height="resolvedMaxHeight"
        :show-summary="showSummary"
        :summary-method="summaryMethod"
        :row-style="rowStyle"
        :row-class-name="composeRowClassName"
        border
        stripe
        style="width: 100%"
        @selection-change="(rows) => emit('selection-change', rows.filter((row) => !row?.__spacer))"
      >
        <slot />
        <template #empty>
          <slot name="empty">
            <div class="data-table__empty">
              <el-icon :size="22"><component :is="emptyIcon" /></el-icon>
              <p>{{ emptyText }}</p>
              <el-button
                v-if="reason === 'no-result'"
                link
                type="primary"
                @click="emit('reset-search')"
              >
                {{ t('common.reset') }}
              </el-button>
            </div>
          </slot>
        </template>
      </el-table>
      </RxSkeleton>
    </div>

    <AppPagination
      v-if="total !== null && showPager"
      v-model:current="pageModel"
      v-model:size="sizeModel"
      :total="total"
      @change="(value) => emit('change', value)"
      @size-change="(value) => emit('size-change', value)"
    />
  </el-card>
</template>

<script setup>
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { useI18n } from 'vue-i18n'
import { Document, Search } from '@element-plus/icons-vue'
import TableColumnSettings from './TableColumnSettings.vue'
import AppPagination from './AppPagination.vue'
import RxSkeleton from './RxSkeleton.vue'
import { computeWindow } from '../utils/virtualWindow'

/**
 * 列表页壳：卡片头（标题 + 操作 + 列设置）、查询栏插槽、表格、分页、空状态。
 *
 * - 列默认插槽放 el-table-column，列显隐仍由 isVisible() 控制
 * - fit=true 时按视口计算表格 max-height，长列表内部滚动、分页不被挤出屏幕
 * - 空状态区分「无数据 / 筛选无结果 / 无权限」，筛选无结果时提供重置按钮
 * - 大列表窗口化渲染（见下方 virtual 说明）：只渲染可见区附近的行 + 上下占位行
 *
 * @example
 * <DataTable title="订单" :data="rows" :loading="loading" :total="total"
 *            v-model:page="page" v-model:size="size"
 *            v-model:visible-columns="visibleColumns" :columns="columnOptions"
 *            :has-filters="hasFilters" @reset-columns="resetColumns"
 *            @change="onPageChange" @size-change="onSizeChange">
 *   <template #actions><el-button>新建</el-button></template>
 *   <template #toolbar><QueryBar ... /></template>
 *   <el-table-column ... />
 * </DataTable>
 */
const props = defineProps({
  title: { type: String, default: '' },
  data: { type: Array, default: () => [] },
  loading: { type: Boolean, default: false },
  rowKey: { type: [String, Function], default: undefined },
  treeProps: { type: Object, default: undefined },
  defaultExpandAll: { type: Boolean, default: false },
  /** null = 不分页（一次性列表） */
  total: { type: Number, default: null },
  /** 是否显示分页条：由视图按需决定；1000 行以内不必隐藏，也不启用虚拟滚动 */
  showPager: { type: Boolean, default: true },
  columns: { type: Array, default: () => [] },
  hasFilters: { type: Boolean, default: false },
  /** 手动指定空状态：no-data / no-result / no-permission */
  emptyReason: { type: String, default: '' },
  fit: { type: Boolean, default: true },
  /** 首次加载用骨架屏代替表格（保留菜单页原有体验） */
  skeleton: { type: Boolean, default: false },
  maxHeight: { type: [Number, String], default: undefined },
  showSummary: { type: Boolean, default: false },
  summaryMethod: { type: Function, default: undefined },
  rowClassName: { type: [String, Function], default: undefined },
  /**
   * 大列表窗口化渲染：只对「不分页（total=null）+ 非树形 + 无合计 + 行数 > virtualThreshold」
   * 的表格生效。满足这些条件时 el-table 的树展开/合计/分页语义都不存在，因此行为不变；
   * 其余表格（含所有分页列表）完全走原来的整表渲染，代码路径不变。
   */
  virtual: { type: Boolean, default: true },
  virtualThreshold: { type: Number, default: 120 },
  /** 实测行高失败时的兜底值 */
  virtualRowHeight: { type: Number, default: 48 },
})

const emit = defineEmits([
  'change',
  'size-change',
  'reset-columns',
  'reset-search',
  'selection-change',
])

const { t } = useI18n()
const visibleColumns = defineModel('visibleColumns', { type: Array, default: () => [] })
const pageModel = defineModel('page', { type: Number, default: 1 })
const sizeModel = defineModel('size', { type: Number, default: 10 })

const wrapperRef = ref(null)
const autoMaxHeight = ref(null)
const resolvedMaxHeight = computed(() => props.maxHeight ?? autoMaxHeight.value ?? undefined)

const reason = computed(() => {
  if (props.emptyReason) return props.emptyReason
  return props.hasFilters ? 'no-result' : 'no-data'
})
const emptyText = computed(() => t(reason.value === 'no-permission' ? 'common.noPermission' : reason.value === 'no-result' ? 'common.emptyFiltered' : 'common.noData'))
const emptyIcon = computed(() => (reason.value === 'no-result' ? Search : Document))

/* ---------------- 窗口化渲染 ---------------- */

const OVERSCAN = 6
const virtualReady = ref(false)
const scrollTop = ref(0)
const viewportHeight = ref(0)
const rowHeight = ref(props.virtualRowHeight)
let scroller = null
let scrollFrame = 0

const virtualCandidate = computed(() => props.virtual
  && !props.treeProps
  && !props.showSummary
  && props.total === null
  && props.data.length > props.virtualThreshold)

const windowRange = computed(() => computeWindow({
  total: props.data.length,
  scrollTop: scrollTop.value,
  viewportHeight: viewportHeight.value,
  rowHeight: rowHeight.value,
  overscan: OVERSCAN,
}))

const renderedRows = computed(() => {
  // 只有真正绑定到滚动容器后才切片：否则视口高度未知，可能只渲染出几行
  if (!virtualReady.value) return props.data
  const { start, end, topHeight, bottomHeight } = windowRange.value
  const rows = []
  if (topHeight > 0) rows.push({ __spacer: 'top', __spacerHeight: topHeight })
  for (let i = start; i < end; i += 1) rows.push(props.data[i])
  if (bottomHeight > 0) rows.push({ __spacer: 'bottom', __spacerHeight: bottomHeight })
  return rows
})

function findScroller() {
  const root = wrapperRef.value
  if (!root) return null
  return root.querySelector('.el-table__body-wrapper .el-scrollbar__wrap')
    || root.querySelector('.el-table__body-wrapper')
}

function measureRowHeight() {
  // 占位行会被撑到几千 px，必须排除，否则行高估算一路放大
  const sample = wrapperRef.value?.querySelector('.el-table__body-wrapper .el-table__row:not(.data-table__spacer)')
  const height = sample?.getBoundingClientRect?.().height
  if (height && height > 0) rowHeight.value = Math.round(height)
}

function onScroll() {
  if (scrollFrame) return
  scrollFrame = requestAnimationFrame(() => {
    scrollFrame = 0
    scrollTop.value = scroller ? scroller.scrollTop : 0
  })
}

function unbindScroller() {
  if (scroller) {
    scroller.removeEventListener('scroll', onScroll)
    scroller = null
  }
  if (scrollFrame) {
    cancelAnimationFrame(scrollFrame)
    scrollFrame = 0
  }
  virtualReady.value = false
}

function bindScroller() {
  unbindScroller()
  if (!virtualCandidate.value) return
  const element = findScroller()
  // 结构不符合预期（没有内部滚动容器）→ 退回整表渲染，宁可不虚拟化也不能少渲染行
  if (!element) return
  scroller = element
  viewportHeight.value = element.clientHeight || 0
  measureRowHeight()
  element.addEventListener('scroll', onScroll, { passive: true })
  virtualReady.value = true
}

function rowStyle({ row }) {
  return row && row.__spacer ? { height: `${row.__spacerHeight}px`, padding: '0' } : {}
}

function composeRowClassName(payload) {
  const custom = typeof props.rowClassName === 'function'
    ? props.rowClassName(payload)
    : props.rowClassName
  const spacer = payload?.row?.__spacer ? 'data-table__spacer' : ''
  return [spacer, custom].filter(Boolean).join(' ')
}

watch(virtualCandidate, () => nextTick(bindScroller))
watch(() => props.data.length, () => nextTick(() => {
  if (!virtualReady.value) return
  viewportHeight.value = scroller?.clientHeight || viewportHeight.value
  measureRowHeight()
}))

/* ---------------- 高度自适应 ---------------- */

function updateHeight() {
  if (!props.fit || props.maxHeight !== undefined) return
  const top = wrapperRef.value?.getBoundingClientRect().top
  if (top === undefined) return
  // 预留分页高度（约 44px）与卡片底部内边距
  const pagination = props.total === null ? 16 : 60
  autoMaxHeight.value = Math.max(220, Math.floor(window.innerHeight - top - pagination))
}

let observer = null
onMounted(async () => {
  await nextTick()
  updateHeight()
  await nextTick()
  bindScroller()
  // 侧栏折叠、窗口缩放都会改变可用高度
  window.addEventListener('resize', updateHeight)
  if (typeof ResizeObserver !== 'undefined' && wrapperRef.value) {
    observer = new ResizeObserver(updateHeight)
    observer.observe(wrapperRef.value.parentElement || wrapperRef.value)
  }
})

onBeforeUnmount(() => {
  window.removeEventListener('resize', updateHeight)
  observer?.disconnect()
  observer = null
  unbindScroller()
})

watch(() => [props.fit, props.total, props.loading], async () => {
  updateHeight()
  await nextTick()
  viewportHeight.value = scroller?.clientHeight || 0
  bindScroller()
})
</script>

<style scoped>
.data-table :deep(.el-card__body) {
  display: flex;
  flex-direction: column;
  min-width: 0;
}
.data-table--fit :deep(.el-card__body) {
  min-height: 0;
}
.data-table__toolbar {
  min-width: 0;
}
.data-table__empty {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 6px;
  padding: 18px 0;
  color: var(--app-text-muted);
  font-size: 13px;
}
.data-table__empty p {
  margin: 0;
}
/* 占位行只是滚动高度的“撑杆”：不描边、不响应 hover、不参与斑马纹 */
.data-table :deep(.el-table__row.data-table__spacer) {
  background: transparent !important;
}
.data-table :deep(.el-table__row.data-table__spacer > td) {
  padding: 0 !important;
  border-bottom: 0 !important;
  background: transparent !important;
}
.data-table :deep(.el-table__row.data-table__spacer:hover > td) {
  background: transparent !important;
}
</style>
