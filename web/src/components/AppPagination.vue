<template>
  <div class="pagination">
    <el-pagination
      :current-page="current"
      :page-size="size"
      :page-sizes="pageSizes"
      :total="total"
      :layout="layout"
      background
      @current-change="onCurrentChange"
      @size-change="onSizeChange"
    />
  </div>
</template>

<script setup>
import { computed } from 'vue'

const props = defineProps({
  total: { type: Number, default: 0 },
  showSizes: { type: Boolean, default: true },
  pageSizes: { type: Array, default: () => [10, 20, 50, 100, 1000] },
})
const current = defineModel('current', { type: Number, default: 1 })
const size = defineModel('size', { type: Number, default: 10 })
const emit = defineEmits(['change', 'sizeChange'])

const layout = computed(() =>
  props.showSizes ? 'total, sizes, prev, pager, next, jumper' : 'total, prev, pager, next',
)

function onCurrentChange(value) {
  current.value = value
  emit('change', value)
}

function onSizeChange(value) {
  size.value = value
  current.value = 1
  emit('sizeChange', value)
}
</script>

<style scoped>
.pagination {
  display: flex;
  justify-content: flex-end;
  margin-top: 12px;
}
</style>
