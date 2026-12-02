<template>
  <div v-if="loading" class="rx-skeleton" :class="`rx-skeleton--${type}`">
    <template v-if="type === 'table'">
      <div v-for="n in rows" :key="n" class="skeleton-row">
        <span v-for="c in columns" :key="c" class="skeleton-cell" />
      </div>
    </template>
    <template v-else>
      <div v-for="n in rows" :key="n" class="skeleton-line" />
    </template>
  </div>
  <slot v-else />
</template>

<script setup>
defineProps({
  loading: { type: Boolean, default: false },
  type: { type: String, default: 'table' },
  rows: { type: Number, default: 5 },
  columns: { type: Number, default: 5 },
})
</script>

<style scoped>
.rx-skeleton { padding: 8px 0; }
.skeleton-row { display: flex; gap: 12px; margin-bottom: 10px; }
.skeleton-cell, .skeleton-line {
  background: linear-gradient(90deg, var(--app-hover-bg) 25%, var(--app-tag-bg) 50%, var(--app-hover-bg) 75%);
  background-size: 200% 100%;
  animation: shimmer 1.4s infinite;
  border-radius: 4px;
  height: 14px;
}
.skeleton-cell { flex: 1; }
.skeleton-line { height: 16px; margin-bottom: 10px; width: 100%; }
@keyframes shimmer { 0% { background-position: 200% 0; } 100% { background-position: -200% 0; } }
</style>
