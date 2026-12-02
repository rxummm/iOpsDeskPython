import { describe, expect, it, vi } from 'vitest'
import { ElMessageBox } from 'element-plus'
import { useConfirmDelete } from '../useConfirmDelete'
import { flush, withSetup } from './helpers'

vi.mock('element-plus', () => ({
  ElMessage: { success: vi.fn(), error: vi.fn() },
  ElMessageBox: { confirm: vi.fn() },
}))

function mountDelete(overrides = {}) {
  const deleteApi = vi.fn().mockResolvedValue(undefined)
  const onSuccess = vi.fn().mockResolvedValue(undefined)
  const { result } = withSetup(() =>
    useConfirmDelete({
      deleteApi,
      confirmMessage: (row) => `delete ${row.id}?`,
      onSuccess,
      ...overrides,
    }),
  )
  return { result, deleteApi, onSuccess }
}

describe('useConfirmDelete', () => {
  it('确认后在请求期间标记行级 loading，完成后清空', async () => {
    ElMessageBox.confirm.mockResolvedValue('confirm')
    let resolveDelete
    const deleteApi = vi.fn(() => new Promise((resolve) => { resolveDelete = resolve }))
    const { result } = mountDelete({ deleteApi })

    const pending = result.confirmRemove({ id: 5 })
    await flush()
    expect(result.removeLoading.value).toBe(5)

    resolveDelete()
    await expect(pending).resolves.toBe(true)
    expect(result.removeLoading.value).toBeNull()
  })

  it('取消确认不会调用删除接口', async () => {
    ElMessageBox.confirm.mockRejectedValue(new Error('cancel'))
    const { result, deleteApi } = mountDelete()

    await expect(result.confirmRemove({ id: 1 })).resolves.toBe(false)
    expect(deleteApi).not.toHaveBeenCalled()
  })

  it('请求进行中重复删除会被忽略', async () => {
    ElMessageBox.confirm.mockResolvedValue('confirm')
    let resolveDelete
    const deleteApi = vi.fn(() => new Promise((resolve) => { resolveDelete = resolve }))
    const { result } = mountDelete({ deleteApi })

    const first = result.confirmRemove({ id: 2 })
    await flush()
    const second = await result.confirmRemove({ id: 3 })

    expect(second).toBe(false)
    expect(deleteApi).toHaveBeenCalledTimes(1)

    resolveDelete()
    await first
  })

  it('onSuccess 抛错不影响删除成功的返回值', async () => {
    ElMessageBox.confirm.mockResolvedValue('confirm')
    const onSuccess = vi.fn().mockRejectedValue(new Error('refresh failed'))
    const { result } = mountDelete({ onSuccess })

    await expect(result.confirmRemove({ id: 9 })).resolves.toBe(true)
    expect(result.removeLoading.value).toBeNull()
  })
})
