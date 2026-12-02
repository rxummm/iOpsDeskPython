<template>
  <el-card>
    <template #header><span>{{ t('placeholder.finReportTitle') }}</span></template>
    <el-alert type="success" :closable="false" show-icon :title="t('placeholder.finReportHint')" />
  </el-card>
</template>

<script setup>
import { useI18n } from 'vue-i18n'

defineOptions({ name: 'fin-report' })

const { t } = useI18n()
</script>