import { beforeEach, describe, expect, it } from 'vitest'
import { nextTick } from 'vue'
import { useColumnSettings } from '../useColumnSettings'

describe('useColumnSettings', () => {
  beforeEach(() => {
    localStorage.clear()
  })

  it('首次使用返回全部默认列', () => {
    const { visible, isVisible } = useColumnSettings('demo', ['a', 'b', 'c'])

    expect(visible.value).toEqual(['a', 'b', 'c'])
    expect(isVisible('b')).toBe(true)
    expect(isVisible('x')).toBe(false)
  })

  it('变更后写入 localStorage，重新初始化时读取', async () => {
    const first = useColumnSettings('demo', ['a', 'b'])
    first.visible.value = ['a']
    await nextTick()

    expect(JSON.parse(localStorage.getItem('iopsdesk-columns-demo'))).toEqual(['a'])

    const second = useColumnSettings('demo', ['a', 'b'])
    expect(second.visible.value).toEqual(['a'])
    expect(second.isVisible('b')).toBe(false)
  })

  it('reset 恢复默认列', async () => {
    const { visible, reset } = useColumnSettings('demo', ['a', 'b'])
    visible.value = ['a']
    await nextTick()

    reset()
    await nextTick()

    expect(visible.value).toEqual(['a', 'b'])
    expect(JSON.parse(localStorage.getItem('iopsdesk-columns-demo'))).toEqual(['a', 'b'])
  })
})
