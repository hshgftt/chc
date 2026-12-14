<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { useRoute } from 'vue-router'
import * as api from '@/api'
import { PLATFORM_PAGES } from '@/platformPages'

const route = useRoute()
const platformId = computed(() => Number(route.params.platformId))
const pageKey = computed(() => String(route.params.page || ''))

const page = computed(() => PLATFORM_PAGES.find((p) => p.key === pageKey.value))
const platforms = ref<any[]>([])
const platformName = computed(() => platforms.value.find((p) => p.id === platformId.value)?.name || `平台 ${platformId.value}`)

onMounted(async () => {
  try {
    platforms.value = (await api.listPlatforms()).items || []
  } catch {
    platforms.value = []
  }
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
