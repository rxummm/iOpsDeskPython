import { ref } from 'vue'
import { useI18n } from 'vue-i18n'
import { ElMessage, ElMessageBox } from 'element-plus'
import { showError } from '../utils/response'

/**
 * 删除确认 + 行级 loading + 提示（参考 RXAS400ADM 的 useConfirmDelete）。
 *
 * @example
 * const { removeLoading, confirmRemove } = useConfirmDelete({
 *   deleteApi: (row) => deleteOrder(row.orderId),
 *   confirmMessage: (row) => `确定删除订单 ${row.orderId} 吗？`,
 *   onSuccess: () => load(),
 * })
 */
export function useConfirmDelete({ deleteApi, onSuccess, confirmMessage, idField = 'id' }) {
  const { t } = useI18n()
  const removeLoading = ref(null)

  async function confirmRemove(row) {
    if (removeLoading.value !== null) return false

    const message =
      typeof confirmMessage === 'function'
        ? confirmMessage(row)
        : confirmMessage || t('common.confirmDelete')

    try {
      await ElMessageBox.confirm(message, t('common.confirm'), { type: 'warning' })
    } catch (_) {
      return false // 用户取消
    }

    const key = row?.[idField]
    if (typeof key === 'string' || typeof key === 'number') {
      removeLoading.value = key
    }

    try {
      await deleteApi(row)
    } catch (error) {
      showError(error, 'common.deleteFailed')
      return false
    } finally {
      removeLoading.value = null
    }

    ElMessage.success(t('common.deleteSuccess'))
    try {
      await onSuccess?.(row)
    } catch (_) {
      // 删除已成功；刷新失败由调用方的加载逻辑提示
    }
    return true
  }

  return { removeLoading, confirmRemove }
}