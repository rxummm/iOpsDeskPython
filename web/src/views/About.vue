<template>
  <el-card>
    <template #header>
      <span>{{ t('menu.ABOUT') }}</span>
    </template>
    <p>{{ t('about.intro') }}</p>
    <p>{{ t('about.stack') }}</p>
    <p>{{ t('about.apiBase') }}</p>
  </el-card>
</template>

<script setup>
import { useI18n } from 'vue-i18n'

const { t } = useI18n()
</script>