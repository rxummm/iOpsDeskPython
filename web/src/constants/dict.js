/**
 * 前端静态字典（参考 RXAS400ADM 的 useDict 思路）。
 *
 * 把原先分散在各页面的 el-select 选项、状态文案、标签颜色收敛到一处：
 * - 页面用 <DictSelect dict="ORDER_STATUS" /> 渲染下拉框
 * - 页面用 useDict('ORDER_STATUS').labelOf(v) 取文案
 * - utils/tagType.js 由本文件派生标签颜色映射，避免两套定义
 *
 * 当前项目的枚举是固定的业务状态，不依赖后端字典接口，因此字典放在前端常量里。
 */
export const DICTS = {
  /** 订单状态 */
  ORDER_STATUS: {
    items: [
      { value: 'PENDING', labelKey: 'dict.status.PENDING', tag: 'warning' },
      { value: 'PAID', labelKey: 'dict.status.PAID', tag: 'success' },
      { value: 'SHIPPED', labelKey: 'dict.status.SHIPPED', tag: 'primary' },
      { value: 'COMPLETED', labelKey: 'dict.status.COMPLETED', tag: 'success' },
      { value: 'CANCELLED', labelKey: 'dict.status.CANCELLED', tag: 'danger' },
    ],
  },

  /** 库存状态 */
  INVENTORY_STATUS: {
    items: [
      { value: 'NORMAL', labelKey: 'dict.status.NORMAL', tag: 'success' },
      { value: 'LOW', labelKey: 'dict.status.LOW', tag: 'warning' },
    ],
  },

  /** 库位状态 */
  LOCATION_STATUS: {
    items: [
      { value: 'ENABLED', labelKey: 'dict.status.ENABLED', tag: 'success' },
      { value: 'DISABLED', labelKey: 'dict.status.DISABLED', tag: 'info' },
    ],
  },

  /** 通用状态（监控页沿用，保持原有映射不丢失） */
  COMMON_STATUS: {
    items: [
      { value: 'ENABLED', labelKey: 'dict.status.ENABLED', tag: 'success' },
      { value: 'DISABLED', labelKey: 'dict.status.DISABLED', tag: 'info' },
      { value: 'NORMAL', labelKey: 'dict.status.NORMAL', tag: 'success' },
      { value: 'LOW', labelKey: 'dict.status.LOW', tag: 'warning' },
      { value: 'ONLINE', labelKey: 'dict.status.ONLINE', tag: 'success' },
      { value: 'OFFLINE', labelKey: 'dict.status.OFFLINE', tag: 'info' },
      { value: 'UP', labelKey: 'dict.status.UP', tag: 'success' },
      { value: 'WARN', labelKey: 'dict.status.WARN', tag: 'warning' },
      { value: 'ACTIVE', labelKey: 'dict.status.ACTIVE', tag: 'success' },
      { value: 'HOLD', labelKey: 'dict.status.HOLD', tag: 'warning' },
      { value: 'COMPLETE', labelKey: 'dict.status.COMPLETE', tag: 'info' },
      { value: 'CANCELLED', labelKey: 'dict.status.CANCELLED', tag: 'danger' },
    ],
  },

  /** 菜单类型 */
  MENU_TYPE: {
    items: [
      { value: 'DIR', labelKey: 'dict.menuType.DIR', tag: 'warning' },
      { value: 'MENU', labelKey: 'dict.menuType.MENU', tag: 'primary' },
    ],
  },

  /** 超级管理员主体类型 */
  ADMIN_TYPE: {
    items: [
      { value: 'USER', labelKey: 'dict.adminType.USER', tag: 'primary' },
      { value: 'GROUP', labelKey: 'dict.adminType.GROUP', tag: 'warning' },
    ],
  },

  /** 是 / 否 */
  YES_NO: {
    items: [
      { value: 'YES', labelKey: 'dict.yesNo.YES', tag: 'success' },
      { value: 'NO', labelKey: 'dict.yesNo.NO', tag: 'info' },
    ],
  },
}

export function getDict(name) {
  return DICTS[name] || { items: [] }
}

/** 由字典派生 { VALUE: tagType }，供 StatusTag 之类的组件使用 */
export function dictTagMap(name) {
  return Object.fromEntries(getDict(name).items.map((item) => [item.value, item.tag]))
}
