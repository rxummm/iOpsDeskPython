<template>
  <span class="table-actions">
    <el-button
      v-for="action in actions"
      :key="action.key"
      link
      :type="action.type || 'primary'"
      size="small"
      :disabled="isDisabled(action)"
      :loading="isLoading(action)"
      @click.stop="trigger(action)"
    >
      {{ action.label }}
    </el-button>
  </span>
</template>

<script setup>
import { ref } from 'vue'

/**
 * 表格操作列按钮组。
 *
 * 统一 pending：
 * - 外部可用 action.loading(row) 或 pending=[...keys] 标记进行中；
 * - 内部会跟踪返回 Promise 的 onClick，Promise 结束前忽略同一按钮的重复点击。
 * 删除确认与成功后刷新由 useConfirmDelete 负责，不在按钮上再包 popconfirm。
 *
 * @example
 * const rowActions = computed(() => [
 *   { key: 'edit', label: t('common.edit'), onClick: handleEdit },
 *   { key: 'delete', label: t('common.delete'), type: 'danger',
 *     loading: (row) => removeLoading.value === row.id, onClick: confirmRemove },
 * ])
 */
const props = defineProps({
  row: { type: Object, required: true },
  actions: { type: Array, default: () => [] },
  /** 外部已经处于 pending 的动作 key，例如批量操作 */
  pending: { type: Array, default: () => [] },
})

const running = ref(new Set())

function isRunning(action) {
  return running.value.has(action.key)
}

function isLoading(action) {
  return isRunning(action) || props.pending.includes(action.key) || Boolean(action.loading?.(props.row))
}

function isDisabled(action) {
  return isLoading(action) || Boolean(action.disabled?.(props.row))
}

async function trigger(action) {
  if (isDisabled(action)) return
  const result = action.onClick?.(props.row)
  if (!result || typeof result.then !== 'function') return

  running.value.add(action.key)
  try {
    await result
  } finally {
    running.value.delete(action.key)
  }
}
</script>

<style scoped>
.table-actions {
  display: inline-flex;
  align-items: center;
  gap: 2px;
  flex-wrap: wrap;
}
</style>
