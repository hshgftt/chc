<script setup lang="ts">
import { computed } from 'vue'
import type { Panel, Row } from '@/types/page'
import type { PageContext } from '@/composables/usePageView'
import ValueCell from './ValueCell.vue'
import { VERDICT_LABEL } from '@/utils/pageFormat'

const props = defineProps<{ panel: Panel; ctx: PageContext }>()

const valueField = computed(() => props.panel.meta?.value_field || 'value')
const columns = computed(() => props.panel.columns)
const infoFields = computed<any[]>(() => props.panel.meta?.info_fields || [])
const canEdit = computed(() => props.ctx.editable.value && props.panel.editable)

const ROLE_LABEL: Record<string, string> = {
  self: '本项目',
  platform: '本平台',
  project: '本项目',
  basic: '基础车',
  other_basic: '其他基础车',
  core_competitor: '核心竞品',
  market_competitor: '市场竞品',
  other_competitor: '其他竞品',
}
const roleLabel = (role?: string | null) => (role ? ROLE_LABEL[role] || role : '—')

const VERDICT_CLASS: Record<string, string> = {
  COMPETITIVE: 'tag-blue',
  NON_COMPETITIVE: 'tag-amber',
  L: 'tag-blue',
  A: 'tag-blue',
  C: 'tag-amber',
  U: 'tag-red',
}
const verdictClass = (v?: string | null) => (v ? VERDICT_CLASS[v] || '' : '')
const verdictText = (v?: string | null) => (v ? VERDICT_LABEL[v] || v : '—')

/** 按 section_key 分组，跨悬架 / 跨分组的结构行自动断开 */
const sections = computed(() => {
  const groups: Array<{ section: string; rows: Row[] }> = []
  for (const row of props.panel.rows) {
    const last = groups[groups.length - 1]
    if (last && last.section === row.section_key) last.rows.push(row)
    else groups.push({ section: row.section_key, rows: [row] })
  }
  return groups
})

const colSpan = computed(() => {
  const base = props.panel.layout === 'field_by_dim' ? infoFields.value.length + columns.value.length * props.panel.fields.length + props.panel.row_columns.length : columns.value.length + props.panel.row_columns.length + 2
  return Math.max(base, 1)
})

function cellOf(row: Row, fieldKey: string, dimKey: string) {
  return props.ctx.cellOf(row.row_id, fieldKey, dimKey)
}
function isPending(row: Row, fieldKey: string, dimKey: string) {
  return props.ctx.isPending(row.row_id, fieldKey, dimKey)
}
function save(row: Row, fieldKey: string, dimKey: string, cell: any) {
  props.ctx.setCell(row.row_id, fieldKey, dimKey, cell)
}
function saveText(row: Row, fieldKey: string, dimKey: string, value: string) {
  props.ctx.setCell(row.row_id, fieldKey, dimKey, {
    value_form: 'text',
    num_min: null,
    num_max: null,
    text_value: value || null,
    version: null,
  })
}
const textOf = (row: Row, fieldKey: string, dimKey: string) =>
  props.ctx.cellOf(row.row_id, fieldKey, dimKey)?.text_value ?? ''
</script>

<template>
  <div class="sub-card">
    <div class="sub-card-head">
      <span class="panel-title" style="font-size: 13px">{{ panel.label }}</span>
      <span class="module-count">{{ panel.rows.length }} 行</span>
      <span v-if="!canEdit" class="tag">只读</span>
      <div style="flex: 1"></div>
      <span v-if="panel.module_key" class="muted" style="font-size: 11px">{{ panel.module_key }}</span>
    </div>
    <p v-if="panel.hint" class="form-hint" style="margin: 0 12px 8px">{{ panel.hint }}</p>

    <div class="table-scroll">
      <!-- 行=指标，列=维度（主观 / 客观目标矩阵） -->
      <table v-if="panel.layout === 'metric_by_dim'" class="grid-table">
        <thead>
          <tr>
            <th class="sticky-col" style="min-width: 190px; text-align: left">指标</th>
            <th v-for="col in columns" :key="col.dim_key" class="cell">
              {{ col.label }}
              <div class="muted" style="font-weight: 400; font-size: 11px">{{ roleLabel(col.role) }}</div>
            </th>
            <th v-for="rc in panel.row_columns" :key="rc.field_key" style="width: 116px">{{ rc.label }}</th>
            <th style="width: 104px">判定</th>
          </tr>
        </thead>
        <tbody>
          <template v-for="(group, gi) in sections" :key="gi">
            <tr v-if="group.section" class="group-row">
              <td :colspan="colSpan">{{ group.section }}</td>
            </tr>
            <tr v-for="row in group.rows" :key="row.row_id">
              <td class="sticky-col row-head">
                {{ row.name }}
                <span v-if="row.unit" class="muted">（{{ row.unit }}）</span>
              </td>
              <td v-for="col in columns" :key="col.dim_key" class="cell">
                <ValueCell
                  :cell="cellOf(row, valueField, col.dim_key)"
                  :unit="row.unit"
                  :readonly="!canEdit || col.readonly"
                  :pending="isPending(row, valueField, col.dim_key)"
                  @save="(c) => save(row, valueField, col.dim_key, c)"
                />
              </td>
              <td v-for="rc in panel.row_columns" :key="rc.field_key" class="cell">
                <select
                  v-if="rc.options?.length"
                  class="cell-select"
                  :value="textOf(row, rc.field_key, rc.dim_key || 'platform')"
                  :disabled="!canEdit"
                  @change="saveText(row, rc.field_key, rc.dim_key || 'platform', ($event.target as HTMLSelectElement).value)"
                >
                  <option value="">—</option>
                  <option v-for="o in rc.options" :key="o.value" :value="o.value">{{ o.label }}</option>
                </select>
                <input
                  v-else
                  class="cell-input"
                  :value="textOf(row, rc.field_key, rc.dim_key || 'platform')"
                  :readonly="!canEdit"
                  @change="saveText(row, rc.field_key, rc.dim_key || 'platform', ($event.target as HTMLInputElement).value)"
                />
              </td>
              <td style="text-align: center">
                <span v-if="row.verdict" class="tag" :class="verdictClass(row.verdict)">{{ verdictText(row.verdict) }}</span>
                <span v-else class="muted">—</span>
              </td>
            </tr>
          </template>
        </tbody>
      </table>

      <!-- 行=结构实例，列=字段 × 维度（系统 & 零部件性能目标） -->
      <table v-else class="grid-table">
        <thead>
          <tr>
            <th class="sticky-col" style="min-width: 180px; text-align: left">实例</th>
            <th v-for="f in infoFields" :key="f.key" style="text-align: left">{{ f.label }}</th>
            <th v-for="col in columns" :key="col.dim_key" class="cell" :title="col.dim_key">
              {{ col.label }}
            </th>
            <th v-for="rc in panel.row_columns" :key="rc.field_key" style="width: 116px">{{ rc.label }}</th>
          </tr>
        </thead>
        <tbody>
          <template v-for="(group, gi) in sections" :key="gi">
            <tr v-if="group.section" class="group-row">
              <td :colspan="colSpan">{{ group.section }}</td>
            </tr>
            <tr v-for="row in group.rows" :key="row.row_id">
              <td class="sticky-col row-head">{{ row.name }}</td>
              <td v-for="f in infoFields" :key="f.key" class="small">{{ row.attrs?.[f.key] ?? '—' }}</td>
              <template v-for="f in panel.fields" :key="f.field_key">
                <td v-for="col in columns" :key="col.dim_key" class="cell">
                  <ValueCell
                    :cell="cellOf(row, f.field_key, col.dim_key)"
                    :unit="f.unit"
                    :readonly="!canEdit || col.readonly"
                    :pending="isPending(row, f.field_key, col.dim_key)"
                    @save="(c) => save(row, f.field_key, col.dim_key, c)"
                  />
                </td>
              </template>
              <td v-for="rc in panel.row_columns" :key="rc.field_key" class="cell">
                <input
                  class="cell-input"
                  :value="textOf(row, rc.field_key, rc.dim_key || 'platform')"
                  :readonly="!canEdit"
                  @change="saveText(row, rc.field_key, rc.dim_key || 'platform', ($event.target as HTMLInputElement).value)"
                />
              </td>
            </tr>
          </template>
        </tbody>
      </table>

      <div v-if="!panel.rows.length" class="empty-state" style="padding: 16px">
        当前平台在该模块下暂无结构行（接口同步后自动出现）。
      </div>
    </div>
  </div>
</template>
