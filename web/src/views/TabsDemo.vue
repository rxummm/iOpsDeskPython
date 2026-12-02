<template>
  <el-card>
    <template #header>{{ t('pages.tabsDemo') }}</template>
    <el-tabs v-model="activeTab" type="border-card">
      <el-tab-pane :label="t('tabsDemo.overview')" name="overview">
        <el-alert type="info" :closable="false"
          :title="t('tabsDemo.overviewDesc')" />
        <el-row :gutter="16" class="mt16">
          <el-col :xs="12" :md="6" v-for="item in summary" :key="item.label">
            <el-card shadow="never">
              <div class="demo-stat">
                <div class="demo-value">{{ item.value }}</div>
                <div class="demo-label">{{ item.label }}</div>
              </div>
            </el-card>
          </el-col>
        </el-row>
      </el-tab-pane>
      <el-tab-pane :label="t('tabsDemo.list')" name="list">
        <el-table :data="rows" border stripe size="small">
          <el-table-column prop="id" label="ID" width="80" />
          <el-table-column prop="name" :label="t('tabsDemo.name')" min-width="160" />
          <el-table-column prop="status" :label="t('tabsDemo.status')" width="120">
            <template #default="{ row }">
              <StatusTag :value="row.status" :map="commonStatusMap" />
            </template>
          </el-table-column>
        </el-table>
      </el-tab-pane>
      <el-tab-pane :label="t('tabsDemo.settings')" name="settings">
        <el-form :model="settings" label-width="120px" style="max-width: 480px">
          <el-form-item :label="t('tabsDemo.autoRefresh')">
            <el-switch v-model="settings.autoRefresh" />
          </el-form-item>
          <el-form-item :label="t('tabsDemo.interval')">
            <el-input-number v-model="settings.interval" :min="5" :max="300" />
          </el-form-item>
        </el-form>
      </el-tab-pane>
    </el-tabs>
  </el-card>
</template>

<script setup>
defineOptions({ name: 'tabs-demo' })
import { reactive, ref } from 'vue'
import { useI18n } from 'vue-i18n'
import { COMMON_STATUS_TAG_MAP as commonStatusMap } from '../utils/tagType'

const { t } = useI18n()
const activeTab = ref('overview')
const summary = [
  { label: t('tabsDemo.enabled'), value: 8 },
  { label: t('tabsDemo.disabled'), value: 2 },
  { label: t('tabsDemo.pending'), value: 3 },
  { label: t('tabsDemo.total'), value: 13 },
]
const rows = [
  { id: 1, name: 'US400CND', status: 'ENABLED' },
  { id: 2, name: 'US400CNA', status: 'ENABLED' },
  { id: 3, name: 'US400HK', status: 'DISABLED' },
  { id: 4, name: 'US400HKD', status: 'ENABLED' },
]
const settings = reactive({ autoRefresh: false, interval: 30 })
</script>

<style scoped>
.mt16 { margin-top: 16px; }
.demo-stat { text-align: center; }
.demo-value { font-size: 24px; font-weight: 700; color: var(--app-primary); }
.demo-label { font-size: 12px; color: var(--app-text-muted); margin-top: 4px; }
</style>
