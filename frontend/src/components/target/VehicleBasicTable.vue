<script setup lang="ts">
import { computed } from 'vue'
import { ensureCell, peekCell, ROLE_LABEL } from '@/utils/targetState'
import { shortVehicleName } from '@/utils/rules'

const props = defineProps<{
  dataset: any
  entities: any[]
  /** 本列是否可手填（平台目标页可填；目标定义页由开发策划派生只读） */
  selfEditable?: boolean
  /** 是否显示「对比」列（本列 vs 核心竞品） */
  showCompare?: boolean
}>()

const blocks = computed(() => {
  const out: { groupName: string; metrics: any[] }[] = []
  for (const m of props.dataset.metrics || []) {
    const gname = m.group_name || '其他'
    const last = out[out.length - 1]
    if (last && last.groupName === gname) last.metrics.push(m)
    else out.push({ groupName: gname, metrics: [m] })
  }
  return out
})

function onInput(metric: any, entity: any, ev: Event) {
  const cell = ensureCell(props.dataset, metric.metric_key, entity.key)
  cell.raw_value = (ev.target as HTMLInputElement).value
  cell.format = null
}

function compareOf(metric: any): { diff: number; self: number; core: number } | null {
  return props.dataset?.computed?.[metric.metric_key]?.compare || null
}

function fmtDiff(d: number): string {
  const v = Math.abs(d) < 1e-9 ? 0 : Number(d.toFixed(2))
  return (v > 0 ? '+' : '') + String(v)
}
</script>

<template>
  <div class="table-scroll">
    <table class="grid-table">
      <thead>
        <tr>
          <th rowspan="2" class="sticky-col metric-col" style="left: 0">指标</th>
          <th v-if="showCompare" rowspan="2" style="width: 96px" title="本平台 − 核心竞品（实时计算）">对比</th>
          <th v-for="ent in entities" :key="ent.key" style="min-width: 132px">
            <div class="entity-head">
              <span v-if="ent.role !== 'self'" class="entity-role">{{ ROLE_LABEL[ent.role] || ent.role }}</span>
              <span v-if="ent.role !== 'self'" class="entity-name" :title="ent.name">
                {{ ent.name ? shortVehicleName(ent.name) : '未选车' }}
              </span>
              <span v-else class="entity-name role-self">{{ ent.name || '本项目' }}</span>
            </div>
          </th>
        </tr>
        <tr>
          <th v-for="ent in entities" :key="ent.key" style="font-weight: 400; font-size: 11px; color: #64748b">
            {{ ent.role === 'self' ? (selfEditable ? '可手填' : '派生（只读）') : '车辆库带入' }}
          </th>
        </tr>
      </thead>
      <tbody>
        <template v-for="block in blocks" :key="block.groupName">
          <tr class="group-row">
            <td :colspan="entities.length + 1 + (showCompare ? 1 : 0)">{{ block.groupName }}</td>
          </tr>
          <tr v-for="m in block.metrics" :key="m.metric_key">
            <td class="sticky-col metric-col" style="left: 0">
              {{ m.name }}<span v-if="m.unit" class="muted"> ({{ m.unit }})</span>
            </td>
            <td v-if="showCompare" style="text-align: center">
              <span
                v-if="compareOf(m)"
                class="small"
                :class="compareOf(m)!.diff > 0 ? 'diff-up' : compareOf(m)!.diff < 0 ? 'diff-down' : 'muted'"
                :title="`本平台 ${compareOf(m)!.self} vs 核心竞品 ${compareOf(m)!.core}`"
              >{{ fmtDiff(compareOf(m)!.diff) }}</span>
              <span v-else class="muted">—</span>
            </td>
            <td v-for="ent in entities" :key="ent.key" style="min-width: 132px">
              <template v-if="ent.role === 'self'">
                <input
                  v-if="selfEditable"
                  class="cell-input"
                  :value="peekCell(dataset, m.metric_key, ent.key).raw_value"
                  @change="onInput(m, ent, $event)"
                />
                <span v-else class="cell-text readonly">
                  {{ peekCell(dataset, m.metric_key, ent.key).raw_value || '—' }}
                </span>
              </template>
              <input
                v-else
                class="cell-input"
                :value="peekCell(dataset, m.metric_key, ent.key).raw_value"
                @change="onInput(m, ent, $event)"
              />
            </td>
          </tr>
        </template>
        <tr v-if="!dataset.metrics?.length">
          <td :colspan="entities.length + 1 + (showCompare ? 1 : 0)" class="muted" style="text-align: center; padding: 18px">指标目录为空</td>
        </tr>
      </tbody>
    </table>
  </div>
</template>
