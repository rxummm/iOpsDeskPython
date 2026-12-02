import DOMPurify from 'dompurify'

/**
 * 富文本客户端二次清洗（N-07）。
 * 服务端 JsoupSanitizer 是第一道防线；这里在 v-html 渲染前再清洗一次，
 * 防止历史脏数据 / 备用接口 / 服务端白名单调整形成存储型 XSS。
 * 只保留 HTML 子集，移除 script、on* 事件属性、javascript: 链接等。
 */
export function sanitizeHtml(html) {
  if (html == null || html === '') return ''
  return DOMPurify.sanitize(String(html), { USE_PROFILES: { html: true } })
}
