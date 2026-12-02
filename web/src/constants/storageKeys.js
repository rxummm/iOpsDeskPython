/**
 * localStorage 键统一登记处。
 * 原先散落在 i18n / 主题 / 标签页 / 列设置 / 布局里各写一遍字面量，
 * 改名或迁移时极易漏改，集中到这里后只有一处需要维护。
 */
export const STORAGE_KEYS = {
  locale: 'iopsdesk-locale',
  collapsed: 'iopsdesk-collapsed',
  visitedViews: 'iopsdesk-visited-views',
  theme: 'iopsdesk-theme',
  themeColor: 'iopsdesk-theme-color',
  /** 列显隐按表格维度分开存，完整键为 columnPrefix + tableKey */
  columnPrefix: 'iopsdesk-columns-',
}