<script setup lang="ts">
import { computed, ref } from 'vue'
import { ElMessage } from 'element-plus'
import * as api from '@/api'
import { ensureCell, peekCell, ROLE_LABEL } from '@/utils/targetState'
import { judgeCompetitiveness, normalizeValue, shortVehicleName } from '@/utils/rules'

const props = defineProps<{
  dataset: any
  entities: any[]
  formats: { code: string; label: string }[]
  /** 目标定义页传子项目 id 以启用 BDS 自动填充；平台目标页不传（平台场景不启用 BDS） */
  subProjectId?: string
}>()

const selfEnt = computed(() => props.entities.find((e) => e.role === 'self'))
const coreEnts = computed(() => props.entities.filter((e) => e.role === 'core_competitor'))

const blocks = computed(() => {
  const out: { code: string; name: string; metrics: any[] }[] = []
  for (const m of props.dataset.metrics || []) {
    const gname = m.group_name || '其他'
    const last = out[out.length - 1]
    if (last && last.code === m.group_code) last.metrics.push(m)
    else out.push({ code: m.group_code || '', name: gname, metrics: [m] })
  }
  return out
})

function selfFormat(metric: any): string {
  const key = selfEnt.value?.key
  if (!key) return metric.default_format || 'plain'
  return peekCell(props.dataset, metric.metric_key, key).format || metric.default_format || 'plain'
}

function placeholderOf(metric: any): string {
  switch (selfFormat(metric)) {
    case 'lte':
      return '≤ 数值'
    case 'gte':
      return '≥ 数值'
    case 'pm':
      return 'x±y'
    case 'range':
      return '[a,b)'
    case 'formula_gte':
      return 'y=(ax+b)±c, y>=d'
    default:
      return '数值'
  }
}

function compOf(metric: any): { status: string | null; tip: string } {
  const selfKey = selfEnt.value?.key
  if (!selfKey) return { status: null, tip: '' }
  const selfVals = [peekCell(props.dataset, metric.metric_key, selfKey).raw_value]
  const coreVals = coreEnts.value.map((e) => peekCell(props.dataset, metric.metric_key, e.key).raw_value)
  const status = judgeCompetitiveness(metric.direction, selfVals, coreVals)
  const tip = status
    ? `本项目 ${selfVals[0] || '—'} vs 核心竞品 ${coreVals[0] || '—'}（方向：${metric.direction === 'lower' ? '越小越好' : '越大越好'}；≤/≥ 前缀优先）`
    : '本项目或核心竞品缺少可比较的数值'
  return { status, tip }
}

function onFormatChange(metric: any, ev: Event) {
  const fmt = (ev.target as HTMLSelectElement).value
  const cell = ensureCell(props.dataset, metric.metric_key, selfEnt.value.key)
  cell.format = fmt
  cell.raw_value = normalizeValue(fmt, cell.raw_value)
}

function onCellInput(metric: any, entity: any, ev: Event) {
  let v = (ev.target as HTMLInputElement).value
  const cell = ensureCell(props.dataset, metric.metric_key, entity.key)
  if (entity.role === 'self') {
    v = normalizeValue(selfFormat(metric), v)
    cell.format = selfFormat(metric)
  }
  cell.raw_value = v
  ;(ev.target as HTMLInputElement).value = v
}

// ---------------- BDS 自动填充 ----------------
const bdsScore = ref<string | null>(null)
const applying = ref(false)

async function applyBds(score: string | null) {
  if (!score || !selfEnt.value || !props.subProjectId) return
  applying.value = true
  try {
    const res = await api.bdsFill(props.subProjectId, props.dataset.code, score)
    let count = 0
    for (const [mk, val] of Object.entries(res.values as Record<string, string>)) {
      const metric = (props.dataset.metrics || []).find((m: any) => m.metric_key === mk)
      if (!metric) continue
      const cell = ensureCell(props.dataset, mk, selfEnt.value.key)
      cell.raw_value = val ?? ''
      if (cell.raw_value.startsWith('≤')) cell.format = 'lte'
      else if (cell.raw_value.startsWith('≥')) cell.format = 'gte'
      else if (!cell.format || cell.format === 'lte' || cell.format === 'gte') cell.format = 'plain'
      count++
    }
    ElMessage.success(`已按 BDS ${score} 分填充本项目列 ${count} 项（衍生指标已按质心高/驾驶风格覆盖）`)
  } catch (e: any) {
    ElMessage.error(e.message)
  } finally {
    applying.value = false
  }
}
</script>

<template>
  <div v-if="subProjectId" class="toolbar">
    <span class="form-label">BDS 自动填充：</span>
    <el-select
      v-model="bdsScore"
      size="small"
      clearable
      placeholder="选择 BDS 分数"
      style="width: 170px"
      :loading="applying"
      @change="applyBds"
    >
      <el-option v-for="s in dataset.bds_scores || []" :key="s.score" :label="s.label" :value="s.score" />
    </el-select>
    <span class="form-hint">选择分数 → 清空并重写本项目列目标值；操稳的 4 项衍生指标由质心高 + 驾驶风格现场计算并覆盖。</span>
  </div>
  <div class="table-scroll">
    <table class="grid-table">
      <thead>
        <tr>
          <th class="sticky-col metric-col" style="left: 0">指标名称</th>
          <th style="width: 104px">目标形式</th>
          <th style="width: 78px" title="● 有竞争力（优于或持平核心竞品） ▲ 无竞争力">目标竞争力</th>
          <th v-for="ent in entities" :key="ent.key" style="min-width: 130px">
            <div class="entity-head">
              <span v-if="ent.role !== 'self'" class="entity-role">{{ ROLE_LABEL[ent.role] || ent.role }}</span>
              <span v-if="ent.role !== 'self'" class="entity-name" :title="ent.name">
                {{ ent.name ? shortVehicleName(ent.name) : '未选车' }}
              </span>
              <span v-else class="entity-name role-self">{{ ent.name || '本项目' }}</span>
            </div>
          </th>
        </tr>
      </thead>
      <tbody>
        <template v-for="block in blocks" :key="block.code">
          <tr class="group-row">
            <td :colspan="entities.length + 3">{{ block.name }}</td>
          </tr>
          <tr v-for="m in block.metrics" :key="m.metric_key">
            <td class="sticky-col metric-col" style="left: 0">
              {{ m.name }}<span v-if="m.unit" class="muted"> ({{ m.unit }})</span>
            </td>
            <td style="text-align: center">
              <select class="cell-select" :value="selfFormat(m)" style="width: 92px" @change="onFormatChange(m, $event)">
                <option v-for="f in formats" :key="f.code" :value="f.code">{{ f.label }}</option>
              </select>
            </td>
            <td style="text-align: center">
              <span
                v-if="compOf(m).status"
                class="comp"
                :class="compOf(m).status === 'COMPETITIVE' ? 'comp-yes' : 'comp-no'"
                :title="compOf(m).tip"
              >{{ compOf(m).status === 'COMPETITIVE' ? '●' : '▲' }}</span>
              <span v-else class="muted" :title="compOf(m).tip">—</span>
            </td>
            <td v-for="ent in entities" :key="ent.key" style="min-width: 130px">
              <input
                class="cell-input"
                :value="peekCell(dataset, m.metric_key, ent.key).raw_value"
                :placeholder="ent.role === 'self' ? placeholderOf(m) : ''"
                @change="onCellInput(m, ent, $event)"
              />
            </td>
          </tr>
        </template>
        <tr v-if="!dataset.metrics?.length">
          <td :colspan="entities.length + 3" class="muted" style="text-align: center; padding: 18px">指标目录为空</td>
        </tr>
      </tbody>
    </table>
  </div>
</template>
