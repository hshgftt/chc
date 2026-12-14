<script setup lang="ts">
const props = defineProps<{
  subProjects: any[]
  constants: any
}>()

function ensureNode(sp: any) {
  if (!sp.project_node) sp.project_node = { nodes: {} }
  if (!sp.project_node.nodes) sp.project_node.nodes = {}
  return sp.project_node
}

function cellOf(sp: any, key: string): any {
  return sp.project_node?.nodes?.[key] || {}
}

function onTypeChange(sp: any, key: string, ev: Event) {
  const state = (ev.target as HTMLSelectElement).value
  const pn = ensureNode(sp)
  const old = pn.nodes[key] || {}
  if (!state) {
    pn.nodes[key] = { state: null, date: null, ref: null }
  } else if (state === 'date') {
    pn.nodes[key] = { state, date: old.date || '', ref: null }
  } else if (state === 'same_as') {
    pn.nodes[key] = { state, date: null, ref: old.ref ?? null }
  } else {
    pn.nodes[key] = { state: 'na', date: null, ref: null }
  }
}

function onDateChange(sp: any, key: string, ev: Event) {
  const pn = ensureNode(sp)
  const cell = pn.nodes[key] || { state: 'date', ref: null }
  cell.state = 'date'
  cell.date = (ev.target as HTMLInputElement).value
  cell.ref = null
  pn.nodes[key] = cell
}

function onRefChange(sp: any, key: string, ev: Event) {
  const pn = ensureNode(sp)
  const val = (ev.target as HTMLSelectElement).value
  pn.nodes[key] = { state: 'same_as', date: null, ref: val ? Number(val) : null }
}

const otherSubs = (sp: any) => props.subProjects.filter((s) => s.id !== sp.id && s.id)
</script>

<template>
  <div class="table-scroll">
    <table class="grid-table">
      <thead>
        <tr>
          <th class="sticky-col" style="min-width: 130px">项目</th>
          <th v-for="n in constants.project_nodes" :key="n.key" style="min-width: 122px">{{ n.label }}</th>
        </tr>
      </thead>
      <tbody>
        <tr v-for="sp in subProjects" :key="sp.id ?? sp.name">
          <td class="sticky-col" style="min-width: 130px">{{ sp.name || '未命名' }}</td>
          <td v-for="n in constants.project_nodes" :key="n.key" style="vertical-align: top">
            <select class="cell-select" :value="cellOf(sp, n.key).state ?? ''" @change="onTypeChange(sp, n.key, $event)">
              <option value="">—</option>
              <option value="date">截止日期</option>
              <option value="same_as">视同</option>
              <option value="na">不涉及</option>
            </select>
            <div v-if="cellOf(sp, n.key).state === 'date'" style="margin-top: 3px">
              <input
                type="date"
                class="cell-input"
                style="width: 112px"
                :value="cellOf(sp, n.key).date || ''"
                @change="onDateChange(sp, n.key, $event)"
              />
            </div>
            <div v-else-if="cellOf(sp, n.key).state === 'same_as'" style="margin-top: 3px">
              <select class="cell-select" :value="cellOf(sp, n.key).ref ?? ''" @change="onRefChange(sp, n.key, $event)">
                <option value="">选择项目</option>
                <option v-for="o in otherSubs(sp)" :key="o.id" :value="o.id">{{ o.name }}</option>
              </select>
            </div>
            <div v-else-if="cellOf(sp, n.key).state === 'na'" class="cell-text muted" style="margin-top: 3px">不涉及</div>
          </td>
        </tr>
        <tr v-if="!subProjects.length">
          <td :colspan="constants.project_nodes.length + 1" class="muted" style="text-align: center; padding: 20px">请先添加子项目</td>
        </tr>
      </tbody>
    </table>
  </div>
  <div class="form-hint" style="margin-top: 8px">每个日期单元格三态：截止日期（YYYY-MM-DD）/ 视同某子项目 / 不涉及。</div>
</template>
