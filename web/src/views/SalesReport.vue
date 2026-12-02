<template>
  <el-card>
    <template #header><span>{{ t('placeholder.salesReportTitle') }}</span></template>
    <el-alert type="success" :closable="false" show-icon :title="t('placeholder.salesReportHint')" />
  </el-card>
</template>

<script setup>
import { useI18n } from 'vue-i18n'

defineOptions({ name: 'sales-report' })

const { t } = useI18n()
</script>