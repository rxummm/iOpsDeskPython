import { computed } from 'vue'
import { useI18n } from 'vue-i18n'
import { getDict } from '../constants/dict'

/**
 * 字典读取：把常量字典转成下拉选项 / 文案。
 *
 * @example
 * const { options, labelOf } = useDict('ORDER_STATUS')
 * <DictSelect dict="ORDER_STATUS" v-model="params.status" />
 */
export function useDict(name) {
  const { t, te } = useI18n()
  const dict = getDict(name)

  const options = computed(() =>
    dict.items.map((item) => ({
      value: item.value,
      label: te(item.labelKey) ? t(item.labelKey) : item.value,
    })),
  )

  /** 值 → 展示文案（未知值原样返回，避免出现空白） */
  function labelOf(value) {
    const item = options.value.find((option) => option.value === value)
    return item ? item.label : value ?? ''
  }

  return { options, labelOf }
}
