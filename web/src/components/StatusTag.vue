<template>
  <el-tag :type="resolved" :size="size" :effect="effect">{{ display }}</el-tag>
</template>

<script setup>
import { computed } from 'vue'
import { resolveTagType } from '../utils/tagType'

const props = defineProps({
  value: { type: [String, Number, Boolean], default: '' },
  map: { type: Object, default: () => ({}) },
  fallback: { type: String, default: 'info' },
  size: { type: String, default: 'small' },
  effect: { type: String, default: 'light' },
  label: { type: String, default: '' },
})

const resolved = computed(() => resolveTagType(props.value, props.map, props.fallback))
const display = computed(() => props.label || String(props.value))
</script>
