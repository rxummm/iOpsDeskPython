/**
 * ECharts 按需引入（只注册示例页/后续页面会用到的图表与组件）。
 * 新增图表类型时在这里补 import 与 echarts.use 即可，避免全量包。
 */
import * as echarts from 'echarts/core'
import { BarChart, GaugeChart, LineChart, PieChart } from 'echarts/charts'
import {
  GridComponent,
  LegendComponent,
  TitleComponent,
  TooltipComponent,
} from 'echarts/components'
import { CanvasRenderer } from 'echarts/renderers'

echarts.use([
  LineChart,
  BarChart,
  PieChart,
  GaugeChart,
  GridComponent,
  LegendComponent,
  TitleComponent,
  TooltipComponent,
  CanvasRenderer,
])

/** 图表统一配色：从语义变量读取，跟随主色与明暗主题切换 */
export function chartColors() {
  const root = getComputedStyle(document.documentElement)
  const read = (name, fallback) => root.getPropertyValue(name).trim() || fallback
  return [
    read('--app-primary', '#409eff'),
    read('--app-success', '#67c23a'),
    read('--app-warning', '#e6a23c'),
    read('--app-danger', '#f56c6c'),
    read('--app-info', '#909399'),
    '#9b59b6',
  ]
}

/** 图表文字颜色：暗色主题下必须换成浅色，否则 ECharts 默认深灰在深底上不可读 */
export function chartTextColor() {
  return getComputedStyle(document.documentElement).getPropertyValue('--app-text').trim() || '#303133'
}

export default echarts