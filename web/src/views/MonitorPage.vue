<template>
  <el-card>
    <template #header>
      <div class="monitor-header">
        <span>{{ t(config.titleKey) }}</span>
        <span class="monitor-poll">
          <span class="monitor-updated">
            {{ lastUpdatedAt ? t('monitor.lastUpdated') : t('monitor.neverUpdated') }}
            <TimeText v-if="lastUpdatedAt" :value="lastUpdatedAt" relative />
          </span>
          <el-button size="small" :loading="loading" @click="load">{{ t('common.refresh') }}</el-button>
          <el-switch v-model="autoRefresh" size="small" />
          <span class="monitor-poll-text">{{ t('monitor.autoRefresh', { seconds: pollSeconds }) }}</span>
        </span>
      </div>
    </template>
    <el-alert
      type="info"
      :closable="false"
      show-icon
      class="monitor-hint"
      :title="t(config.hintKey)"
    />
    <el-table :data="rows" v-loading="loading" border stripe class="monitor-table">
      <el-table-column
        v-for="column in config.columns"
        :key="column.prop"
        :prop="column.prop"
        :label="t(column.labelKey)"
        :width="column.width"
        :min-width="column.minWidth"
      >
        <template v-if="column.tag" #default="{ row }">
          <el-tag :type="column.tag(row[column.prop])" size="small">{{ row[column.prop] }}</el-tag>
        </template>
        <template v-else-if="column.datetime" #default="{ row }">
          <TimeText :value="row[column.prop]" />
        </template>
      </el-table-column>
    </el-table>
  </el-card>
</template>

<script setup>
import { computed } from 'vue'
import { useRoute } from 'vue-router'
import { useI18n } from 'vue-i18n'
import {
  getMonitorJobs,
  getMonitorMessages,
  getMonitorPerformance,
  getMonitorSystem,
} from '../api/monitor'
import TimeText from '../components/TimeText.vue'
import { useSimpleList } from '../composables/useSimpleList'

defineOptions({ name: 'monitor-page' })

const route = useRoute()
const { t } = useI18n()

const COL_SERVER = { prop: 'serverName', labelKey: 'monitor.col.server', minWidth: 150 }

const CONFIGS = {
  job: {
    titleKey: 'pages.monitorJob',
    hintKey: 'monitor.jobHint',
    errorKey: 'monitor.jobLoadFailed',
    fetch: getMonitorJobs,
    columns: [
      COL_SERVER,
      { prop: 'jobName', labelKey: 'monitor.col.jobName', minWidth: 160 },
      {
        prop: 'jobStatus',
        labelKey: 'monitor.col.jobStatus',
        width: 110,
        tag: (value) => (value === 'ACTIVE' ? 'success' : 'info'),
      },
      { prop: 'elapsedSeconds', labelKey: 'monitor.col.elapsedSeconds', width: 130 },
      { prop: 'cpuPercent', labelKey: 'monitor.col.cpuPercent', width: 110 },
      { prop: 'createTime', labelKey: 'monitor.col.sampleTime', minWidth: 170, datetime: true },
    ],
  },
  perf: {
    titleKey: 'pages.monitorPerf',
    hintKey: 'monitor.perfHint',
    errorKey: 'monitor.perfLoadFailed',
    fetch: getMonitorPerformance,
    columns: [
      COL_SERVER,
      { prop: 'metricName', labelKey: 'monitor.col.metricName', minWidth: 160 },
      { prop: 'metricValue', labelKey: 'monitor.col.metricValue', width: 120 },
      { prop: 'unit', labelKey: 'monitor.col.unit', width: 100 },
      { prop: 'sampleTime', labelKey: 'monitor.col.sampleTime', minWidth: 170, datetime: true },
    ],
  },
  msg: {
    titleKey: 'pages.monitorMsg',
    hintKey: 'monitor.msgHint',
    errorKey: 'monitor.msgLoadFailed',
    fetch: getMonitorMessages,
    columns: [
      COL_SERVER,
      { prop: 'queueName', labelKey: 'monitor.col.queueName', minWidth: 170 },
      { prop: 'msgCount', labelKey: 'monitor.col.msgCount', width: 110 },
      { prop: 'oldestMsgMinutes', labelKey: 'monitor.col.oldestMsgMinutes', width: 150 },
      {
        prop: 'status',
        labelKey: 'monitor.col.status',
        width: 110,
        tag: (value) => (value === 'NORMAL' ? 'success' : 'warning'),
      },
      { prop: 'createTime', labelKey: 'monitor.col.sampleTime', minWidth: 170, datetime: true },
    ],
  },
  sys: {
    titleKey: 'pages.monitorSys',
    hintKey: 'monitor.sysHint',
    errorKey: 'monitor.sysLoadFailed',
    fetch: getMonitorSystem,
    columns: [
      COL_SERVER,
      {
        prop: 'sysStatus',
        labelKey: 'monitor.col.sysStatus',
        width: 110,
        tag: (value) => (value === 'UP' ? 'success' : 'warning'),
      },
      { prop: 'activeJobs', labelKey: 'monitor.col.activeJobs', width: 110 },
      { prop: 'diskUsedPercent', labelKey: 'monitor.col.diskUsedPercent', width: 130 },
      { prop: 'memUsedPercent', labelKey: 'monitor.col.memUsedPercent', width: 130 },
      { prop: 'collectTime', labelKey: 'monitor.col.collectTime', minWidth: 170, datetime: true },
    ],
  },
}

const kind = computed(() => route.meta.monitorKind || 'job')
const config = computed(() => CONFIGS[kind.value] || CONFIGS.job)
// 监控数据只有轮询才有意义：默认 30 秒一次，可在页头开关关闭；
// 同时给出「最近更新」与手动刷新，避免用户对着看不出新旧的数据干等
const { rows, loading, load, autoRefresh, pollMs, lastUpdatedAt } = useSimpleList(
  () => config.value.fetch(),
  config.value.errorKey,
  { pollMs: 30000 },
)
const pollSeconds = computed(() => Math.round(pollMs / 1000))
</script>

<style scoped>
.monitor-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
}

.monitor-poll {
  display: flex;
  align-items: center;
  gap: 8px;
  font-size: 12px;
  color: var(--app-text-muted);
}

.monitor-updated {
  display: inline-flex;
  align-items: center;
  gap: 4px;
}

.monitor-hint {
  margin-bottom: 16px;
}

.monitor-table {
  width: 100%;
}
</style>