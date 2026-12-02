import { ref, watch } from 'vue'
import { STORAGE_KEYS } from '../constants/storageKeys'
import { readJson, writeJson } from '../utils/storage'

/**
 * 表格列显隐 + localStorage 持久化。
 * 空数组视为「未配置过」，回退默认全部可见。
 */
export function useColumnSettings(tableKey, defaultColumns) {
  const storageKey = STORAGE_KEYS.columnPrefix + tableKey

  function load() {
    const saved = readJson(storageKey, null)
    return Array.isArray(saved) && saved.length ? saved : [...defaultColumns]
  }

  const visible = ref(load())
  watch(visible, (value) => writeJson(storageKey, value), { deep: true })

  const isVisible = (key) => visible.value.includes(key)
  const reset = () => {
    visible.value = [...defaultColumns]
  }

  return { visible, isVisible, reset }
}