<script setup lang="ts">
import { computed } from 'vue'
import type { Panel } from '@/types/page'
import { platformPageLabel } from '@/platformPages'

const props = defineProps<{ panel: Panel }>()

interface DocItem {
  code: string
  label: string
  source_page: string | null
  status: 'ready' | 'missing'
  version: string | null
  generated_at: string | null
}
const items = computed<DocItem[]>(() => props.panel.meta?.items || [])
const version = computed<string | null>(() => props.panel.meta?.version || null)
const readyCount = computed(() => items.value.filter((i) => i.status === 'ready').length)

const sourceLabel = (code: string | null) => {
  if (!code) return '自动汇总（目标 + 设计验证报告）'
  const map: Record<string, string> = {
    'platform-target': 'platform-target',
    'platform-system-parts': 'platform-system-parts',
    'platform-sim-basic': 'platform-sim-basic',
    'platform-sim-ext': 'platform-sim-ext',
    'platform-virtual-tuning': 'platform-virtual-tuning',
  }
  return platformPageLabel(map[code] || code)
}
</script>

<template>
  <div class="sub-card">
    <div class="sub-card-head">
      <span class="panel-title" style="font-size: 13px">{{ panel.label }}</span>
      <span class="tag">{{ readyCount }}/{{ items.length }} 可导出</span>
      <span v-if="version" class="tag tag-blue">{{ version }}</span>
      <div style="flex: 1"></div>
      <span v-if="!version" class="tag tag-amber">平台尚未发布版本，体系文件未生成</span>
    </div>
    <div class="table-scroll">
      <table class="grid-table">
        <thead>
          <tr>
            <th class="sticky-col" style="min-width: 200px; text-align: left">文件</th>
            <th style="text-align: left">数据来源</th>
            <th style="width: 110px">状态</th>
            <th style="width: 100px">版本</th>
            <th style="width: 170px">生成时间</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="it in items" :key="it.code">
            <td class="sticky-col row-head">{{ it.label }}</td>
            <td class="small muted">{{ sourceLabel(it.source_page) }}</td>
            <td>
              <span class="tag" :class="it.status === 'ready' ? 'tag-blue' : 'tag-amber'">
                {{ it.status === 'ready' ? '已生成' : '未生成' }}
              </span>
            </td>
            <td class="small">{{ it.version || '—' }}</td>
            <td class="small muted">{{ it.generated_at || '—' }}</td>
          </tr>
        </tbody>
      </table>
    </div>
  </div>
</template>
