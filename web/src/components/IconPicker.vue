<template>
  <el-popover placement="bottom-start" :width="300" trigger="click">
    <template #reference>
      <el-input :model-value="modelValue" readonly :placeholder="t('iconPicker.placeholder')" @click="() => {}" />
    </template>
    <div class="icon-grid">
      <button
        v-for="opt in options"
        :key="opt.name"
        type="button"
        class="icon-cell"
        :class="{ active: opt.name === modelValue }"
        :title="opt.name"
        @click="emit('update:modelValue', opt.name)"
      >
        <el-icon :size="18"><component :is="opt.component" /></el-icon>
      </button>
    </div>
    <div class="icon-clear">
      <el-button link type="danger" size="small" @click="emit('update:modelValue', '')">{{ t('iconPicker.clear') }}</el-button>
    </div>
  </el-popover>
</template>

<script setup>
import { useI18n } from 'vue-i18n'
import { MENU_ICON_OPTIONS as options } from '../utils/menuIcon'

defineProps({ modelValue: { type: String, default: '' } })
const emit = defineEmits(['update:modelValue'])
const { t } = useI18n()
</script>

<style scoped>
.icon-grid { display: grid; grid-template-columns: repeat(6, 1fr); gap: 4px; max-height: 240px; overflow: auto; }
.icon-cell {
  width: 38px; height: 38px; display: flex; align-items: center; justify-content: center;
  border: 1px solid var(--app-border); border-radius: 4px; background: var(--app-card-bg);
  color: var(--app-text-secondary); cursor: pointer;
}
.icon-cell:hover, .icon-cell.active { color: var(--app-primary); border-color: var(--app-primary); }
.icon-clear { margin-top: 8px; text-align: right; }
</style>