<script setup lang="ts">
import { ref } from 'vue'
import SameAsDialog from './SameAsDialog.vue'

const props = defineProps<{
  subProjects: any[]
  constants: any
}>()

function findPc(sp: any, stageCode: string): any | null {
  return (sp.process_controls || []).find((p: any) => p.stage_code === stageCode) || null
}

function ensurePc(sp: any, stageCode: string): any {
  let pc = findPc(sp, stageCode)
  if (!pc) {
    pc = { record_key: null, stage_code: stageCode, category: sp.work_stage?.category || null, items: {} }
    if (!sp.process_controls) sp.process_controls = []
    sp.process_controls.push(pc)
  }
  if (!pc.items) pc.items = {}
  return pc
}

function cellValue(sp: any, stageCode: string, key: string): string {
  const cell = findPc(sp, stageCode)?.items?.[key]
  if (!cell || !cell.state) return ''
  if (cell.state === 'same_as') return `same:${cell.ref ?? ''}`
  return cell.state
}

function onCellChange(sp: any, stageCode: string, key: string, ev: Event) {
  const raw = (ev.target as HTMLSelectElement).value
  const pc = ensurePc(sp, stageCode)
  if (!raw) pc.items[key] = { state: null, ref: null }
  else if (raw.startsWith('same:')) pc.items[key] = { state: 'same_as', ref: Number(raw.slice(5)) || null }
  else pc.items[key] = { state: raw, ref: null }
}

function onCategoryChange(sp: any, stageCode: string, ev: Event) {
  const pc = ensurePc(sp, stageCode)
  pc.category = (ev.target as HTMLSelectElement).value || null
}

const otherSubs = (sp: any) => props.subProjects.filter((s) => s.id !== sp.id && s.id)

const dialog = ref({ open: false, title: '', options: [] as any[], fields: [] as any[], apply: null as any })

function openSameAs(sp: any, stage: any) {
  dialog.value = {
    open: true,
    title: `进程管控 · ${stage.label} · 一键视同（${sp.name || '未命名'}）`,
    options: otherSubs(sp).map((s: any) => ({ id: s.id, name: s.name })),
    fields: stage.items.map((i: any) => ({ key: i.key, label: i.label })),
    apply: (refId: number, keys: string[]) => {
      const pc = ensurePc(sp, stage.code)
      for (const k of keys) pc.items[k] = { state: 'same_as', ref: refId }
    },
  }
}

function onConfirm(payload: { refId: number; keys: string[] }) {
  dialog.value.apply?.(payload.refId, payload.keys)
}
</script>

<template>
  <div v-for="stage in constants.process_stages" :key="stage.code" class="sub-card">
    <div class="sub-card-head">
      <span>{{ stage.label }}</span>
      <span class="muted small">（{{ stage.items.length }} 项管控文件）</span>
    </div>
    <div class="table-scroll" style="border: none; border-radius: 0">
      <table class="grid-table">
        <thead>
          <tr>
            <th class="sticky-col" style="min-width: 130px">项目</th>
            <th class="sticky-col-2" style="min-width: 84px; left: 130px">类别</th>
            <th v-for="item in stage.items" :key="item.key" style="min-width: 132px; white-space: normal; line-height: 1.3">{{ item.label }}</th>
            <th style="min-width: 84px">操作</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="sp in subProjects" :key="sp.id ?? sp.name">
            <td class="sticky-col" style="min-width: 130px; left: 0">{{ sp.name || '未命名' }}</td>
            <td class="sticky-col-2" style="min-width: 84px; left: 130px">
              <select class="cell-select" :value="findPc(sp, stage.code)?.category ?? ''" @change="onCategoryChange(sp, stage.code, $event)">
                <option value="">—</option>
                <option v-for="c in constants.work_stage_categories" :key="c.code" :value="c.code" :title="c.tooltip">{{ c.label }}</option>
              </select>
            </td>
            <td v-for="item in stage.items" :key="item.key" style="min-width: 132px">
              <select class="cell-select" :value="cellValue(sp, stage.code, item.key)" @change="onCellChange(sp, stage.code, item.key, $event)">
                <option value="">—</option>
                <option value="yes">是</option>
                <option value="no">否</option>
                <option v-for="o in otherSubs(sp)" :key="o.id" :value="`same:${o.id}`">视同{{ o.name }}</option>
              </select>
            </td>
            <td style="text-align: center">
              <el-button link type="primary" size="small" :disabled="!otherSubs(sp).length" @click="openSameAs(sp, stage)">一键视同</el-button>
            </td>
          </tr>
          <tr v-if="!subProjects.length">
            <td :colspan="stage.items.length + 3" class="muted" style="text-align: center; padding: 16px">请先添加子项目</td>
          </tr>
        </tbody>
      </table>
    </div>
  </div>
  <SameAsDialog v-model="dialog.open" :title="dialog.title" :options="dialog.options" :fields="dialog.fields" @confirm="onConfirm" />
</template>
