import { describe, expect, it } from 'vitest'
import { sanitizeHtml } from '../sanitizeHtml'

describe('sanitizeHtml (N-07)', () => {
  it('移除 script 与事件属性，保留安全标签', () => {
    const dirty = '<p onclick="alert(1)">安全内容<script>alert(2)</script></p><a href="javascript:alert(3)">链接</a>'
    const clean = sanitizeHtml(dirty)
    expect(clean).not.toContain('<script')
    expect(clean).not.toContain('onclick')
    expect(clean).not.toContain('javascript:')
    expect(clean).toContain('安全内容')
    expect(clean).toContain('<p>')
  })

  it('空值返回空串', () => {
    expect(sanitizeHtml(null)).toBe('')
    expect(sanitizeHtml('')).toBe('')
  })
})
