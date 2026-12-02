/**
 * 全局 DOM 自定义事件名统一在此登记，避免各处手写字符串导致监听与派发对不上。
 */
export const APP_EVENTS = {
  SERVER_CHANGED: 'iopsdesk:server-changed',
}