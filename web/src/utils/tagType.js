import { dictTagMap } from '../constants/dict'

/**
 * 统一状态标签映射，避免各页面重复写 el-tag type 判断。
 * 颜色来源统一收敛到 constants/dict.js，页面可按需继续引用这些常量。
 */
export const COMMON_STATUS_TAG_MAP = dictTagMap('COMMON_STATUS')
export const ORDER_STATUS_TAG_MAP = dictTagMap('ORDER_STATUS')
export const INVENTORY_STATUS_TAG_MAP = dictTagMap('INVENTORY_STATUS')
export const LOCATION_STATUS_TAG_MAP = dictTagMap('LOCATION_STATUS')
export const MENU_TYPE_TAG_MAP = dictTagMap('MENU_TYPE')
export const YES_NO_TAG_MAP = dictTagMap('YES_NO')

export function resolveTagType(value, map, fallback = 'info') {
  if (value === null || value === undefined) return fallback
  return map[String(value).toUpperCase()] || fallback
}
