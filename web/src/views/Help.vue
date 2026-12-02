<template>
  <el-card>
    <template #header>
      <span>{{ t('menu.HELP') }}</span>
    </template>
    <ul>
      <li>{{ t('help.publicMenus') }}</li>
      <li>{{ t('help.loginActions') }}</li>
      <li>{{ t('help.richEditor') }}</li>
      <li>{{ t('help.adminReload') }}</li>
    </ul>
  </el-card>
</template>

<script setup>
import { useI18n } from 'vue-i18n'

const { t } = useI18n()
</script>