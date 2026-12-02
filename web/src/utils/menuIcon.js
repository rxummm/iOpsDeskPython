import {
  HomeFilled, QuestionFilled, InfoFilled, Folder, Document, Box, Location,
  DataAnalysis, Wallet, Monitor, Cpu, TrendCharts, Message, Setting, DataBoard,
} from '@element-plus/icons-vue'

const ICONS = {
  Home: HomeFilled,
  HomeFilled,
  QuestionFilled,
  InfoFilled,
  Folder,
  Document,
  Box,
  Location,
  DataAnalysis,
  Wallet,
  Monitor,
  Cpu,
  TrendCharts,
  Message,
  Setting,
  DataBoard,
}

/** 后端 MENU_PERMISSION.ICON 存组件名，未配置或未知时返回 null */
export function resolveMenuIcon(name) {
  if (!name) return null
  return ICONS[name] || null
}

/** 供菜单管理的图标选择器使用 */
export const MENU_ICON_OPTIONS = Object.keys(ICONS).map((name) => ({ name, component: ICONS[name] }))
