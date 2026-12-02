import { describe, expect, it, vi } from 'vitest'
import { useFormDialog } from '../useFormDialog'
import { flush, withSetup } from './helpers'

vi.mock('element-plus', () => ({
  ElMessage: { success: vi.fn(), error: vi.fn() },
}))

function mountFormDialog(overrides = {}) {
  const save = vi.fn().mockResolvedValue(undefined)
  const onSuccess = vi.fn().mockResolvedValue(undefined)
  const { result } = withSetup(() =>
    useFormDialog({
      createEmpty: () => ({ id: null, name: '' }),
      toEditForm: (row) => ({ id: row.id, name: row.name }),
      save,
      onSuccess,
      createTitleKey: 'common.create',
      editTitleKey: 'common.edit',
      ...overrides,
    }),
  )
  return { result, save, onSuccess }
}

describe('useFormDialog', () => {
  it('openEdit 映射表单并切换标题', async () => {
    const { result } = mountFormDialog()
    await result.openEdit({ id: 7, name: 'A', ignored: true })

    expect(result.form.value).toEqual({ id: 7, name: 'A' })
    expect(result.isEdit.value).toBe(true)
    expect(result.title.value).toBe('编辑')
  })

  it('submit 调用 save、关闭弹窗并刷新', async () => {
    const { result, save, onSuccess } = mountFormDialog()
    await result.openCreate()
    result.form.value.name = 'NEW'

    const ok = await result.submit()

    expect(ok).toBe(true)
    expect(save).toHaveBeenCalledWith({ mode: 'create', form: { id: null, name: 'NEW' } })
    expect(result.visible.value).toBe(false)
    expect(onSuccess).toHaveBeenCalled()
  })

  it('onSuccess 抛错不影响保存成功的返回值', async () => {
    const onSuccess = vi.fn().mockRejectedValue(new Error('refresh failed'))
    const { result, save } = mountFormDialog({ onSuccess })
    await result.openCreate()

    await expect(result.submit()).resolves.toBe(true)
    expect(save).toHaveBeenCalled()
    expect(result.visible.value).toBe(false)
  })

  it('保存进行中重复提交会被忽略', async () => {
    let resolveSave
    const save = vi.fn(() => new Promise((resolve) => { resolveSave = resolve }))
    const { result } = mountFormDialog({ save })
    await result.openCreate()

    const first = result.submit()
    await flush()
    const second = await result.submit()

    expect(second).toBe(false)
    expect(save).toHaveBeenCalledTimes(1)

    resolveSave()
    await expect(first).resolves.toBe(true)
  })
})
