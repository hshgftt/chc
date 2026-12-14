<script setup lang="ts">
import { computed, ref } from 'vue'
import SameAsDialog from './SameAsDialog.vue'

const props = defineProps<{
  subProjects: any[]
  constants: any
}>()

// 按分组切分表头
const stageGroups = computed(() => {
  const out: { name: string; count: number; stages: any[] }[] = []
  for (const st of props.constants.work_stages) {
    const last = out[out.length - 1]
    if (last && last.name === st.group) {
      last.count++
      last.stages.push(st)
    } else {
      out.push({ name: st.group, count: 1, stages: [st] })
    }
  }
  return out
})

function ensureWs(sp: any) {
  if (!sp.work_stage) sp.work_stage = { category: null, stages: {} }
  if (!sp.work_stage.stages) sp.work_stage.stages = {}
  return sp.work_stage
}

function cellValue(sp: any, key: string): string {
  const cell = sp.work_stage?.stages?.[key]
  if (!cell || !cell.state) return ''
  if (cell.state === 'same_as') return `same:${cell.ref ?? ''}`
  return cell.state
}

function onCellChange(sp: any, key: string, ev: Event) {
  const raw = (ev.target as HTMLSelectElement).value
  const ws = ensureWs(sp)
  if (!raw) {
    ws.stages[key] = { state: null, ref: null }
  } else if (raw.startsWith('same:')) {
    ws.stages[key] = { state: 'same_as', ref: Number(raw.slice(5)) || null }
  } else {
    ws.stages[key] = { state: raw, ref: null }
  }
}

function onCategoryChange(sp: any, ev: Event) {
  const ws = ensureWs(sp)
  ws.category = (ev.target as HTMLSelectElement).value || null
}

const otherSubs = (sp: any) => props.subProjects.filter((s) => s.id !== sp.id && s.id)
const catTooltip = (code: string) => props.constants.work_stage_categories.find((c: any) => c.code === code)?.tooltip || ''

// 一键视同
const dialog = ref({ open: false, title: '', options: [] as any[], fields: [] as any[], apply: null as any })

function openSameAs(sp: any) {
  dialog.value = {
    open: true,
    title: `工作阶段策划 · 一键视同（${sp.name || '未命名'}）`,
    options: otherSubs(sp).map((s: any) => ({ id: s.id, name: s.name })),
    fields: props.constants.work_stages.map((s: any) => ({ key: s.key, label: s.label })),
    apply: (refId: number, keys: string[]) => {
      const ws = ensureWs(sp)
      for (const k of keys) ws.stages[k] = { state: 'same_as', ref: refId }
    },
  }
}

function onConfirm(payload: { refId: number; keys: string[] }) {
  dialog.value.apply?.(payload.refId, payload.keys)
}
</script>

<template>
  <div class="table-scroll" style="max-height: 520px">
    <table class="grid-table">
      <thead>
        <tr>
          <th rowspan="2" class="sticky-col" style="min-width: 150px; left: 0">项目</th>
          <th rowspan="2" class="sticky-col-2" style="min-width: 88px; left: 150px">类别</th>
          <th v-for="g in stageGroups" :key="g.name" :colspan="g.count" class="group-th">{{ g.name }}</th>
          <th rowspan="2" style="min-width: 84px">操作</th>
        </tr>
        <tr>
          <th v-for="st in constants.work_stages" :key="st.key" style="min-width: 96px; white-space: normal; line-height: 1.3">{{ st.label }}</th>
        </tr>
      </thead>
      <tbody>
        <tr v-for="sp in subProjects" :key="sp.id ?? sp.name">
          <td class="sticky-col" style="min-width: 150px; left: 0">{{ sp.name || '未命名' }}</td>
          <td class="sticky-col-2" style="min-width: 88px; left: 150px">
            <select class="cell-select" :value="sp.work_stage?.category ?? ''" :title="catTooltip(sp.work_stage?.category)" @change="onCategoryChange(sp, $event)">
              <option value="">—</option>
              <option v-for="c in constants.work_stage_categories" :key="c.code" :value="c.code" :title="c.tooltip">{{ c.label }}</option>
            </select>
          </td>
          <td v-for="st in constants.work_stages" :key="st.key" style="min-width: 96px">
            <select class="cell-select" :value="cellValue(sp, st.key)" @change="onCellChange(sp, st.key, $event)">
              <option value="">—</option>
              <option value="yes">是</option>
              <option value="no">否</option>
              <option v-for="o in otherSubs(sp)" :key="o.id" :value="`same:${o.id}`">视同{{ o.name }}</option>
            </select>
          </td>
          <td style="text-align: center">
            <el-button link type="primary" size="small" :disabled="!otherSubs(sp).length" @click="openSameAs(sp)">一键视同</el-button>
          </td>
        </tr>
        <tr v-if="!subProjects.length">
          <td :colspan="constants.work_stages.length + 3" class="muted" style="text-align: center; padding: 20px">请先添加子项目</td>
        </tr>
      </tbody>
    </table>
  </div>
  <div class="form-hint" style="margin-top: 8px">
    类别：Ⅰ类 平台车型全新开发、设计与调校全流程；Ⅱ类 平台基础上增加轴荷/轮距/轴距或新增供应商、配置变化；Ⅲ类 直接借用改造型、不动底盘（轴荷变化 50kg 内）、仅确认验证。
  </div>
  <SameAsDialog v-model="dialog.open" :title="dialog.title" :options="dialog.options" :fields="dialog.fields" @confirm="onConfirm" />
</template>
