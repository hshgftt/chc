<script setup lang="ts">
import { computed, onMounted } from 'vue'
import { useRoute } from 'vue-router'
import { PLATFORM_PAGES } from '@/platformPages'
import { useAppStore } from '@/stores/app'

const route = useRoute()
const store = useAppStore()
const platformId = computed(() => String(route.params.platformId || ''))
const pageKey = computed(() => String(route.params.page || ''))

const page = computed(() => PLATFORM_PAGES.find((p) => p.key === pageKey.value))
const platformName = computed(() => store.platformById(platformId.value)?.name || `平台 ${platformId.value}`)

onMounted(() => {
  store.ensurePlatforms().catch(() => {})
})
</script>

<template>
  <header class="page-header">
    <h1 class="page-title">
      {{ page?.label || '平台开发' }}
      <span class="page-subtitle">平台开发 / {{ platformName }}</span>
    </h1>
  </header>
  <div class="page-body">
    <div class="panel">
      <div class="empty-state">
        <div style="font-size: 15px; font-weight: 600; color: #334155; margin-bottom: 8px">
          {{ page?.label }} · 尚未开发
        </div>
        <div>{{ page?.desc || '该页面暂未开发。' }}</div>
      </div>
    </div>
  </div>
</template>
