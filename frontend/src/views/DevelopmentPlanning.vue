<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import * as api from '@/api'
import { useAppStore } from '@/stores/app'
import PanelSection from '@/components/common/PanelSection.vue'
import VersionBar from '@/components/common/VersionBar.vue'
import ProjectInfoPanel from '@/components/planning/ProjectInfoPanel.vue'
import SubProjectPanel from '@/components/planning/SubProjectPanel.vue'
import SupportFilePanel from '@/components/planning/SupportFilePanel.vue'
import VehicleParamTable from '@/components/planning/VehicleParamTable.vue'
import TuningPlanPanel from '@/components/planning/TuningPlanPanel.vue'
import WorkStagePanel from '@/components/planning/WorkStagePanel.vue'
import ProjectNodePanel from '@/components/planning/ProjectNodePanel.vue'
import ProcessControlPanel from '@/components/planning/ProcessControlPanel.vue'
import { useRevisionScope } from '@/composables/useRevisionScope'

const store = useAppStore()
const projects = computed(() => store.projects)
const platforms = computed(() => store.platforms)
const projectId = computed({
  get: () => store.currentProjectId,
  set: (v: string | null) => store.setCurrentProject(v),
})
const planning = ref<any | null>(null)
const loading = ref(false)
const saving = ref(false)
// 版本条状态（Pinia revision store）：readonly = 历史版只读查看；is_editable = 当前草稿可编辑
const { state: versionState } = useRevisionScope('project', projectId, () => loadPlanning())

const newDialog = ref({
  open: false,
  form: { code: '', name: '', brand: null as string | null, platform_id: null as string | null },
})

function emptyVehicleParam() {
  return {
    wheelbase: null, track_width: null, front_axle_load: null, rear_axle_load: null,
    design_mass: null, front_axle_ratio: null, cg_height: null, cg_y: null, iyy: null, izz: null,
    ydi: null, pdi: null, steering_supplier: null, steering_type: null, rear_steering_supplier: null,
    rear_steering_type: null, rear_steering_max_angle: null, energy_type: null, drive_type: null,
    accel_0_100: null, ev_range: null, front_mount_layout: null, front_mount_type: null,
    front_hydraulic_mount_position: null, rear_mount_layout: null, rear_mount_type: null,
    rear_hydraulic_mount_position: null,
  }
}

async function loadProjects() {
  const [, plList] = await Promise.all([store.ensureProjects(true), store.ensurePlatforms()])
  const exists = projects.value.find((p) => p.id === store.currentProjectId)
  const target = exists || projects.value[0]
  if (target) {
    store.setCurrentProject(target.id)
    await loadPlanning()
  } else {
    store.setCurrentProject(null)
    planning.value = null
  }
  return plList
}

async function loadPlanning() {
  if (!projectId.value) return
  loading.value = true
  try {
    const revisionId = versionState.value.readonly ? versionState.value.revision_id : undefined
    planning.value = await api.getPlanning(projectId.value, revisionId)
  } catch (e: any) {
    ElMessage.error(e.message)
  } finally {
    loading.value = false
  }
}

async function selectProject(id: string) {
  store.setCurrentProject(id)
  await loadPlanning()
}

async function createNewProject() {
  const f = newDialog.value.form
  if (!f.code.trim()) {
    ElMessage.warning('请输入项目代号')
    return
  }
  try {
    const created = await api.createProject(f)
    newDialog.value.open = false
    newDialog.value.form = { code: '', name: '', brand: null, platform_id: null }
    await store.ensureProjects(true)
    store.setCurrentProject(created.project.id)
    planning.value = created
    ElMessage.success('项目已创建')
  } catch (e: any) {
    ElMessage.error(e.message)
  }
}

async function removeProject() {
  if (!projectId.value) return
  try {
    await ElMessageBox.confirm('删除项目会同时删除其子项目与目标定义数据，确定删除？', '删除项目', { type: 'warning' })
  } catch {
    return
  }
  try {
    await api.deleteProject(projectId.value)
    ElMessage.success('项目已删除')
    await loadProjects()
  } catch (e: any) {
    ElMessage.error(e.message)
  }
}

function onProjectPlatformChange(platformId: string | null) {
  if (!planning.value) return
  // 平台选择后联动同步到各子项目
  for (const sp of planning.value.sub_projects) {
    sp.platform_id = platformId
    sp.front_suspension = null
    sp.rear_suspension = null
  }
}

function addSubProject() {
  if (!planning.value) return
  planning.value.sub_projects.push({
    id: null,
    name: '',
    platform_id: planning.value.project.platform_id,
    platform_name: platforms.value.find((p) => p.id === planning.value.project.platform_id)?.name || null,
    front_suspension: null,
    rear_suspension: null,
    vehicle_param: emptyVehicleParam(),
    tuning_plans: [],
    work_stage: { category: null, stages: {} },
    project_node: { nodes: {} },
    process_controls: [],
  })
}

function cleanRefsInCellMap(map: any, removedId: string) {
  if (!map) return
  for (const key of Object.keys(map)) {
    const cell = map[key]
    if (cell && cell.state === 'same_as' && cell.ref === removedId) {
      map[key] = { ...cell, state: null, ref: null }
    }
  }
}

function removeSubProject(idx: number) {
  if (!planning.value) return
  const sp = planning.value.sub_projects[idx]
  const removedId = sp.id
  if (removedId) {
    for (const other of planning.value.sub_projects) {
      if (other === sp) continue
      cleanRefsInCellMap(other.work_stage?.stages, removedId)
      cleanRefsInCellMap(other.project_node?.nodes, removedId)
      for (const pc of other.process_controls || []) cleanRefsInCellMap(pc.items, removedId)
      for (const plan of other.tuning_plans || []) {
        const r = plan.result || {}
        if (r.mode === 'same_as' && r.same_as_sub_project_id === removedId) r.mode = null
        if (r.mode === 'borrow' && r.borrow_sub_project_id === removedId) r.mode = null
      }
    }
  }
  planning.value.sub_projects.splice(idx, 1)
}

function addSupportFile() {
  planning.value?.support_files.push({ record_key: null, file_type: null, file_no: null, file_name: null, attachment: null })
}

function removeSupportFile(idx: number) {
  planning.value?.support_files.splice(idx, 1)
}

function validate(): string | null {
  const p = planning.value
  if (!p) return null
  if (!(p.project.code || '').trim()) return '项目代号不能为空'
  const imp = p.project.improvement || {}
  if (imp.has === true && !(imp.directions || []).length) return '性能提升点选择「有」时至少勾选一个方向'
  const names = new Set<string>()
  for (const sp of p.sub_projects) {
    const name = (sp.name || '').trim()
    if (!name) return '子项目名称不能为空'
    if (names.has(name)) return `子项目名称重复：${name}`
    names.add(name)
  }
  for (const sp of p.sub_projects) {
    for (const plan of sp.tuning_plans || []) {
      const r = plan.result || {}
      if (r.mode === 'other' && !(r.other_note || '').trim()) {
        return `调校策划「${sp.name}」的「其它」结果必须填写补充说明`
      }
    }
  }
  return null
}

function collectTireNotices(): string[] {
  const out: string[] = []
  const re = /^\d{3}\/\d{2}\s?R\d{2}(\.\d)?$/i
  for (const sp of planning.value?.sub_projects || []) {
    for (const plan of sp.tuning_plans || []) {
      if (plan.kind !== 'tire') continue
      for (const [field, label] of [['tire_front_model', '前轮胎型号'], ['tire_rear_model', '后轮胎型号']] as const) {
        const v = plan[field]
        if (v && !re.test(String(v).trim())) out.push(`${sp.name} ${label}「${v}」格式不规范`)
      }
    }
  }
  return out
}

async function save() {
  if (!planning.value || !projectId.value) return
  if (versionState.value.readonly) {
    ElMessage.warning('历史版为只读快照，不支持保存；如需调整请先回到当前版本')
    return
  }
  if (!versionState.value.is_editable) {
    ElMessage.warning('当前版本已提交审批，待审批期间不可编辑')
    return
  }
  const err = validate()
  if (err) {
    ElMessage.error(err)
    return
  }
  saving.value = true
  try {
    const p = planning.value
    const payload = {
      project: { ...p.project },
      sub_projects: p.sub_projects.map((sp: any) => ({
        id: sp.id ?? null,
        name: sp.name,
        platform_id: sp.platform_id,
        front_suspension: sp.front_suspension,
        rear_suspension: sp.rear_suspension,
        vehicle_param: sp.vehicle_param,
        tuning_plans: (sp.tuning_plans || []).map((plan: any) => {
          const { record_key, ...rest } = plan
          return rest
        }),
        work_stage: sp.work_stage,
        project_node: sp.project_node,
        process_controls: (sp.process_controls || []).map((pc: any) => ({
          stage_code: pc.stage_code,
          category: pc.category,
          items: pc.items || {},
        })),
      })),
      support_files: (p.support_files || []).map((f: any) => {
        const { record_key, ...rest } = f
        return rest
      }),
    }
    planning.value = await api.savePlanning(projectId.value, payload)
    await store.ensureProjects(true)
    const notices = collectTireNotices()
    if (notices.length) {
      ElMessage.warning(`已保存，但轮胎型号需确认：${notices[0]}${notices.length > 1 ? ` 等 ${notices.length} 项` : ''}`)
    } else {
      ElMessage.success('保存成功')
    }
  } catch (e: any) {
    ElMessage.error(e.message)
  } finally {
    saving.value = false
  }
}

onMounted(() => {
  loadProjects().catch((e) => ElMessage.error(e.message))
})
</script>

<template>
  <header class="page-header">
    <h1 class="page-title">开发策划<span class="page-subtitle">项目级 · 设计输入 / 调校策划 / 工作阶段 / 开发进程</span></h1>
    <div class="header-spacer"></div>
    <el-select v-model="projectId" placeholder="选择项目" style="width: 250px" @change="selectProject">
      <el-option v-for="p in projects" :key="p.id" :label="`${p.code} · ${p.name || '未命名'}`" :value="p.id" />
    </el-select>
    <el-button @click="newDialog.open = true">新建项目</el-button>
    <el-button type="danger" plain :disabled="!projectId" @click="removeProject">删除项目</el-button>
    <VersionBar v-if="projectId" owner-type="project" :owner-id="projectId" />
  </header>

  <div class="page-body" v-loading="loading">
    <template v-if="planning">
      <!-- 设计输入 -->
      <PanelSection title="设计输入" :default-open="true">
        <PanelSection title="项目信息" :default-open="true">
          <ProjectInfoPanel
            :project="planning.project"
            :constants="planning.constants"
            :platforms="platforms"
            @platform-change="onProjectPlatformChange"
          />
        </PanelSection>

        <PanelSection title="子项目" :default-open="true">
          <SubProjectPanel
            :sub-projects="planning.sub_projects"
            :platforms="platforms"
            :platform-options="planning.platform_options"
            @add="addSubProject"
            @remove="removeSubProject"
          />
        </PanelSection>

        <PanelSection title="支撑文件" :default-open="true">
          <SupportFilePanel
            :files="planning.support_files"
            :constants="planning.constants"
            @add="addSupportFile"
            @remove="removeSupportFile"
          />
        </PanelSection>

        <PanelSection title="整车参数及配置表" :default-open="true">
          <VehicleParamTable
            :sub-projects="planning.sub_projects"
            :constants="planning.constants"
            :platforms="platforms"
            :platform-options="planning.platform_options"
          />
        </PanelSection>
      </PanelSection>

      <!-- 调校策划 -->
      <PanelSection title="调校策划" tag="减振器 / 弹簧&稳定杆 / 轮胎 / 转向" :default-open="true">
        <TuningPlanPanel :sub-projects="planning.sub_projects" :project="planning.project" :constants="planning.constants" />
      </PanelSection>

      <!-- 工作阶段策划 -->
      <PanelSection title="工作阶段策划" tag="20 个阶段 · 是 / 否 / 视同" :default-open="true">
        <WorkStagePanel :sub-projects="planning.sub_projects" :constants="planning.constants" />
      </PanelSection>

      <!-- 开发进程策划 -->
      <PanelSection title="开发进程策划" :default-open="true">
        <PanelSection title="项目节点" :default-open="true">
          <ProjectNodePanel :sub-projects="planning.sub_projects" :constants="planning.constants" />
        </PanelSection>
        <PanelSection title="进程管控表工作策划" :default-open="true">
          <ProcessControlPanel :sub-projects="planning.sub_projects" :constants="planning.constants" />
        </PanelSection>
      </PanelSection>
    </template>
    <div v-else-if="!loading" class="empty-state">
      暂无项目。点击右上角「新建项目」开始，或运行后端种子脚本生成演示项目。
    </div>
  </div>

  <div v-if="planning" class="footer-bar">
    <span class="form-hint">
      <template v-if="versionState.readonly">正在只读查看历史版 V{{ versionState.readonly_rev_no }}，不可保存。</template>
      <template v-else-if="!versionState.is_editable">当前版本 V{{ versionState.rev_no }} 待审批中，不可编辑。</template>
      <template v-else>保存草稿 V{{ versionState.rev_no }}：整页聚合保存（项目 + 子项目 + 全部子表在一次事务内提交），保存后可在右上角提交审批。</template>
    </span>
    <el-button type="primary" :loading="saving" :disabled="!versionState.is_editable" @click="save">保存草稿</el-button>
  </div>

  <el-dialog v-model="newDialog.open" title="新建项目" width="460px" :close-on-click-modal="false">
    <div class="form-grid cols-3" style="grid-template-columns: 1fr">
      <div class="form-item">
        <label class="form-label">项目代号<span class="req">*</span></label>
        <el-input v-model="newDialog.form.code" placeholder="如 VP2" />
      </div>
      <div class="form-item">
        <label class="form-label">项目名称</label>
        <el-input v-model="newDialog.form.name" placeholder="项目名称" />
      </div>
      <div class="form-item">
        <label class="form-label">品牌</label>
        <el-select v-model="newDialog.form.brand" clearable placeholder="请选择">
          <el-option v-for="b in planning?.constants?.brands || ['王朝', '海洋', '腾势', '仰望', '方程豹']" :key="b" :label="b" :value="b" />
        </el-select>
      </div>
      <div class="form-item">
        <label class="form-label">所属平台</label>
        <el-select v-model="newDialog.form.platform_id" clearable placeholder="可选">
          <el-option v-for="p in platforms" :key="p.id" :label="p.name" :value="p.id" />
        </el-select>
      </div>
    </div>
    <template #footer>
      <div class="dialog-footer">
        <el-button @click="newDialog.open = false">取消</el-button>
        <el-button type="primary" @click="createNewProject">创建</el-button>
      </div>
    </template>
  </el-dialog>
</template>
