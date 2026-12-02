<template>
  <el-select
    :model-value="modelValue"
    :placeholder="placeholder || t('common.pleaseSelect')"
    :clearable="clearable"
    :filterable="filterable"
    :allow-create="allowCreate"
    @update:model-value="emit('update:modelValue', $event)"
  >
    <el-option
      v-for="item in options"
      :key="item.value"
      :label="item.label"
      :value="item.value"
    />
  </el-select>
</template>

<script setup>
import { useI18n } from 'vue-i18n'
import { useDict } from '../composables/useDict'

/**
 * 字典下拉框：选项来自 constants/dict.js，页面不再各自硬编码 el-option。
 * 其余属性（style / size / class）直接透传到 el-select。
 *
 * @example
 * <DictSelect v-model="params.status" dict="ORDER_STATUS" style="width: 160px" />
 */
const props = defineProps({
  dict: { type: String, required: true },
  modelValue: { type: [String, Number], default: '' },
  placeholder: { type: String, default: '' },
  clearable: { type: Boolean, default: true },
  filterable: { type: Boolean, default: false },
  allowCreate: { type: Boolean, default: false },
})

const emit = defineEmits(['update:modelValue'])
const { t } = useI18n()
const { options } = useDict(props.dict)
</script>
