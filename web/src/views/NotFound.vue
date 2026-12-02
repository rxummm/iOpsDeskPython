<template>
  <el-card>
    <el-result icon="warning" title="404" :sub-title="t('notFound.subTitle')">
      <template #extra>
        <el-button type="primary" @click="router.replace({ name: 'home' })">{{ t('notFound.backHome') }}</el-button>
      </template>
    </el-result>
  </el-card>
</template>

<script setup>
import { useRouter } from 'vue-router'
import { useI18n } from 'vue-i18n'

const router = useRouter()
const { t } = useI18n()
</script>