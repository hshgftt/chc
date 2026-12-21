<script setup lang="ts">
import { computed, nextTick, onMounted, reactive, ref } from 'vue'
import { ElMessage } from 'element-plus'
import * as api from '@/api'
import { useAppStore } from '@/stores/app'
import PanelSection from '@/components/common/PanelSection.vue'
import VersionBar from '@/components/common/VersionBar.vue'
import StylePositionPanel from '@/components/target/StylePositionPanel.vue'
import VehicleBasicTable from '@/components/target/VehicleBasicTable.vue'
import SubjectiveTable from '@/components/target/SubjectiveTable.vue'
import ObjectiveTable from '@/components/target/ObjectiveTable.vue'
import { getDataset } from '@/utils/targetState'
import { useRevisionScope } from '@/composables/useRevisionScope'

const store = useAppStore()
const projects = computed(() => store.projects)
const projectId = computed({
  get: () => store.currentProjectId,
  set: (v: string | null) => store.setCurrentProject(v),
})
const subProjects = ref<any[]>([])
const subProjectId = computed({
  get: () => store.currentSubProjectId,
  set: (v: string | null) => store.setCurrentSubProject(v),
})
const data = ref<any | null>(null)
const loading = ref(false)
const saving = ref(false)
const { state: versionState } = useRevisionScope('sub_project', subProjectId, () => loadTarget())

const openPanels = reactive<Record<string, boolean>>({
  style: true,
  vehicle: true,
  principle: true,
  subjective: true,
  subL1: true,
  subL2: true,
  objective: true,
  objRide: true,
  objHandling: true,
  objSteering: true,
  sources: true,
})

const anchors = [
  { id: 'sec-style', label: '车型风格定义与市场定位', level: 1, key: 'style' },
  { id: 'sec-vehicle', label: '车辆基本信息', level: 1, key: 'vehicle' },
  { id: 'sec-principle', label: '目标定义原则', level: 1, key: 'principle' },
  { id: 'sec-subjective', label: '目标设定 · 主观性能目标', level: 1, key: 'subjective' },
  { id: 'sec-sub-l1', label: '主观一级目标定义', level: 2, key: 'subL1' },
  { id: 'sec-sub-l2', label: '主观二级目标定义', level: 2, key: 'subL2' },
  { id: 'sec-objective', label: '目标设定 · 客观性能目标', level: 1, key: 'objective' },
  { id: 'sec-obj-ride', label: '平顺性客观目标定义', level: 2, key: 'objRide' },
  { id: 'sec-obj-handling', label: '操稳客观目标定义', level: 2, key: 'objHandling' },
  { id: 'sec-obj-steering', label: '转向客观目标定义', level: 2, key: 'objSteering' },
  { id: 'sec-sources', label: '数据来源与备注', level: 1, key: 'sources' },
]

const allExpanded = computed(() => anchors.every((a) => openPanels[a.key]))
const anyExpanded = computed(() => anchors.some((a) => openPanels[a.key]))

function expandAll() {
  anchors.forEach((a) => (openPanels[a.key] = true))
}
function collapseAll() {
  anchors.forEach((a) => (openPanels[a.key] = false))
}
function goAnchor(a: { id: string; key: string }) {
  openPanels[a.key] = true
  nextTick(() => {
    document.getElementById(a.id)?.scrollIntoView({ behavior: 'smooth', block: 'start' })
  })
}
function toggleAnchor(a: { key: string }) {
  openPanels[a.key] = !openPanels[a.key]
}

const ds = (code: string) => computed(() => getDataset(data.value, code))

const dsVehicleBasic = ds('target.vehicle_basic')
const dsSubL1 = ds('target.subjective_l1')
const dsSubL2 = ds('target.subjective_l2')
const dsRide = ds('target.objective_ride')
const dsHandling = ds('target.objective_handling')
const dsSteering = ds('target.objective_steering')

async function loadTarget() {
  if (!subProjectId.value) {
    data.value = null
    return
  }
  loading.value = true
  try {
    const revisionId = versionState.value.readonly ? versionState.value.revision_id : undefined
    data.value = await api.getTargetDefinition(subProjectId.value, revisionId)
  } catch (e: any) {
    ElMessage.error(e.message)
  } finally {
    loading.value = false
  }
}

async function selectProject(id: string) {
  store.setCurrentProject(id)
  const planning = await api.getPlanning(id)
  subProjects.value = planning.sub_projects
  const target = subProjects.value.find((s: any) => s.id === store.currentSubProjectId) || subProjects.value[0]
  store.setCurrentSubProject(target ? target.id : null)
  await loadTarget()
}

async function selectSubProject(id: string) {
  store.setCurrentSubProject(id)
  await loadTarget()
}

async function save() {
  if (versionState.value.readonly) {
    ElMessage.warning('历史版为只读快照，不支持保存；如需调整请先回到当前版本')
    return
  }
  if (!versionState.value.is_editable) {
    ElMessage.warning('当前版本已提交审批，待审批期间不可编辑')
    return
  }
  if (!data.value || !subProjectId.value) return
  const d = data.value
  // 自定义目标校验与收集
  const customMetrics: any[] = []
  for (const dataset of d.datasets) {
    for (const m of dataset.metrics || []) {
      if (!m.is_custom) continue
      if (!(m.name || '').trim()) {
        ElMessage.error('自定义目标名称不能为空')
        return
      }
      customMetrics.push({
        metric_key: m.metric_key,
        dataset: dataset.code,
        group_code: m.group_code,
        name: m.name.trim(),
        sort_order: 950,
      })
    }
  }
  // 未选车且非本项目的临时实体不保存
  const entities = d.entities.filter((e: any) => e.role === 'self' || e.vehicle_id)
  const validKeys = new Set(entities.map((e: any) => e.key))
  const cells: Record<string, Record<string, Record<string, any>>> = {}
  for (const dataset of d.datasets) {
    for (const [mk, cols] of Object.entries(dataset.cells || {})) {
      for (const [ek, cell] of Object.entries(cols as Record<string, any>)) {
        if (!validKeys.has(ek)) continue
        const ent = entities.find((e: any) => e.key === ek)
        if (dataset.code === 'target.vehicle_basic' && ent.role === 'self') continue
        const raw = cell.raw_value ?? ''
        if (raw === '' && !cell.format) continue
        if (!cells[dataset.code]) cells[dataset.code] = {}
        if (!cells[dataset.code][mk]) cells[dataset.code][mk] = {}
        cells[dataset.code][mk][ek] = {
          raw_value: raw,
          format: ent.role === 'self' ? cell.format ?? null : null,
        }
      }
    }
  }
  const payload = {
    definition: {
      market_position: d.definition.market_position ?? null,
      principles: d.definition.principles ?? null,
      data_sources: d.definition.data_sources || {},
      attachments: d.definition.attachments || [],
      notes: d.definition.notes ?? null,
    },
    entities: entities.map((e: any, i: number) => ({
      key: e.key,
      role: e.role,
      vehicle_id: e.vehicle_id ?? null,
      name: e.name || '',
      sort_order: e.sort_order ?? i,
    })),
    cells,
    custom_metrics: customMetrics,
  }
  saving.value = true
  try {
    data.value = await api.saveTargetDefinition(subProjectId.value, payload)
    ElMessage.success('保存成功')
  } catch (e: any) {
    ElMessage.error(e.message)
  } finally {
    saving.value = false
  }
}

onMounted(async () => {
  try {
    await store.ensureProjects(true)
    const target = projects.value.find((p) => p.id === store.currentProjectId) || projects.value[0]
    if (target) await selectProject(target.id)
  } catch (e: any) {
    ElMessage.error(e.message)
  }
})
</script>

<template>
  <header class="page-header">
    <h1 class="page-title">目标定义<span class="page-subtitle">子项目级 · 主客观目标 / 竞品对比 / 竞争力与 LACU</span></h1>
    <div class="header-spacer"></div>
    <el-select v-model="projectId" placeholder="选择项目" style="width: 210px" @change="selectProject">
      <el-option v-for="p in projects" :key="p.id" :label="`${p.code} · ${p.name || '未命名'}`" :value="p.id" />
    </el-select>
    <el-select v-model="subProjectId" placeholder="选择子项目" style="width: 170px" :disabled="!subProjects.length" @change="selectSubProject">
      <el-option v-for="s in subProjects" :key="s.id" :label="s.name" :value="s.id" />
    </el-select>
    <VersionBar v-if="subProjectId" owner-type="sub_project" :owner-id="subProjectId" />
  </header>

  <div class="page-body target-body" v-loading="loading">
    <template v-if="data">
      <!-- 车型风格定义与市场定位 -->
      <PanelSection v-model:model-value="openPanels.style" title="车型风格定义与市场定位" :anchor-id="'sec-style'">
        <StylePositionPanel :data="data" :definition="data.definition" :context="data.context" :vehicles="data.vehicles" />
      </PanelSection>

      <!-- 车辆基本信息 -->
      <PanelSection
        v-model:model-value="openPanels.vehicle"
        title="车辆基本信息"
        tag="本项目列由开发策划派生（只读）；竞品列由车辆库带入"
        :anchor-id="'sec-vehicle'"
      >
        <VehicleBasicTable v-if="dsVehicleBasic" :dataset="dsVehicleBasic" :entities="data.entities" />
      </PanelSection>

      <!-- 目标定义原则 -->
      <PanelSection v-model:model-value="openPanels.principle" title="目标定义原则" :anchor-id="'sec-principle'">
        <el-input
          v-model="data.definition.principles"
          type="textarea"
          :rows="3"
          placeholder="填写目标定义原则，例如：以核心竞品为基准，操控性能达到同级领先水平…"
        />
      </PanelSection>

      <!-- 主观性能目标 -->
      <PanelSection v-model:model-value="openPanels.subjective" title="目标设定 · 主观性能目标" :anchor-id="'sec-subjective'">
        <PanelSection v-model:model-value="openPanels.subL1" title="主观一级目标定义" tag="LACU 自动计算" :anchor-id="'sec-sub-l1'">
          <SubjectiveTable v-if="dsSubL1" :dataset="dsSubL1" :entities="data.entities" level="l1" />
        </PanelSection>
        <PanelSection v-model:model-value="openPanels.subL2" title="主观二级目标定义" tag="可新增 / 删除自定义目标" :anchor-id="'sec-sub-l2'">
          <SubjectiveTable v-if="dsSubL2" :dataset="dsSubL2" :entities="data.entities" level="l2" />
        </PanelSection>
      </PanelSection>

      <!-- 客观性能目标 -->
      <PanelSection v-model:model-value="openPanels.objective" title="目标设定 · 客观性能目标" :anchor-id="'sec-objective'">
        <PanelSection v-model:model-value="openPanels.objRide" title="平顺性客观目标定义" :anchor-id="'sec-obj-ride'">
          <ObjectiveTable v-if="dsRide" :dataset="dsRide" :entities="data.entities" :formats="data.options.metric_formats" :sub-project-id="data.sub_project.id" />
        </PanelSection>
        <PanelSection v-model:model-value="openPanels.objHandling" title="操稳客观目标定义" :anchor-id="'sec-obj-handling'">
          <ObjectiveTable v-if="dsHandling" :dataset="dsHandling" :entities="data.entities" :formats="data.options.metric_formats" :sub-project-id="data.sub_project.id" />
        </PanelSection>
        <PanelSection v-model:model-value="openPanels.objSteering" title="转向客观目标定义" :anchor-id="'sec-obj-steering'">
          <ObjectiveTable v-if="dsSteering" :dataset="dsSteering" :entities="data.entities" :formats="data.options.metric_formats" :sub-project-id="data.sub_project.id" />
        </PanelSection>
      </PanelSection>

      <!-- 数据来源与备注 -->
      <PanelSection v-model:model-value="openPanels.sources" title="数据来源与备注" :anchor-id="'sec-sources'">
        <div class="form-grid cols-3">
          <div class="form-item">
            <label class="form-label">主观评价数据来源</label>
            <el-input v-model="data.definition.data_sources.subjective_source" placeholder="如 VD 主观评价数据库" />
          </div>
          <div class="form-item">
            <label class="form-label">操稳客观测试数据来源</label>
            <el-input v-model="data.definition.data_sources.handling_source" placeholder="如 操稳客观测试报告" />
          </div>
          <div class="form-item">
            <label class="form-label">舒适客观测试数据来源</label>
            <el-input v-model="data.definition.data_sources.ride_source" placeholder="如 平顺性客观测试报告" />
          </div>
          <div class="form-item span-4">
            <label class="form-label">目标定义备注</label>
            <el-input v-model="data.definition.notes" type="textarea" :rows="2" placeholder="备注说明" />
          </div>
        </div>
      </PanelSection>
    </template>
    <div v-else-if="!loading" class="empty-state">
      当前项目还没有子项目。请先到「开发策划」页添加子项目并保存，再回来维护目标定义。
    </div>
  </div>

  <div v-if="data" class="footer-bar">
    <span class="form-hint">
      <template v-if="versionState.readonly">正在只读查看历史版 V{{ versionState.readonly_rev_no }}，不可保存。</template>
      <template v-else-if="!versionState.is_editable">当前版本 V{{ versionState.rev_no }} 待审批中，不可编辑。</template>
      <template v-else>保存草稿 V{{ versionState.rev_no }}：本子项目目标定义（definition / 实体列 / 矩阵单元格 / 自定义目标），不修改开发策划数据。</template>
    </span>
    <el-button type="primary" :loading="saving" :disabled="!versionState.is_editable" @click="save">保存草稿</el-button>
  </div>

  <!-- 右侧锚点导航 -->
  <aside class="anchor-nav">
    <div class="anchor-title">
      <span>页面导航</span>
      <span class="inline-row" style="gap: 4px">
        <el-button link type="primary" size="small" :disabled="allExpanded" @click="expandAll">全展</el-button>
        <el-button link type="primary" size="small" :disabled="!anyExpanded" @click="collapseAll">全折</el-button>
      </span>
    </div>
    <div
      v-for="a in anchors"
      :key="a.id"
      class="anchor-item"
      :class="`lv${a.level}`"
      @click="goAnchor(a)"
    >
      <span class="anchor-arrow" @click.stop="toggleAnchor(a)">{{ openPanels[a.key] ? '▾' : '▸' }}</span>
      <span>{{ a.label }}</span>
    </div>
  </aside>
</template>
