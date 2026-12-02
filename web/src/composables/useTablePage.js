import { computed, onMounted, onUnmounted, reactive, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { showError, unwrap } from '../utils/response'

/** 去掉空筛选条件，避免把 ?status= 这类空参数发给后端（导出等非表格请求也要复用） */
export function cleanParams(params) {
  const result = {}
  for (const [key, value] of Object.entries(params)) {
    if (value === '' || value === null || value === undefined) continue
    result[key] = value
  }
  return result
}

/**
 * URL query 值的上限：筛选值写进地址栏后会被浏览器、代理、日志原样保存，
 * 过长的值既撑爆 URL 长度限制，也可能把敏感/无意义内容留在历史记录里（P1-2）。
 */
const MAX_QUERY_VALUE_LENGTH = 120

/**
 * 只接受标量筛选值。
 * `?status=a&status=b` 会解析成数组、`?filter[x]=1` 会解析成对象，
 * 直接回填到筛选器会变成 [object Object] 或数组，所以统一取最后一个标量并截断。
 */
function scalarOf(value) {
  const raw = Array.isArray(value) ? value[value.length - 1] : value
  if (typeof raw !== 'string' && typeof raw !== 'number' && typeof raw !== 'boolean') return null
  const text = String(raw).trim()
  return text ? text.slice(0, MAX_QUERY_VALUE_LENGTH) : null
}

/**
 * 通用表格分页状态。
 *
 * @example
 * const { rows, total, loading, params, page, size, hasFilters,
 *         search, resetSearch, onPageChange, onSizeChange } = useTablePage({
 *   fetchApi: (query) => getOrders(query),
 *   defaultParams: () => ({ customerName: '', status: '' }),
 *   syncQuery: true, // 把 page/size/筛选写进 URL，刷新/分享/返回不丢状态
 * })
 */
export function useTablePage({ fetchApi, defaultSize = 1000, defaultParams = () => ({}), syncQuery = false }) {
  const route = syncQuery ? useRoute() : null
  const router = syncQuery ? useRouter() : null

  const initialParams = defaultParams()
  // 白名单：只有 defaultParams 声明的键才允许从 URL 读、往 URL 写（P1-2）
  const filterKeys = Object.keys(initialParams)

  if (route) {
    for (const key of filterKeys) {
      const value = scalarOf(route.query[key])
      if (value !== null) initialParams[key] = value
    }
  }

  const params = reactive(initialParams)
  const page = ref(route ? Math.max(1, Number(route.query.page) || 1) : 1)
  const size = ref(route ? Math.max(1, Number(route.query.size) || defaultSize) : defaultSize)
  const rows = ref([])
  const total = ref(0)
  const loading = ref(false)

  const hasFilters = computed(() =>
    Object.values(params).some((value) => value !== '' && value !== null && value !== undefined),
  )

  // 快速改筛选/翻页时旧请求可能后返回：用序号丢弃过期响应，避免表格显示上一批条件的数据
  let requestSeq = 0

  async function load(extra = {}) {
    const seq = ++requestSeq
    loading.value = true
    try {
      const response = await fetchApi({
        page: page.value,
        size: size.value,
        ...cleanParams(params),
        ...extra,
      })
      if (seq !== requestSeq) return null
      const data = unwrap(response) ?? {}
      const records = Array.isArray(data) ? data : data.records
      rows.value = Array.isArray(records) ? records : []
      total.value = Array.isArray(data) ? data.length : Number(data.total) || 0
      return data
    } catch (error) {
      if (seq === requestSeq) {
        rows.value = []
        total.value = 0
        showError(error, 'common.loadFailed')
      }
      return null
    } finally {
      if (seq === requestSeq) loading.value = false
    }
  }

  /** 查询：重置到第一页再请求 */
  function search() {
    page.value = 1
    return load()
  }

  /** 重置：清空全部筛选条件（含临时新增的键）并强制回后端 */
  function resetSearch() {
    for (const key of Object.keys(params)) delete params[key]
    Object.assign(params, defaultParams())
    page.value = 1
    return load()
  }

  /** AppPagination 已通过 v-model:current 同步页码，参数仅作兜底 */
  function onPageChange(value) {
    if (typeof value === 'number') page.value = value
    return load()
  }

  function onSizeChange(value) {
    size.value = value
    page.value = 1
    return load()
  }

  if (route && router) {
    // 筛选框每敲一个字符都会改动 params，直接同步等于每次按键都 router.replace 一次；
    // 300ms 合并一次，地址栏最终状态不变，但不再产生成串的导航与路由 watcher 开销。
    const URL_SYNC_DELAY = 300
    let urlSyncTimer = null

    const writeQuery = () => {
      // 保留非筛选类 query（如 server），只覆盖本表格声明的键
      const preserved = Object.fromEntries(
        Object.entries(route.query).filter(([key]) => !filterKeys.includes(key) && key !== 'page' && key !== 'size'),
      )
      const query = { ...preserved }
      // 只写白名单内的非空筛选值，且统一转成截断后的字符串
      for (const key of filterKeys) {
        const value = scalarOf(params[key])
        if (value !== null) query[key] = value
      }
      if (page.value > 1) query.page = String(page.value)
      if (size.value !== defaultSize) query.size = String(size.value)
      router.replace({ query }).catch(() => {})
    }

    watch(
      [() => ({ ...params }), page, size],
      () => {
        if (urlSyncTimer) clearTimeout(urlSyncTimer)
        urlSyncTimer = setTimeout(() => {
          urlSyncTimer = null
          writeQuery()
        }, URL_SYNC_DELAY)
      },
      { deep: true },
    )

    onUnmounted(() => {
      if (urlSyncTimer) clearTimeout(urlSyncTimer)
    })
  }

  onMounted(load)

  return {
    rows,
    total,
    loading,
    params,
    page,
    size,
    hasFilters,
    load,
    search,
    resetSearch,
    onPageChange,
    onSizeChange,
  }
}