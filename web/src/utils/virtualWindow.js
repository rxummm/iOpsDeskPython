/**
 * 虚拟滚动的窗口计算（纯函数，便于单测）。
 *
 * 思路：用「上占位行 + 可见区 + 下占位行」撑出真实滚动高度，
 * 只把可见区附近的真实行交给 el-table 渲染，DOM 行数与列表长度解耦。
 *
 * @param {object} params
 * @param {number} params.total 数据总行数
 * @param {number} params.scrollTop 当前滚动距离（px）
 * @param {number} params.viewportHeight 可视区高度（px）
 * @param {number} params.rowHeight 单行高度（px，实测得到）
 * @param {number} [params.overscan] 上下额外多渲染的行数，减少快速滚动时的白屏
 * @returns {{start: number, end: number, topHeight: number, bottomHeight: number}}
 */
export function computeWindow({ total, scrollTop, viewportHeight, rowHeight, overscan = 6 }) {
  const row = Math.max(1, Number(rowHeight) || 1)
  const count = Math.max(0, Number(total) || 0)
  if (count === 0) {
    return { start: 0, end: 0, topHeight: 0, bottomHeight: 0 }
  }
  const offset = Math.max(0, Number(scrollTop) || 0)
  const viewport = Math.max(0, Number(viewportHeight) || 0)
  const firstVisible = Math.floor(offset / row)
  // +1 覆盖"正好卡在行边界"的情况，避免底部露出半行空白
  const visibleRows = Math.ceil(viewport / row) + 1
  const extra = Math.max(0, Number(overscan) || 0)
  const start = Math.max(0, Math.min(count - 1, firstVisible - extra))
  const end = Math.min(count, Math.max(start, firstVisible + visibleRows + extra))
  return {
    start,
    end,
    topHeight: start * row,
    bottomHeight: Math.max(0, (count - end) * row),
  }
}
