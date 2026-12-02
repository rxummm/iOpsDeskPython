import { describe, expect, it } from 'vitest'
import { computeWindow } from '../virtualWindow'

describe('computeWindow', () => {
  it('列表不足一屏时全部渲染，不产生占位', () => {
    const win = computeWindow({ total: 10, scrollTop: 0, viewportHeight: 400, rowHeight: 40 })

    expect(win.start).toBe(0)
    expect(win.end).toBe(10)
    expect(win.topHeight).toBe(0)
    expect(win.bottomHeight).toBe(0)
  })

  it('滚动到中部时按实测行高留出上下占位', () => {
    // 1000 行 × 40px；滚动 4000px → 首行 index 100，可视 400px → 11 行，overscan 5
    const win = computeWindow({
      total: 1000, scrollTop: 4000, viewportHeight: 400, rowHeight: 40, overscan: 5,
    })

    expect(win.start).toBe(95)
    expect(win.end).toBe(116)
    expect(win.topHeight).toBe(95 * 40)
    expect(win.bottomHeight).toBe((1000 - 116) * 40)
  })

  it('滚动到底部时 end 不超过总行数', () => {
    const win = computeWindow({
      total: 200, scrollTop: 999999, viewportHeight: 400, rowHeight: 40, overscan: 5,
    })

    expect(win.end).toBe(200)
    expect(win.bottomHeight).toBe(0)
    expect(win.start).toBeGreaterThan(150)
  })

  it('空数据与非法参数不会产生负高度', () => {
    expect(computeWindow({ total: 0, scrollTop: 0, viewportHeight: 0, rowHeight: 0 }))
      .toEqual({ start: 0, end: 0, topHeight: 0, bottomHeight: 0 })

    const win = computeWindow({ total: 5, scrollTop: -100, viewportHeight: -10, rowHeight: 0 })
    expect(win.start).toBe(0)
    expect(win.topHeight).toBe(0)
    expect(win.bottomHeight).toBeGreaterThanOrEqual(0)
  })
})
