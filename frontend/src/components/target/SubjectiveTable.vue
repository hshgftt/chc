<script setup lang="ts">
import { computed, ref } from 'vue'
import { ElMessage } from 'element-plus'
import { ensureCell, peekCell, ROLE_LABEL } from '@/utils/targetState'
import { judgeLacu, shortVehicleName } from '@/utils/rules'

const props = defineProps<{
  dataset: any
  entities: any[]
  level: 'l1' | 'l2'
}>()

const selfEnt = computed(() => props.entities.find((e) => e.role === 'self'))
const coreEnts = computed(() => props.entities.filter((e) => e.role === 'core_competitor'))

const blocks = computed(() => {
  if (props.level === 'l1') {
    return [{ code: '', name: '', metrics: props.dataset.metrics || [] }]
  }
  const out: { code: string; name: string; metrics: any[] }[] = []
  for (const m of props.dataset.metrics || []) {
    const gname = m.group_name || '其他'
    const last = out[out.length - 1]
    if (last && last.code === m.group_code) last.metrics.push(m)
    else out.push({ code: m.group_code || '', name: gname, metrics: [m] })
  }
  return out
})

function lacuOf(metric: any): string | null {
  const selfKey = selfEnt.value?.key
  if (!selfKey) return null
  const selfVals = [peekCell(props.dataset, metric.metric_key, selfKey).raw_value]
  const coreVals = coreEnts.value.map((e) => peekCell(props.dataset, metric.metric_key, e.key).raw_value)
  return judgeLacu(selfVals, coreVals)
}

function onCellInput(metric: any, entity: any, ev: Event) {
  const cell = ensureCell(props.dataset, metric.metric_key, entity.key)
  cell.raw_value = (ev.target as HTMLInputElement).value
}

// 自定义目标：新增（悬架 / 转向）与删除
const deleteKey = ref('')
const customMetrics = computed(() => (props.dataset.metrics || []).filter((m: any) => m.is_custom))

function addCustom(groupCode: string, defaultName: string) {
  const key = 'custom_' + Math.random().toString(36).slice(2, 10)
  const group = (props.dataset.groups || []).find((g: any) => g.code === groupCode)
  props.dataset.metrics.push({
    metric_key: key,
    name: defaultName,
    unit: '分',
    direction: 'higher',
    group_code: groupCode,
    group_name: group?.name || groupCode,
    default_format: 'plain',
    is_custom: true,
    meta: {},
  })
  if (selfEnt.value) ensureCell(props.dataset, key, selfEnt.value.key)
  ElMessage.success('已新增自定义目标，可直接修改名称')
}

function removeCustom() {
  if (!deleteKey.value) return
  const idx = props.dataset.metrics.findIndex((m: any) => m.metric_key === deleteKey.value)
  if (idx >= 0) props.dataset.metrics.splice(idx, 1)
  if (props.dataset.cells) delete props.dataset.cells[deleteKey.value]
  deleteKey.value = ''
  ElMessage.success('目标已删除（同时清除其所有列的值）')
}
</script>

<template>
  <div v-if="level === 'l2'" class="toolbar">
    <el-button size="small" type="primary" plain @click="addCustom('handling', '新增悬架目标')">+ 新增悬架目标</el-button>
    <el-button size="small" type="primary" plain @click="addCustom('steering', '新增转向目标')">+ 新增转向目标</el-button>
    <span style="width: 12px"></span>
    <el-select v-model="deleteKey" size="small" placeholder="选择要删除的自定义目标" style="width: 220px" :disabled="!customMetrics.length">
      <el-option v-for="m in customMetrics" :key="m.metric_key" :label="m.name" :value="m.metric_key" />
    </el-select>
    <el-button size="small" type="danger" plain :disabled="!deleteKey" @click="removeCustom">删除目标</el-button>
    <span class="form-hint">删除会同时移除「本项目」与所有竞品列中的同名行</span>
  </div>
  <div class="table-scroll">
    <table class="grid-table">
      <thead>
        <tr>
          <th class="sticky-col metric-col" style="left: 0">指标名称</th>
          <th style="width: 64px" title="本项目最高分 − 核心竞品最高分：≥0.5 L / ≥0.25 A / ≥0 C / 其余 U">LACU</th>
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
        <template v-for="block in blocks" :key="block.code || 'all'">
          <tr v-if="level === 'l2'" class="group-row">
            <td :colspan="entities.length + 2">{{ block.name }}</td>
          </tr>
          <tr v-for="m in block.metrics" :key="m.metric_key">
            <td class="sticky-col metric-col" style="left: 0">
              <input v-if="m.is_custom" class="cell-input" v-model="m.name" style="font-weight: 600" />
              <template v-else>
                <span :title="m.meta?.children?.length ? '三级评价指标：' + m.meta.children.join('、') : ''">{{ m.name }}</span>
              </template>
              <span v-if="m.is_custom" class="tag tag-blue" style="margin-left: 6px">自定义</span>
            </td>
            <td style="text-align: center">
              <span v-if="lacuOf(m)" class="badge" :class="`badge-${lacuOf(m)}`">{{ lacuOf(m) }}</span>
              <span v-else class="muted">—</span>
            </td>
            <td v-for="ent in entities" :key="ent.key" style="min-width: 130px">
              <input
                class="cell-input"
                :value="peekCell(dataset, m.metric_key, ent.key).raw_value"
                placeholder="评分"
                @change="onCellInput(m, ent, $event)"
              />
            </td>
          </tr>
        </template>
        <tr v-if="!dataset.metrics?.length">
          <td :colspan="entities.length + 2" class="muted" style="text-align: center; padding: 18px">指标目录为空</td>
        </tr>
      </tbody>
    </table>
  </div>
</template>
