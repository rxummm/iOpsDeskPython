<template>
  <span class="time-text" :title="absolute">{{ text }}</span>
</template>

<script setup>
import { computed, onBeforeUnmount, ref } from 'vue'
import { useI18n } from 'vue-i18n'
import { formatDateTime } from '../utils/datetime'

/**
 * 时间展示的唯一入口：表格列、通知、只读详情都用它，避免各处再写 formatter。
 *
 * value 是后端按 DISPLAY_TIMEZONE 换算后的「无时区」字符串：
 * relative 模式按浏览器本地时区解析（与全站时间列的展示口径一致），
 * 只用于「刚发生多久」这类弱精度场景，绝对时间仍在 title 里可查。
 */
const props = defineProps({
  value: { type: [String, Number, Date], default: null },
  relative: { type: Boolean, default: false },
  placeholder: { type: String, default: '-' },
})

const { locale } = useI18n()
const absolute = computed(() => formatDateTime(props.value, props.placeholder))

// 相对时间需要随页面停留刷新（30 秒足够，不跟轮询耦合）
const tick = ref(Date.now())
let timer = null
if (props.relative) {
  timer = setInterval(() => {
    tick.value = Date.now()
  }, 30000)
}
onBeforeUnmount(() => {
  if (timer) clearInterval(timer)
})

const text = computed(() => {
  if (!props.relative) return absolute.value
  if (props.value === null || props.value === undefined || props.value === '') {
    return props.placeholder
  }
  const raw = String(props.value)
  const time = new Date(raw.includes('T') ? raw : raw.replace(' ', 'T')).getTime()
  if (Number.isNaN(time)) return absolute.value
  // tick 只负责触发重算，基准必须取当前时间：否则手动刷新后新值会用旧快照做差，
  // 显示成「17 秒钟后」这种未来时间。
  const nowMs = Math.max(tick.value || 0, Date.now())
  const diffSeconds = Math.round((time - nowMs) / 1000)
  return relativeText(diffSeconds) || absolute.value
})

function relativeText(diffSeconds) {
  const abs = Math.abs(diffSeconds)
  if (abs > 30 * 86400) return '' // 超过 30 天没有「相对」价值，退回绝对时间
  let unit = 'second'
  let value = diffSeconds
  if (abs >= 86400) {
    unit = 'day'
    value = Math.round(diffSeconds / 86400)
  } else if (abs >= 3600) {
    unit = 'hour'
    value = Math.round(diffSeconds / 3600)
  } else if (abs >= 60) {
    unit = 'minute'
    value = Math.round(diffSeconds / 60)
  }
  try {
    return new Intl.RelativeTimeFormat(locale.value || 'zh-CN', { numeric: 'auto' }).format(value, unit)
  } catch (_) {
    return ''
  }
}
</script>

<style scoped>
.time-text {
  white-space: nowrap;
}
</style>
