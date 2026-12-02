<template>
  <el-dialog :model-value="modelValue" :title="t('profile.title')" width="560px" @update:model-value="emit('update:modelValue', $event)">
    <el-descriptions :column="1" border size="small">
      <el-descriptions-item :label="t('admin.username')">{{ menuStore.username || '-' }}</el-descriptions-item>
      <el-descriptions-item :label="t('common.groups')">
        {{ menuStore.groups.length ? menuStore.groups.join('、') : '-' }}
      </el-descriptions-item>
      <el-descriptions-item :label="t('common.superAdmin')">
        <el-tag :type="menuStore.superAdmin ? 'warning' : 'info'" size="small">
          {{ menuStore.superAdmin ? t('route.yes') : t('route.no') }}
        </el-tag>
      </el-descriptions-item>
      <el-descriptions-item :label="t('profile.currentServer')">{{ serverStore.current }}</el-descriptions-item>
    </el-descriptions>

    <div class="profile-section-title">{{ t('profile.myMenus') }}</div>
    <el-table :data="flatten(menus)" border stripe size="small" max-height="320">
      <el-table-column prop="menuName" :label="t('admin.menuName')" min-width="150" />
      <el-table-column prop="zone" :label="t('access.zone')" width="100" />
      <el-table-column prop="level" :label="t('access.level')" width="90" />
      <el-table-column :label="t('profile.access')" width="110">
        <template #default="{ row }">
          <el-tag :type="row.canAccess ? 'success' : 'danger'" size="small">
            {{ row.canAccess ? t('route.yes') : t('common.needAuth') }}
          </el-tag>
        </template>
      </el-table-column>
    </el-table>
    <template #footer>
      <el-button @click="emit('update:modelValue', false)">{{ t('common.cancel') }}</el-button>
    </template>
  </el-dialog>
</template>

<script setup>
import { computed } from 'vue'
import { useI18n } from 'vue-i18n'
import { useMenuStore } from '../stores/menu'
import { useServerStore } from '../stores/server'

defineProps({ modelValue: { type: Boolean, default: false } })
const emit = defineEmits(['update:modelValue'])
const { t } = useI18n()
const menuStore = useMenuStore()
const serverStore = useServerStore()

const menus = computed(() => menuStore.allMenus)
function flatten(list) {
  return (list || []).flatMap((item) => [item, ...flatten(item.children || [])])
}
</script>

<style scoped>
.profile-section-title { font-weight: 600; margin: 16px 0 8px; color: var(--app-text); }
</style>
