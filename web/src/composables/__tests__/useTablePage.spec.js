import { describe, expect, it, vi } from 'vitest'
import { useTablePage } from '../useTablePage'
import { flush, withSetup } from './helpers'

function mountTablePage(overrides = {}) {
  const fetchApi = vi.fn().mockResolvedValue({ data: { records: [{ id: 1 }], total: 1 } })
  const { result } = withSetup(() =>
    useTablePage({
      fetchApi,
      defaultParams: () => ({ keyword: '', status: '' }),
      ...overrides,
    }),
  )
  return { fetchApi, result }
}

describe('useTablePage', () => {
  it('加载后写入 rows/total，并剔除空参数', async () => {
    const { fetchApi, result } = mountTablePage()
    await flush()

    expect(result.rows.value).toEqual([{ id: 1 }])
    expect(result.total.value).toBe(1)
    expect(fetchApi).toHaveBeenCalledWith({ page: 1, size: 1000 })
    expect(result.hasFilters.value).toBe(false)
  })

  it('search 回到第一页并带上筛选参数', async () => {
    const { fetchApi, result } = mountTablePage()
    await flush()

    result.page.value = 3
    result.params.status = 'PAID'
    await result.search()

    expect(result.page.value).toBe(1)
    expect(fetchApi).toHaveBeenLastCalledWith({ page: 1, size: 1000, status: 'PAID' })
    expect(result.hasFilters.value).toBe(true)
  })

  it('resetSearch 清空默认参数之外临时新增的键', async () => {
    const { result } = mountTablePage()
    await flush()

    result.params.customerName = 'ACME'
    await result.resetSearch()

    expect('customerName' in result.params).toBe(false)
    expect(result.params.keyword).toBe('')
    expect(result.page.value).toBe(1)
  })

  it('请求失败时清空列表并返回 null', async () => {
    const fetchApi = vi.fn().mockRejectedValue(new Error('boom'))
    const { result } = withSetup(() =>
      useTablePage({ fetchApi, defaultParams: () => ({}) }),
    )
    await flush()

    expect(result.rows.value).toEqual([])
    expect(result.total.value).toBe(0)
    const loaded = await result.load()
    expect(loaded).toBeNull()
    expect(result.loading.value).toBe(false)
  })
})
