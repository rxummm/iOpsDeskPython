import { computed, nextTick, ref, toRaw } from 'vue'
import { useI18n } from 'vue-i18n'
import { ElMessage } from 'element-plus'
import { showError } from '../utils/response'

/**
 * 通用 CRUD 表单弹窗（参考 RXAS400ADM 的 useFormDialog）。
 *
 * - createEmpty：创建时的空表单工厂
 * - toEditForm：可选的编辑行 → 表单映射
 * - rules：普通对象，或 (mode) => 对象（编辑时才必填的字段用得到）
 * - save：({ mode, form }) => Promise
 * - onSuccess：保存成功后的刷新动作（其失败不视为保存失败）
 */
export function useFormDialog(options) {
  const {
    createEmpty,
    save,
    toEditForm,
    onSuccess,
    rules: rulesOption,
    createTitleKey = 'common.create',
    editTitleKey = 'common.edit',
  } = options

  const { t } = useI18n()

  const visible = ref(false)
  const saving = ref(false)
  const mode = ref('create')
  const formRef = ref(null)
  const form = ref(createEmpty())
  const isEdit = computed(() => mode.value === 'edit')
  const title = computed(() => t(isEdit.value ? editTitleKey : createTitleKey))
  const rules = computed(() =>
    typeof rulesOption === 'function' ? rulesOption(mode.value) : rulesOption,
  )

  async function openCreate(extra = {}) {
    mode.value = 'create'
    form.value = { ...createEmpty(), ...extra }
    visible.value = true
    await nextTick()
    formRef.value?.clearValidate()
  }

  async function openEdit(row, extra = {}) {
    mode.value = 'edit'
    const mapped = toEditForm ? toEditForm(row) : { ...row }
    form.value = { ...createEmpty(), ...mapped, ...extra }
    visible.value = true
    await nextTick()
    formRef.value?.clearValidate()
  }

  async function submit() {
    if (saving.value) return false

    // 校验是异步的：必须先加锁再校验，否则双击会在校验期间重复提交（F-08）
    saving.value = true
    try {
      if (formRef.value) {
        const valid = await formRef.value.validate().catch(() => false)
        if (!valid) return false
      } else if (import.meta.env.DEV) {
        console.warn('[useFormDialog] 未绑定 formRef，本次提交跳过校验')
      }

      await save({ mode: mode.value, form: toRaw(form.value) })
    } catch (error) {
      showError(error, 'common.saveFailed')
      return false
    } finally {
      saving.value = false
    }

    ElMessage.success(t(isEdit.value ? 'common.saveSuccess' : 'common.createSuccess'))
    visible.value = false

    try {
      await onSuccess?.()
    } catch (_) {
      // 保存已成功；刷新失败由调用方的加载逻辑提示
    }
    return true
  }

  return { visible, saving, isEdit, title, formRef, form, rules, openCreate, openEdit, submit }
}