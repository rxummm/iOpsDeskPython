<template>
  <div class="page-container">
    <el-alert
      :title="t('showcase.subtitle')"
      type="info"
      :closable="false"
      show-icon
      class="mb16"
    />

    <el-row :gutter="12" class="mb16">
      <el-col v-for="item in kpis" :key="item.key" :xs="12" :sm="12" :md="6">
        <el-card shadow="never" class="kpi-card">
          <el-statistic :title="t(item.title)" :value="item.value" :precision="item.precision">
            <template #suffix>{{ item.suffix }}</template>
          </el-statistic>
          <div class="kpi-note">{{ t('showcase.sample') }}</div>
        </el-card>
      </el-col>
    </el-row>

    <el-row :gutter="12">
      <el-col :xs="24" :lg="12">
        <ChartPanel :title="t('showcase.trendTitle')" :option="trendOption" />
      </el-col>
      <el-col :xs="24" :lg="12">
        <ChartPanel :title="t('showcase.barTitle')" :option="barOption" />
      </el-col>
      <el-col :xs="24" :lg="12">
        <ChartPanel :title="t('showcase.pieTitle')" :option="pieOption" />
      </el-col>
      <el-col :xs="24" :lg="12">
        <ChartPanel :title="t('showcase.gaugeTitle')" :option="gaugeOption" />
      </el-col>
    </el-row>

    <el-card shadow="never" class="mt16">
      <template #header>
        <div class="card-header">
          <span>{{ t('showcase.tableTitle') }}</span>
          <span class="count">{{ t('showcase.selected', { count: selected.length }) }}</span>
        </div>
      </template>

      <el-descriptions :column="4" border size="small" class="mb16">
        <el-descriptions-item :label="t('showcase.kpiJobs')">{{ jobRows.length }}</el-descriptions-item>
        <el-descriptions-item :label="t('showcase.kpiWarn')">{{ warnCount }}</el-descriptions-item>
        <el-descriptions-item :label="t('showcase.kpiAvg')">{{ avgElapsed }}s</el-descriptions-item>
        <el-descriptions-item :label="t('showcase.sample')">{{ t('showcase.sample') }}</el-descriptions-item>
      </el-descriptions>

      <div class="table-wrapper">
        <el-table
          :data="jobRows"
          max-height="320"
          border
          stripe
          show-summary
          :summary-method="summaryMethod"
          :row-class-name="rowClassName"
          @selection-change="(rows) => (selected = rows)"
        >
          <el-table-column type="selection" width="44" />
          <el-table-column type="expand" width="40">
            <template #default="{ row }">
              <el-timeline class="timeline">
                <el-timeline-item
                  v-for="(step, index) in row.steps"
                  :key="step"
                  :timestamp="`${index + 1}`"
                  :type="index === row.steps.length - 1 ? 'success' : 'primary'"
                >
                  {{ t(step) }}
                </el-timeline-item>
              </el-timeline>
            </template>
          </el-table-column>
          <el-table-column prop="jobName" :label="t('showcase.jobName')" min-width="180" />
          <el-table-column :label="t('common.status')" width="100">
            <template #default="{ row }">
              <StatusTag :value="row.status" :map="commonStatusMap" :label="labelOf(row.status)" />
            </template>
          </el-table-column>
          <el-table-column prop="owner" :label="t('showcase.owner')" width="110" />
          <el-table-column prop="elapsed" :label="t('showcase.elapsed')" width="100" sortable />
          <el-table-column :label="t('showcase.progress')" min-width="170">
            <template #default="{ row }">
              <el-progress
                :percentage="row.progress"
                :status="row.status === 'WARN' ? 'warning' : undefined"
                :stroke-width="8"
              />
            </template>
          </el-table-column>
          <template #empty>{{ t('common.noData') }}</template>
        </el-table>
      </div>
    </el-card>
  </div>
</template>

<script setup>
defineOptions({ name: 'showcase' })

import { computed, ref } from 'vue'
import { useI18n } from 'vue-i18n'
import ChartPanel from '../components/ChartPanel.vue'
import StatusTag from '../components/StatusTag.vue'
import { COMMON_STATUS_TAG_MAP as commonStatusMap } from '../utils/tagType'
import { useDict } from '../composables/useDict'

const { t } = useI18n()
const { labelOf } = useDict('COMMON_STATUS')

// ---- 以下均为示例数据 ----
const kpis = computed(() => [
  { key: 'orders', title: 'showcase.kpiOrders', value: 1286, suffix: '', precision: 0 },
  { key: 'revenue', title: 'showcase.kpiRevenue', value: 486320.5, suffix: '¥', precision: 0 },
  { key: 'stock', title: 'showcase.kpiStock', value: 4.8, suffix: t('showcase.unitTimes'), precision: 1 },
  { key: 'sla', title: 'showcase.kpiSla', value: 99.2, suffix: '%', precision: 1 },
])

const days = ['11-22', '11-23', '11-24', '11-25', '11-26', '11-27', '11-28']

const trendOption = computed(() => ({
  tooltip: { trigger: 'axis' },
  legend: { data: [t('showcase.seriesOrders'), t('showcase.seriesRefunds')], right: 0 },
  grid: { left: 8, right: 8, top: 36, bottom: 0, containLabel: true },
  xAxis: { type: 'category', boundaryGap: false, data: days },
  yAxis: { type: 'value' },
  series: [
    {
      name: t('showcase.seriesOrders'),
      type: 'line',
      smooth: true,
      symbolSize: 5,
      data: [320, 380, 356, 420, 468, 510, 486],
      areaStyle: { opacity: 0.18 },
    },
    {
      name: t('showcase.seriesRefunds'),
      type: 'line',
      smooth: true,
      symbolSize: 5,
      data: [18, 24, 20, 28, 22, 26, 30],
      areaStyle: { opacity: 0.12 },
    },
  ],
}))

const barOption = computed(() => ({
  tooltip: { trigger: 'axis' },
  grid: { left: 8, right: 8, top: 24, bottom: 0, containLabel: true },
  xAxis: { type: 'category', data: ['WH01', 'WH02', 'WH03', 'WH04', 'WH05'] },
  yAxis: { type: 'value' },
  series: [
    {
      type: 'bar',
      barWidth: '46%',
      data: [1280, 960, 1420, 780, 1100],
      itemStyle: { borderRadius: [6, 6, 0, 0] },
    },
  ],
}))

const pieOption = computed(() => ({
  tooltip: { trigger: 'item' },
  legend: { bottom: 0, left: 'center' },
  series: [
    {
      type: 'pie',
      radius: ['44%', '68%'],
      center: ['50%', '44%'],
      avoidLabelOverlap: true,
      itemStyle: { borderRadius: 4, borderColor: 'transparent', borderWidth: 2 },
      label: { show: false },
      data: [
        { name: labelOf('PENDING'), value: 120 },
        { name: labelOf('PAID'), value: 286 },
        { name: labelOf('SHIPPED'), value: 198 },
        { name: labelOf('COMPLETED'), value: 420 },
        { name: labelOf('CANCELLED'), value: 42 },
      ],
    },
  ],
}))

const gaugeOption = computed(() => ({
  tooltip: { formatter: '{b}: {c}%' },
  series: [
    {
      type: 'gauge',
      startAngle: 210,
      endAngle: -30,
      min: 0,
      max: 100,
      progress: { show: true, width: 12, roundCap: true },
      axisLine: { lineStyle: { width: 12 } },
      axisTick: { show: false },
      splitLine: { length: 8 },
      axisLabel: { distance: 14, fontSize: 10 },
      pointer: { width: 4 },
      detail: { formatter: '{value}%', fontSize: 20, offsetCenter: [0, '60%'] },
      data: [{ value: 92, name: t('showcase.health') }],
    },
  ],
}))

const jobRows = [
  {
    jobName: 'MONTHLY_SALES_CLOSE',
    status: 'COMPLETE',
    owner: 'ITADMIN',
    elapsed: 48,
    progress: 100,
    steps: ['showcase.stepStart', 'showcase.stepFetchSales', 'showcase.stepWriteTarget', 'showcase.stepDone'],
  },
  {
    jobName: 'INVENTORY_SNAPSHOT',
    status: 'ACTIVE',
    owner: 'GRPIT',
    elapsed: 22,
    progress: 65,
    steps: ['showcase.stepStart', 'showcase.stepReadInventory', 'showcase.stepSnapshot'],
  },
  {
    jobName: 'AR_AGING_REFRESH',
    status: 'WARN',
    owner: 'GRPFIN',
    elapsed: 96,
    progress: 40,
    steps: ['showcase.stepStart', 'showcase.stepConnectAs400', 'showcase.stepAgingRetry'],
  },
  {
    jobName: 'EDI_ORDER_IMPORT',
    status: 'ACTIVE',
    owner: 'GRPSALES',
    elapsed: 12,
    progress: 80,
    steps: ['showcase.stepStart', 'showcase.stepParseEdi', 'showcase.stepWriteOrder'],
  },
  {
    jobName: 'DAILY_BACKUP',
    status: 'COMPLETE',
    owner: 'ITADMIN',
    elapsed: 180,
    progress: 100,
    steps: ['showcase.stepStart', 'showcase.stepExportAll', 'showcase.stepVerify', 'showcase.stepDone'],
  },
  {
    jobName: 'PRICE_SYNC',
    status: 'HOLD',
    owner: 'GRPSALES',
    elapsed: 6,
    progress: 15,
    steps: ['showcase.stepStart', 'showcase.stepWaitPriceApproval'],
  },
]

const selected = ref([])
const warnCount = computed(() => jobRows.filter((row) => row.status === 'WARN').length)
const avgElapsed = computed(() =>
  Math.round(jobRows.reduce((sum, row) => sum + row.elapsed, 0) / jobRows.length),
)

function rowClassName({ row }) {
  return row.status === 'WARN' ? 'row-warn' : ''
}

function summaryMethod({ columns }) {
  const total = jobRows.reduce((sum, row) => sum + row.elapsed, 0)
  return columns.map((column, index) => {
    if (index === 2) return t('showcase.summary')
    if (index === 5) return `${total}s`
    return ''
  })
}
</script>

<style scoped>
.kpi-card {
  height: 100%;
}
.kpi-note {
  margin-top: 4px;
  color: var(--app-text-muted);
  font-size: 11px;
}
.timeline {
  padding: 8px 24px 0;
}
:deep(.row-warn) {
  --el-table-tr-bg-color: var(--el-color-warning-light-9);
}
</style>