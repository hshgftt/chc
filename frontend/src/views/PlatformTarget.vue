<script setup lang="ts">
import { computed, nextTick, onMounted, reactive, ref } from 'vue'
import { useRoute } from 'vue-router'
import { ElMessage } from 'element-plus'
import * as api from '@/api'
import PanelSection from '@/components/common/PanelSection.vue'
import VersionBar from '@/components/common/VersionBar.vue'
import StylePositionPanel from '@/components/target/StylePositionPanel.vue'
import VehicleBasicTable from '@/components/target/VehicleBasicTable.vue'
import SubjectiveTable from '@/components/target/SubjectiveTable.vue'
import ObjectiveTable from '@/components/target/ObjectiveTable.vue'
import { getDataset } from '@/utils/targetState'
import { useRevisionScope } from '@/composables/useRevisionScope'

const route = useRoute()
const platformId = computed(() => String(route.params.platformId || ''))

const data = ref<any | null>(null)
const loading = ref(false)
const saving = ref(false)
const { state: versionState } = useRevisionScope('platform', platformId, () => loadTarget())

const openPanels = reactive<Record<string, boolean>>({
  info: true,
  competitors: true,
  vehicle: true,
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
  { id: 'sec-info', label: '平台信息与性能定位', level: 1, key: 'info' },
  { id: 'sec-competitors', label: '平台方案与竞品车', level: 1, key: 'competitors' },
  { id: 'sec-vehicle', label: '车辆基本信息（含对比）', level: 1, key: 'vehicle' },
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

const positionMeta = computed(() => {
  const map: Record<string, any> = {}
  for (const m of data.value?.options?.market_positions || []) map[m.code] = m
  return map
})

async function loadTarget() {
  if (!platformId.value) return
  loading.value = true
  try {
    const revisionId = versionState.value.readonly ? versionState.value.revision_id : undefined
    data.value = await api.getPlatformTarget(platformId.value, revisionId)
  } catch (e: any) {
    ElMessage.error(e.message)
  } finally {
    loading.value = false
  }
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
  if (!data.value) return
  const d = data.value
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
  const entities = d.entities.filter((e: any) => e.role === 'self' || e.vehicle_id)
  const validKeys = new Set(entities.map((e: any) => e.key))
  const cells: Record<string, Record<string, Record<string, any>>> = {}
  for (const dataset of d.datasets) {
    for (const [mk, cols] of Object.entries(dataset.cells || {})) {
      for (const [ek, cell] of Object.entries(cols as Record<string, any>)) {
        if (!validKeys.has(ek)) continue
        const ent = entities.find((e: any) => e.key === ek)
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
    data.value = await api.savePlatformTarget(platformId.value, payload)
    ElMessage.success('保存成功')
  } catch (e: any) {
    ElMessage.error(e.message)
  } finally {
    saving.value = false
  }
}

onMounted(loadTarget)
</script>

<template>
  <header class="page-header">
    <h1 class="page-title">
      平台目标
      <span class="page-subtitle">平台开发 / {{ data?.platform?.name || '加载中…' }} · 平台性能定位 / 竞品对比 / 竞争力与 LACU</span>
    </h1>
    <div class="header-spacer"></div>
    <span v-if="data?.platform" class="tag tag-blue">{{ data.platform.name }}</span>
    <span v-if="data?.platform?.platform_type" class="tag">{{ data.platform.platform_type }}</span>
    <VersionBar owner-type="platform" :owner-id="platformId" />
  </header>

  <div class="page-body target-body" v-loading="loading">
    <template v-if="data">
      <!-- 平台信息与性能定位 -->
      <PanelSection v-model:model-value="openPanels.info" title="平台信息与性能定位" :anchor-id="'sec-info'">
        <div class="form-grid cols-3">
          <div class="form-item">
            <label class="form-label">平台名称</label>
            <el-input :model-value="data.platform.name" disabled />
          </div>
          <div class="form-item">
            <label class="form-label">平台类型</label>
            <el-input :model-value="data.platform.platform_type || '—'" disabled />
          </div>
          <div class="form-item">
            <label class="form-label">是否分高低车</label>
            <el-input :model-value="data.platform.has_high_low ? '是' : '否'" disabled />
          </div>
          <div class="form-item">
            <label class="form-label">平台性能定位</label>
            <div class="inline-row">
              <el-select v-model="data.definition.market_position" clearable placeholder="选择 L / A / C / U" style="width: 180px">
                <el-option v-for="m in data.options.market_positions" :key="m.code" :label="`${m.code} · ${m.label}`" :value="m.code" />
              </el-select>
              <span v-if="data.definition.market_position" class="badge" :class="`badge-${data.definition.market_position}`">
                {{ data.definition.market_position }} · {{ positionMeta[data.definition.market_position]?.label }}
              </span>
            </div>
          </div>
          <div class="form-item span-2">
            <label class="form-label">悬架 / 动力总成方案（来自平台结构接口）</label>
            <div>
              <span v-for="s in data.platform.suspension_schemes || []" :key="s" class="tag" style="margin: 0 4px 4px 0">{{ s }}</span>
              <span v-for="s in data.platform.powertrain_schemes || []" :key="s" class="tag tag-blue" style="margin: 0 4px 4px 0">{{ s }}</span>
              <span v-if="!(data.platform.suspension_schemes || []).length && !(data.platform.powertrain_schemes || []).length" class="muted">—</span>
            </div>
          </div>
          <div class="form-item span-4">
            <label class="form-label">平台目标定义原则</label>
            <el-input
              v-model="data.definition.principles"
              type="textarea"
              :rows="3"
              placeholder="填写平台目标定义原则，例如：以核心竞品为基准，平台目标整体达到 A 级及以上…"
            />
          </div>
        </div>
      </PanelSection>

      <!-- 平台方案与竞品车 -->
      <PanelSection
        v-model:model-value="openPanels.competitors"
        title="平台方案与竞品车"
        tag="竞品车可多台增删；选车后自动带入指标"
        :anchor-id="'sec-competitors'"
      >
        <StylePositionPanel
          :data="data"
          :definition="data.definition"
          :context="data.context"
          :vehicles="data.vehicles"
          mode="platform"
        />
      </PanelSection>

      <!-- 车辆基本信息（含对比列） -->
      <PanelSection
        v-model:model-value="openPanels.vehicle"
        title="车辆基本信息"
        tag="本平台列可手填；对比列 = 本平台 − 核心竞品（实时计算）"
        :anchor-id="'sec-vehicle'"
      >
        <VehicleBasicTable v-if="dsVehicleBasic" :dataset="dsVehicleBasic" :entities="data.entities" self-editable show-compare />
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
      <PanelSection v-model:model-value="openPanels.objective" title="目标设定 · 客观性能目标" tag="平台场景不启用 BDS 自动填充" :anchor-id="'sec-objective'">
        <PanelSection v-model:model-value="openPanels.objRide" title="平顺性客观目标定义" :anchor-id="'sec-obj-ride'">
          <ObjectiveTable v-if="dsRide" :dataset="dsRide" :entities="data.entities" :formats="data.options.metric_formats" />
        </PanelSection>
        <PanelSection v-model:model-value="openPanels.objHandling" title="操稳客观目标定义" :anchor-id="'sec-obj-handling'">
          <ObjectiveTable v-if="dsHandling" :dataset="dsHandling" :entities="data.entities" :formats="data.options.metric_formats" />
        </PanelSection>
        <PanelSection v-model:model-value="openPanels.objSteering" title="转向客观目标定义" :anchor-id="'sec-obj-steering'">
          <ObjectiveTable v-if="dsSteering" :dataset="dsSteering" :entities="data.entities" :formats="data.options.metric_formats" />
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
            <el-input v-model="data.definition.data_sources.handling_source" placeholder="如 平台操稳客观测试报告" />
          </div>
          <div class="form-item">
            <label class="form-label">舒适客观测试数据来源</label>
            <el-input v-model="data.definition.data_sources.ride_source" placeholder="如 平台平顺性客观测试报告" />
          </div>
          <div class="form-item span-4">
            <label class="form-label">备注</label>
            <el-input v-model="data.definition.notes" type="textarea" :rows="2" placeholder="备注说明" />
          </div>
        </div>
      </PanelSection>
    </template>
    <div v-else-if="!loading" class="empty-state">平台不存在或加载失败。</div>
  </div>

  <div v-if="data" class="footer-bar">
    <span class="form-hint">
      <template v-if="versionState.readonly">正在只读查看历史版 V{{ versionState.readonly_rev_no }}，不可保存。</template>
      <template v-else-if="!versionState.is_editable">当前版本 V{{ versionState.rev_no }} 待审批中，不可编辑。</template>
      <template v-else>保存草稿 V{{ versionState.rev_no }}：本平台目标（definition / 实体列 / 矩阵单元格 / 自定义目标），写入 owner=platform 的值层。</template>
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
