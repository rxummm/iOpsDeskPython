<template>
  <el-popover placement="bottom-end" :width="200" trigger="click">
    <template #reference>
      <el-button size="small"><el-icon><Grid /></el-icon>{{ t('common.columns') }}</el-button>
    </template>
    <div class="column-settings">
      <div v-for="col in columns" :key="col.key" class="column-item">
        <el-checkbox
          :model-value="modelValue.includes(col.key)"
          :disabled="modelValue.length === 1 && modelValue.includes(col.key)"
          @change="(checked) => emit('update:modelValue', toggleValue(col.key, checked))"
        >
          {{ col.label }}
        </el-checkbox>
      </div>
      <el-button link type="primary" size="small" @click="emit('reset')">{{ t('common.reset') }}</el-button>
    </div>
  </el-popover>
</template>

<script setup>
import { Grid } from '@element-plus/icons-vue'
import { useI18n } from 'vue-i18n'

const props = defineProps({
  columns: { type: Array, required: true },
  modelValue: { type: Array, required: true },
})
const emit = defineEmits(['update:modelValue', 'reset'])
const { t } = useI18n()

function toggleValue(key, checked) {
  const next = [...props.modelValue]
  if (checked && !next.includes(key)) next.push(key)
  if (!checked) {
    const index = next.indexOf(key)
    if (index >= 0) next.splice(index, 1)
  }
  return next
}
</script>

<style scoped>
.column-settings { display: flex; flex-direction: column; gap: 6px; }
.column-item { display: flex; align-items: center; }
</style>
