/**
 * 后端返回的时间是「已按 DISPLAY_TIMEZONE 换算过的 ISO 字符串」，形如 2026-11-29T02:14:30。
 * 直接渲染会带一个 T；统一在这里转成 "YYYY-MM-DD HH:mm:ss"。
 *
 * 表格/通知等展示位置用 <TimeText>（支持相对时间），
 * 这里保留给需要纯文本的场景（导出文件名、拼接文案等）。
 */
export function formatDateTime(value, placeholder = '-') {
  if (value === null || value === undefined || value === '') return placeholder
  if (value instanceof Date) {
    const pad = (n) => String(n).padStart(2, '0')
    return (
      `${value.getFullYear()}-${pad(value.getMonth() + 1)}-${pad(value.getDate())} ` +
      `${pad(value.getHours())}:${pad(value.getMinutes())}:${pad(value.getSeconds())}`
    )
  }
  const text = String(value).replace('T', ' ').trim()
  return text ? text.slice(0, 19) : placeholder
}
