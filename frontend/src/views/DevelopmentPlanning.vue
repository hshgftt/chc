<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { ElMessageBox } from 'element-plus'
import { useAppStore } from '@/stores/app'
import { usePlanningStore } from '@/stores/planning'
import { useToastStore } from '@/stores/toast'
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

/**
 * 开发策划页：业务数据 / 校验 / 保存全部收敛到 Pinia planning store；
 * 本组件只保留页面级 UI（弹窗、确认框）与版本条接入。
 */
const app = useAppStore()
const planning = usePlanningStore()
const toast = useToastStore()

const projects = computed(() => app.projects)
const platforms = computed(() => app.platforms)
const projectId = computed({
  get: () => app.currentProjectId,
  set: (v: string | null) => app.setCurrentProject(v),
})
// 版本条状态（Pinia revision store）：readonly = 历史版只读查看；is_editable = 当前草稿可编辑
const { state: versionState } = useRevisionScope('project', projectId, () =>
  planning.load(
    projectId.value,
    versionState.value.readonly ? versionState.value.revision_id : undefined,
  ),
)

const newDialog = ref({
  open: false,
  form: { code: '', name: '', brand: null as string | null, platform_id: null as string | null },
})

async function selectProject(id: string) {
  await planning.selectProject(id)
}

async function createNewProject() {
  const f = newDialog.value.form
  if (!f.code.trim()) {
    toast.push('请输入项目代号', 'warn')
    return
  }
  try {
    await planning.createProject({ ...f })
    newDialog.value.open = false
    newDialog.value.form = { code: '', name: '', brand: null, platform_id: null }
  } catch (e: any) {
    toast.push(e.message || '创建项目失败', 'err')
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
    await planning.removeProject()
  } catch (e: any) {
    toast.push(e.message || '删除项目失败', 'err')
  }
}

async function save() {
  if (!planning.view) return
  if (versionState.value.readonly) {
    toast.push('历史版为只读快照，不支持保存；如需调整请先回到当前版本', 'warn')
    return
  }
  if (!versionState.value.is_editable) {
    toast.push('当前版本已提交审批，待审批期间不可编辑', 'warn')
    return
  }
  await planning.save()
}

onMounted(() => {
  void planning.boot()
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

  <div class="page-body" v-loading="planning.loading">
    <template v-if="planning.view">
      <!-- 设计输入 -->
      <PanelSection title="设计输入" :default-open="true">
        <PanelSection title="项目信息" :default-open="true">
          <ProjectInfoPanel
            :project="planning.project"
            :constants="planning.constants"
            :platforms="platforms"
            @platform-change="planning.onProjectPlatformChange"
          />
        </PanelSection>

        <PanelSection title="子项目" :default-open="true">
          <SubProjectPanel
            :sub-projects="planning.subProjects"
            :platforms="platforms"
            :platform-options="planning.platformOptions"
            @add="planning.addSubProject"
            @remove="planning.removeSubProject"
          />
        </PanelSection>

        <PanelSection title="支撑文件" :default-open="true">
          <SupportFilePanel
            :files="planning.supportFiles"
            :constants="planning.constants"
            @add="planning.addSupportFile"
            @remove="planning.removeSupportFile"
          />
        </PanelSection>

        <PanelSection title="整车参数及配置表" :default-open="true">
          <VehicleParamTable
            :sub-projects="planning.subProjects"
            :constants="planning.constants"
            :platforms="platforms"
            :platform-options="planning.platformOptions"
          />
        </PanelSection>
      </PanelSection>

      <!-- 调校策划 -->
      <PanelSection title="调校策划" tag="减振器 / 弹簧&稳定杆 / 轮胎 / 转向" :default-open="true">
        <TuningPlanPanel :sub-projects="planning.subProjects" :project="planning.project" :constants="planning.constants" />
      </PanelSection>

      <!-- 工作阶段策划 -->
      <PanelSection title="工作阶段策划" tag="20 个阶段 · 是 / 否 / 视同" :default-open="true">
        <WorkStagePanel :sub-projects="planning.subProjects" :constants="planning.constants" />
      </PanelSection>

      <!-- 开发进程策划 -->
      <PanelSection title="开发进程策划" :default-open="true">
        <PanelSection title="项目节点" :default-open="true">
          <ProjectNodePanel :sub-projects="planning.subProjects" :constants="planning.constants" />
        </PanelSection>
        <PanelSection title="进程管控表工作策划" :default-open="true">
          <ProcessControlPanel :sub-projects="planning.subProjects" :constants="planning.constants" />
        </PanelSection>
      </PanelSection>
    </template>
    <div v-else-if="!planning.loading" class="empty-state">
      暂无项目。点击右上角「新建项目」开始，或运行后端种子脚本生成演示项目。
    </div>
  </div>

  <div v-if="planning.view" class="footer-bar">
    <span class="form-hint">
      <template v-if="versionState.readonly">正在只读查看历史版 V{{ versionState.readonly_rev_no }}，不可保存。</template>
      <template v-else-if="!versionState.is_editable">当前版本 V{{ versionState.rev_no }} 待审批中，不可编辑。</template>
      <template v-else>保存草稿 V{{ versionState.rev_no }}：整页聚合保存（项目 + 子项目 + 全部子表在一次事务内提交），保存后可在右上角提交审批。</template>
    </span>
    <el-button type="primary" :loading="planning.saving" :disabled="!versionState.is_editable" @click="save">保存草稿</el-button>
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
          <el-option v-for="b in planning.constants?.brands || ['王朝', '海洋', '腾势', '仰望', '方程豹']" :key="b" :label="b" :value="b" />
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
