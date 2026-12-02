<template>
  <div class="home-page">
    <el-card shadow="never" class="home-hero">
      <div class="home-title">{{ t('home.welcomeTitle') }}</div>
      <div class="home-desc">{{ t('home.welcomeDesc') }}</div>
      <div class="home-actions">
        <el-button v-if="menuStore.loggedIn" type="primary" @click="router.push({ name: 'workbench' })">
          <el-icon><DataBoard /></el-icon>
          {{ t('home.enterWorkbench') }}
        </el-button>
        <el-button v-else type="primary" @click="router.push({ name: 'login' })">
          <el-icon><Right /></el-icon>
          {{ t('common.login') }}
        </el-button>
      </div>
    </el-card>

    <el-card shadow="never" class="home-links">
      <template #header>{{ t('home.publicLinks') }}</template>
      <div class="quick-links">
        <el-button @click="router.push({ name: 'help' })">
          <el-icon><QuestionFilled /></el-icon>{{ t('home.help') }}
        </el-button>
        <el-button @click="router.push({ name: 'about' })">
          <el-icon><InfoFilled /></el-icon>{{ t('home.about') }}
        </el-button>
        <el-button @click="router.push({ name: 'showcase' })">
          <el-icon><DataBoard /></el-icon>{{ t('home.showcase') }}
        </el-button>
      </div>
    </el-card>
  </div>
</template>

<script setup>
/**
 * 公共首页：未登录与已登录看到的内容完全一致，且**不调用任何需要登录的接口**。
 * 需要登录的统计/概览已迁移到 Workbench.vue（/workbench）。
 */
defineOptions({ name: 'home' })
import { useRouter } from 'vue-router'
import { useI18n } from 'vue-i18n'
import { DataBoard, InfoFilled, QuestionFilled, Right } from '@element-plus/icons-vue'
import { useMenuStore } from '../stores/menu'

const { t } = useI18n()
const router = useRouter()
const menuStore = useMenuStore()
</script>

<style scoped>
.home-hero {
  background: var(--app-card-bg);
}
.home-title {
  font-size: 24px;
  font-weight: 700;
  color: var(--app-text);
  margin-bottom: 12px;
}
.home-desc {
  font-size: 14px;
  line-height: 1.8;
  color: var(--app-text-secondary);
  max-width: 720px;
}
.home-actions {
  display: flex;
  gap: 10px;
  margin-top: 20px;
}
.home-links {
  margin-top: 16px;
}
.quick-links {
  display: flex;
  flex-wrap: wrap;
  gap: 10px;
}
</style>
