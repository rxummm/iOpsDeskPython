<template>
  <div class="search-bar">
    <!-- 默认插槽：关键词左侧的筛选控件（状态下拉、仓库等） -->
    <slot />

    <el-input
      v-model="model"
      :placeholder="placeholder"
      clearable
      @keyup.enter="emit('forceSearch')"
      @clear="emit('forceSearch')"
    />

    <el-button type="primary" :icon="Search" @click="emit('forceSearch')">
      {{ t('common.search') }}
    </el-button>
    <el-button @click="emit('reset')">{{ t('common.reset') }}</el-button>

    <!-- 右侧操作按钮（新增、导出等） -->
    <div class="flex-1" />
    <slot name="right" />

    <el-tooltip v-if="showRefresh" :content="t('common.refresh')" placement="bottom">
      <el-button :icon="Refresh" circle @click="emit('forceSearch')" />
    </el-tooltip>
  </div>
</template>

<script setup>
import { computed } from 'vue'
import { useI18n } from 'vue-i18n'
import { Refresh, Search } from '@element-plus/icons-vue'

/**
 * 统一查询栏（参考 RXAS400ADM 的 QueryBar）。
 * 关键词宽度由 common.css 的 `.search-bar .el-input` 统一控制，单页需要时用内联 style 覆盖。
 */
const props = defineProps({
  keyword: { type: String, default: '' },
  placeholder: { type: String, default: '' },
  showRefresh: { type: Boolean, default: true },
})

const emit = defineEmits(['update:keyword', 'forceSearch', 'reset'])
const { t } = useI18n()

const model = computed({
  get: () => props.keyword,
  set: (value) => emit('update:keyword', value),
})
</script>
