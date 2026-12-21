<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { useRoute } from 'vue-router'
import { ElMessage } from 'element-plus'
import * as api from '@/api'
import PanelSection from '@/components/common/PanelSection.vue'
import VersionBar from '@/components/common/VersionBar.vue'
import { useRevisionScope } from '@/composables/useRevisionScope'

const route = useRoute()
const platformId = computed(() => String(route.params.platformId || ''))

const data = ref<any | null>(null)
const loading = ref(false)
const savingDraft = ref(false)
const versionBar = ref<any>(null)
const { state: versionState } = useRevisionScope('platform', platformId, () => load())

const TEAM_LABELS: Record<string, string> = {
  platform_director: '平台总监',
  platform_rd_manager: '平台研发经理',
  platform_vd_supervisor: '平台VD主管',
  chassis_platform_supervisor: '底盘平台主管',
  chassis_platform_manager: '底盘平台经理',
}

const vehicleName = (id: string) => data.value?.vehicles?.find((v: any) => v.id === id)?.full_name || `车辆 ${id}`

function addNode() {
  data.value.basic.nodes.push({ name: '', plan_date: null, actual_date: null })
}
function removeNode(idx: number) {
  data.value.basic.nodes.splice(idx, 1)
}
function addInputFile() {
  data.value.basic.inputs.input_files.push({ file_no: '', file_name: '', attachment: null })
}
function removeInputFile(idx: number) {
  data.value.basic.inputs.input_files.splice(idx, 1)
}

async function load() {
  loading.value = true
  try {
    const revisionId = versionState.value.readonly ? versionState.value.revision_id : undefined
    data.value = await api.getPlatformBasic(platformId.value, revisionId)
  } catch (e: any) {
    ElMessage.error(e.message)
  } finally {
    loading.value = false
  }
}

function buildPayload() {
  const b = data.value.basic
  return {
    team: b.team,
    nodes: (b.nodes || []).filter((n: any) => (n.name || '').trim()),
    inputs: {
      ...b.inputs,
      input_files: (b.inputs.input_files || []).filter((f: any) => (f.file_no || '').trim() || (f.file_name || '').trim()),
    },
  }
}

// 仅保存草稿（不提交审批）
async function saveDraft() {
  if (!data.value) return
  if (!versionState.value.is_editable) {
    ElMessage.warning(versionState.value.readonly ? '历史版为只读快照，不支持保存' : '当前版本待审批中，不可编辑')
    return
  }
  savingDraft.value = true
  try {
    data.value = await api.savePlatformBasicDraft(platformId.value, buildPayload())
    ElMessage.success('草稿已保存')
  } catch (e: any) {
    ElMessage.error(e.message)
  } finally {
    savingDraft.value = false
  }
}

// 保存并提交审批（由版本条弹窗触发）：旧版保持发布，本次提交内容进入待审批
async function submitBasic(reason: string, comment: string) {
  if (!data.value) return
  data.value = await api.savePlatformBasic(platformId.value, {
    ...buildPayload(),
    reason: reason || null,
    submit_comment: comment || null,
  })
}

onMounted(load)
</script>

<template>
  <header class="page-header">
    <h1 class="page-title">
      基本信息
      <span class="page-subtitle">平台开发 / {{ data?.platform?.name || '加载中…' }} · 开发节点 / 开发团队 / 平台输入信息</span>
    </h1>
    <div class="header-spacer"></div>
    <span v-if="data?.platform" class="tag tag-blue">{{ data.platform.name }}</span>
    <span v-if="data?.platform?.platform_type" class="tag">{{ data.platform.platform_type }}</span>
    <VersionBar
      ref="versionBar"
      owner-type="platform"
      :owner-id="platformId"
      :submit-handler="submitBasic"
    />
  </header>

  <div class="page-body" v-loading="loading">
    <template v-if="data">
      <!-- 开发节点 -->
      <PanelSection title="开发节点" :default-open="true">
        <div class="sub-card">
          <div class="sub-card-head">
            <span class="panel-title" style="font-size: 13px">平台晋阶节点</span>
            <el-button link type="primary" size="small" @click="addNode">+ 添加节点</el-button>
          </div>
          <div class="table-scroll">
            <table class="grid-table" style="width: 100%">
              <thead>
                <tr>
                  <th style="width: 48px">序号</th>
                  <th style="min-width: 220px; text-align: left">节点名称</th>
                  <th style="width: 180px">计划时间</th>
                  <th style="width: 180px">实际时间</th>
                  <th style="width: 70px">操作</th>
                </tr>
              </thead>
              <tbody>
                <tr v-for="(n, idx) in data.basic.nodes" :key="Number(idx)">
                  <td>{{ Number(idx) + 1 }}</td>
                  <td><input class="cell-input" v-model="n.name" placeholder="如：平台方案冻结" /></td>
                  <td><input class="cell-input" type="date" v-model="n.plan_date" /></td>
                  <td><input class="cell-input" type="date" v-model="n.actual_date" /></td>
                  <td style="text-align: center"><el-button link type="danger" size="small" @click="removeNode(Number(idx))">删除</el-button></td>
                </tr>
                <tr v-if="!data.basic.nodes.length">
                  <td colspan="5" class="muted" style="text-align: center; padding: 14px">暂无节点，点击右上角「添加节点」</td>
                </tr>
              </tbody>
            </table>
          </div>
        </div>

        <div class="sub-card">
          <div class="sub-card-head">
            <span class="panel-title" style="font-size: 13px">开发团队</span>
          </div>
          <div class="form-grid cols-3">
            <div v-for="k in data.team_keys" :key="k" class="form-item">
              <label class="form-label">{{ TEAM_LABELS[k] || k }}</label>
              <el-input v-model="data.basic.team[k]" :placeholder="`填写${TEAM_LABELS[k] || k}`" />
            </div>
          </div>
        </div>
      </PanelSection>

      <!-- 平台输入信息 -->
      <PanelSection title="平台输入信息" tag="悬架方案 / 动力总成方案来自平台结构接口" :default-open="true">
        <div class="sub-card">
          <div class="sub-card-head">
            <span class="panel-title" style="font-size: 13px">输入文件</span>
            <el-button link type="primary" size="small" @click="addInputFile">+ 添加文件</el-button>
          </div>
          <div class="table-scroll">
            <table class="grid-table" style="width: 100%">
              <thead>
                <tr>
                  <th style="width: 150px; text-align: left">文件编号</th>
                  <th style="text-align: left">文件名</th>
                  <th style="width: 70px">操作</th>
                </tr>
              </thead>
              <tbody>
                <tr v-for="(f, idx) in data.basic.inputs.input_files" :key="Number(idx)">
                  <td><input class="cell-input" v-model="f.file_no" placeholder="如 PF-001" /></td>
                  <td><input class="cell-input" v-model="f.file_name" placeholder="文件名" /></td>
                  <td style="text-align: center"><el-button link type="danger" size="small" @click="removeInputFile(Number(idx))">删除</el-button></td>
                </tr>
                <tr v-if="!data.basic.inputs.input_files.length">
                  <td colspan="3" class="muted" style="text-align: center; padding: 14px">暂无输入文件</td>
                </tr>
              </tbody>
            </table>
          </div>
        </div>

        <div class="sub-card">
          <div class="sub-card-head">
            <span class="panel-title" style="font-size: 13px">平台方案</span>
          </div>
          <div class="form-grid cols-3">
            <div class="form-item span-2">
              <label class="form-label">悬架方案（平台结构接口派生）</label>
              <el-select
                v-model="data.basic.inputs.suspension_schemes"
                multiple
                filterable
                allow-create
                default-first-option
                placeholder="选择或输入悬架方案"
                style="width: 100%"
              >
                <el-option v-for="s in data.options.suspension_schemes" :key="s" :label="s" :value="s" />
              </el-select>
            </div>
            <div class="form-item span-2">
              <label class="form-label">动力总成方案（平台结构接口派生）</label>
              <el-select
                v-model="data.basic.inputs.powertrain_schemes"
                multiple
                filterable
                allow-create
                default-first-option
                placeholder="选择或输入动力总成方案"
                style="width: 100%"
              >
                <el-option v-for="s in data.options.powertrain_schemes" :key="s" :label="s" :value="s" />
              </el-select>
            </div>
            <div class="form-item span-4">
              <label class="form-label">平台方案说明</label>
              <el-input v-model="data.basic.inputs.platform_scheme" type="textarea" :rows="2" placeholder="填写平台方案" />
            </div>
          </div>
        </div>

        <div class="sub-card">
          <div class="sub-card-head">
            <span class="panel-title" style="font-size: 13px">平台方案三原则</span>
          </div>
          <div class="form-grid cols-3" style="grid-template-columns: 1fr">
            <div class="form-item">
              <label class="form-label">模态设计原则</label>
              <el-input v-model="data.basic.inputs.principles.modal" type="textarea" :rows="2" placeholder="填写模态设计原则" />
            </div>
            <div class="form-item">
              <label class="form-label">操控性能设计原则</label>
              <el-input v-model="data.basic.inputs.principles.handling" type="textarea" :rows="2" placeholder="填写操控性能设计原则" />
            </div>
            <div class="form-item">
              <label class="form-label">舒适性能设计原则</label>
              <el-input v-model="data.basic.inputs.principles.comfort" type="textarea" :rows="2" placeholder="填写舒适性能设计原则" />
            </div>
          </div>
        </div>

        <div class="sub-card">
          <div class="sub-card-head">
            <span class="panel-title" style="font-size: 13px">参考车型</span>
          </div>
          <div class="form-grid cols-3">
            <div class="form-item span-2">
              <label class="form-label">基础车</label>
              <el-select v-model="data.basic.inputs.basic_vehicles" multiple filterable placeholder="选择基础车" style="width: 100%">
                <el-option v-for="v in data.vehicles" :key="v.id" :label="v.full_name" :value="v.id" />
              </el-select>
            </div>
            <div class="form-item span-2">
              <label class="form-label">核心竞品车</label>
              <el-select v-model="data.basic.inputs.core_competitors" multiple filterable placeholder="选择核心竞品车" style="width: 100%">
                <el-option v-for="v in data.vehicles" :key="v.id" :label="v.full_name" :value="v.id" />
              </el-select>
            </div>
            <div class="form-item span-2">
              <label class="form-label">市场竞品车</label>
              <el-select v-model="data.basic.inputs.market_competitors" multiple filterable placeholder="选择市场竞品车" style="width: 100%">
                <el-option v-for="v in data.vehicles" :key="v.id" :label="v.full_name" :value="v.id" />
              </el-select>
            </div>
            <div class="form-item span-2">
              <label class="form-label">其它参考车</label>
              <el-select v-model="data.basic.inputs.other_references" multiple filterable placeholder="选择其它参考车" style="width: 100%">
                <el-option v-for="v in data.vehicles" :key="v.id" :label="v.full_name" :value="v.id" />
              </el-select>
              <div class="form-hint">其它参考车仅在页面显示，不导出到体系文件。</div>
            </div>
          </div>
          <div v-if="data.basic.inputs.other_references?.length" class="form-hint" style="margin-top: 4px">
            已选其它参考车：{{ data.basic.inputs.other_references.map(vehicleName).join('、') }}
          </div>
        </div>
      </PanelSection>
    </template>
    <div v-else-if="!loading" class="empty-state">平台不存在或加载失败。</div>
  </div>

  <div v-if="data" class="footer-bar">
    <span class="form-hint">
      <template v-if="versionState.readonly">正在只读查看历史版 V{{ versionState.readonly_rev_no }}，不可保存；可点击版本条「回到当前版本」。</template>
      <template v-else-if="versionState.status === 'pending_review'">V{{ versionState.rev_no }} 已提交审批，待审批期间不可编辑；可撤销提交后再修改。</template>
      <template v-else-if="versionState.status === 'draft'">当前草稿 V{{ versionState.rev_no }}：可保存草稿或直接提交审批（提交后由审批人通过才发布）。</template>
    </span>
    <template v-if="versionState.is_editable">
      <el-button :loading="savingDraft" @click="saveDraft">保存草稿</el-button>
      <el-button type="primary" @click="versionBar?.openSubmit()">提交审批</el-button>
    </template>
  </div>
</template>
