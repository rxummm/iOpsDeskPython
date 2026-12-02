<template>
  <el-card shadow="never" class="chart-panel">
    <template #header>
      <div class="chart-panel__header">
        <span>{{ title }}</span>
        <span v-if="subtitle" class="chart-panel__subtitle">{{ subtitle }}</span>
      </div>
    </template>
    <div ref="chartRef" class="chart-panel__body" :style="{ height }" />
  </el-card>
</template>

<script setup>
import { onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { useTheme } from '../composables/useTheme'
import echarts, { chartColors, chartTextColor } from '../utils/echarts'

/**
 * ECharts 容器：负责初始化、选项更新、尺寸自适应与销毁。
 * option 由页面 computed 提供，切换语言/数据时自动重绘。
 * 明暗切换时重绘，否则 ECharts 默认深色文字在暗色卡片上不可读。
 */
const props = defineProps({
  title: { type: String, default: '' },
  subtitle: { type: String, default: '' },
  option: { type: Object, required: true },
  height: { type: String, default: '260px' },
})

const { isDark } = useTheme()

const chartRef = ref(null)
let chart = null
let observer = null

function withDefaults(option) {
  return {
    ...option,
    color: chartColors(),
    textStyle: { fontFamily: 'inherit', color: chartTextColor(), ...(option.textStyle || {}) },
  }
}

function render() {
  if (!chartRef.value) return
  if (!chart) chart = echarts.init(chartRef.value)
  chart.setOption(withDefaults(props.option), true)
}

onMounted(() => {
  render()
  observer = new ResizeObserver(() => chart?.resize())
  if (chartRef.value) observer.observe(chartRef.value)
})

watch(() => props.option, render, { deep: true })
watch(isDark, render, { flush: 'post' })

onBeforeUnmount(() => {
  observer?.disconnect()
  chart?.dispose()
  chart = null
})
</script>

<style scoped>
.chart-panel__header {
  display: flex;
  align-items: baseline;
  gap: 8px;
}
.chart-panel__subtitle {
  color: var(--app-text-muted);
  font-size: 12px;
}
.chart-panel__body {
  width: 100%;
}
</style>