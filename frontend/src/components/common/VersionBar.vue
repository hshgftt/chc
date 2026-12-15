<script setup lang="ts">
import { computed, onMounted, reactive, ref, watch } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import * as api from '@/api'

/**
 * 版本条（活跃版 / 历史版两态版本层）。
 *
 * 业务语义：
 * - 活跃版 = 当前可编辑的业务数据（业务原表），版本号 = 历史版最大号 + 1；从未升版过即首发 V1；
 * - 升版 = 把当前活跃版归档为只读历史版 Vn，随后活跃版清空（默认，需重新填写）
 *          或继承上一版内容（inherit_prev = 复制式升版，新活跃版 V(n+1) 带本次升版原因）；
 * - 升版原因：归档 V2 起必填，记在新活跃版上（首发 V1 无需原因）；
 * - 历史版只读：只能只读查看（preview 返回视图数据）或「恢复到活跃版」（覆盖活跃版内容，不产生新版本）；
 * - 传入 upgradeHandler 时走页面自己的升版保存（如平台基本信息：保存表单 + 归档旧版一步完成）。
 *
 * 事件：
 * - loaded(state)：页面据此决定是否只读 / 提示「活跃版已清空，请重新填写」；
 * - upgraded(active_version)：升版完成，页面应重新加载活跃版数据；
 * - restored(version)：恢复到活跃版完成，页面应重新加载活跃版数据。
 */
interface VersionState {
  active_version: number
  latest_version: number
  active_reason: string | null
  cleared: boolean
  /** 当前页面是否处于「历史版只读查看」模式 */
  readonly: boolean
  readonly_version: number | null
}

const props = defineProps<{
  ownerType: 'platform' | 'project' | 'sub_project'
  ownerId: number | null
  scope: string
  /**
   * 页面自定义升版（升版保存）：reason = 升版原因，inheritPrev = 是否继承上一版；
   * 返回 'saved' 表示本次提交内容直接成为新活跃版（不会清空），返回 'archived' 或 undefined 表示只归档（清空 / 继承）。
   */
  upgradeHandler?: (reason: string, inheritPrev: boolean) => Promise<'saved' | 'archived' | void | undefined>
}>()

const emit = defineEmits<{
  (e: 'loaded', state: VersionState): void
  (e: 'upgraded', activeVersion: number): void
  (e: 'restored', version: number): void
}>()

const items = ref<any[]>([])
const latestVersion = ref(0) // 历史版最大版本号（0 = 从未升版）
const activeVersion = ref(1)
const activeReason = ref<string | null>(null)
const cleared = ref(false)
const readonlyVersion = ref<number | null>(null) // 停在哪个历史版（只读查看）
const loading = ref(false)

const dialog = reactive({ open: false, reason: '', inherit: false, saving: false })
const previewDialog = reactive({ open: false, version: null as any, data: null as any, loading: false })

const activeChip = computed(() => `V${activeVersion.value}`)
const summary = computed(() => {
  const base = readonlyVersion.value
    ? `历史版 V${readonlyVersion.value}（只读）`
    : `当前活跃版 V${activeVersion.value}`
  if (readonlyVersion.value === null && cleared.value) return `${base} · 上一版已归档，活跃版已清空，请重新填写`
  if (readonlyVersion.value === null && activeVersion.value >= 2 && activeReason.value) return `${base} · ${activeReason.value}`
  return base
})
const nextHistoryVersion = computed(() => latestVersion.value + 1)
const nextActiveVersion = computed(() => nextHistoryVersion.value + 1)

const fmtTime = (s: string | null) => (s || '').slice(0, 16).replace('T', ' ')

function countTargetCells(target: any): number {
  let n = 0
  for (const d of target?.datasets || []) {
    for (const cols of Object.values(d.cells || {}) as any[]) {
      n += Object.keys(cols || {}).length
    }
  }
  return n
}

function countSystemCells(data: any): number {
  let n = 0
  for (const m of data?.modules || []) {
    for (const sec of m.sections || []) {
      for (const r of sec.rows || []) {
        n += Object.values(r.cells || {}).filter((v) => v).length
      }
    }
  }
  return n
}

function state(): VersionState {
  return {
    active_version: activeVersion.value,
    latest_version: latestVersion.value,
    active_reason: activeReason.value,
    cleared: cleared.value,
    readonly: readonlyVersion.value !== null,
    readonly_version: readonlyVersion.value,
  }
}

async function load() {
  if (!props.ownerId) {
    items.value = []
    latestVersion.value = 0
    activeVersion.value = 1
    activeReason.value = null
    cleared.value = false
    readonlyVersion.value = null
    emit('loaded', state())
    return
  }
  loading.value = true
  try {
    const res = await api.listVersions(props.ownerType, props.ownerId, props.scope)
    items.value = res.items || []
    latestVersion.value = res.latest_version || 0
    activeVersion.value = res.active_version || 1
    activeReason.value = res.active_reason ?? null
    cleared.value = !!res.cleared
    // 历史版被删 / 重新进入时退出只读模式
    if (readonlyVersion.value !== null && !items.value.some((v) => v.version === readonlyVersion.value)) {
      readonlyVersion.value = null
    }
    emit('loaded', state())
  } catch (e: any) {
    ElMessage.error(e.message)
  } finally {
    loading.value = false
  }
}

function openUpgrade() {
  dialog.reason = ''
  dialog.inherit = false
  dialog.open = true
}

async function confirmUpgrade() {
  const reason = dialog.reason.trim()
  // 归档 V1 无需原因；归档 V2 起（会生成 V2+ 历史版）必填
  const needReason = nextHistoryVersion.value >= 2
  if (needReason && !reason) {
    ElMessage.warning('升版必须填写升版原因')
    return
  }
  const archivedVersion = nextHistoryVersion.value
  dialog.saving = true
  try {
    let mode: 'saved' | 'archived' = 'archived'
    if (props.upgradeHandler) {
      const ret = await props.upgradeHandler(reason, false)
      if (ret === 'saved') mode = 'saved'
      activeVersion.value = archivedVersion + 1
    } else {
      const res = await api.createVersion({
        owner_type: props.ownerType,
        owner_id: props.ownerId,
        scope: props.scope,
        reason: reason || null,
        inherit_prev: dialog.inherit,
      })
      activeVersion.value = res.active_version || archivedVersion + 1
    }
    dialog.open = false
    readonlyVersion.value = null
    await load()
    emit('upgraded', activeVersion.value)
    ElMessage.success(
      mode === 'saved'
        ? `已升版：V${archivedVersion} 已归档，本次修改已写入新活跃版 V${archivedVersion + 1}`
        : dialog.inherit
          ? `已升版：V${archivedVersion} 已归档，活跃版 V${archivedVersion + 1} 继承上一版内容`
          : `已升版：V${archivedVersion} 已归档，活跃版 V${archivedVersion + 1} 已清空，请重新填写`,
    )
  } catch (e: any) {
    ElMessage.error(e.message)
  } finally {
    dialog.saving = false
  }
}

/** 进入历史版只读查看：拉该版快照视图，不改活跃版 */
async function viewHistory(v: any) {
  if (!props.ownerId) return
  try {
    const res = await api.previewVersion(v.id)
    readonlyVersion.value = v.version
    emit('loaded', state())
    previewDialog.version = v
    previewDialog.data = res
    previewDialog.open = true
  } catch (e: any) {
    ElMessage.error(e.message)
  }
}

/** 点击「回到活跃版」：退出历史版只读模式并让页面重新加载活跃版数据 */
function backToActive() {
  const had = readonlyVersion.value !== null
  readonlyVersion.value = null
  previewDialog.open = false
  emit('loaded', state())
  if (had) emit('restored', activeVersion.value)
}

async function restore(v: any) {
  try {
    await ElMessageBox.confirm(
      `恢复后会用历史版 V${v.version} 的快照覆盖当前活跃版 V${activeVersion.value} 的内容（活跃版未归档的修改将丢失，不产生新版本），确定恢复？`,
      '恢复到活跃版',
      { type: 'warning', confirmButtonText: '恢复', cancelButtonText: '取消' },
    )
  } catch {
    return
  }
  try {
    const res = await api.restoreVersion(v.id)
    previewDialog.open = false
    readonlyVersion.value = null
    await load()
    emit('restored', res.version)
    ElMessage.success(`已把 V${res.version} 的内容恢复到活跃版 V${res.active_version ?? activeVersion.value}`)
  } catch (e: any) {
    ElMessage.error(e.message)
  }
}

watch(
  () => [props.ownerId, props.scope, props.ownerType],
  () => {
    readonlyVersion.value = null
    load()
  },
)
onMounted(load)

defineExpose({ reload: load, backToActive })
</script>

<template>
  <div class="version-bar" v-loading="loading">
    <el-popover placement="bottom-end" :width="420" trigger="click">
      <template #reference>
        <span class="version-chip" :class="{ muted: readonlyVersion !== null }" style="cursor: pointer">
          {{ activeChip }}
        </span>
      </template>
      <div class="version-list">
        <div class="version-list-title">版本记录（{{ items.length }} 个历史版）</div>
        <div v-for="v in items" :key="v.id" class="version-item" :class="{ 'is-current': readonlyVersion === v.version }">
          <div class="version-item-head">
            <span class="version-chip small">V{{ v.version }}</span>
            <span v-if="v.is_latest" class="tag tag-blue">最新历史版</span>
            <span v-if="readonlyVersion === v.version" class="tag">查看中</span>
            <span class="version-time">{{ fmtTime(v.created_at) }}</span>
          </div>
          <div class="version-reason">{{ v.reason || '（首发版，未填写原因）' }}</div>
          <div class="version-reason muted">历史版为已归档快照，只读；可只读查看或恢复到活跃版。</div>
          <div class="version-actions">
            <el-button link type="primary" size="small" @click="viewHistory(v)">只读查看</el-button>
            <el-button link type="warning" size="small" @click="restore(v)">恢复到活跃版</el-button>
          </div>
        </div>
        <div v-if="!items.length" class="muted" style="padding: 8px 0; font-size: 12px">
          尚无历史版：当前为活跃版 V{{ activeVersion }}。点击「升版」会把活跃版归档为历史版 V1。
        </div>
      </div>
    </el-popover>
    <span class="version-meta" :title="summary" :class="{ 'is-cleared': cleared && readonlyVersion === null }">{{ summary }}</span>
    <el-button v-if="readonlyVersion !== null" size="small" type="warning" plain @click="backToActive">
      回到活跃版 V{{ activeVersion }}
    </el-button>
    <el-button v-else size="small" type="primary" plain :disabled="!ownerId" @click="openUpgrade">升版</el-button>

    <el-dialog v-model="dialog.open" title="升版" width="520px" :close-on-click-modal="false" append-to-body>
      <div class="form-hint" style="margin-bottom: 10px; line-height: 1.8">
        升版会把当前活跃版 <strong>V{{ activeVersion }}</strong> 归档为只读历史版 <strong>V{{ nextHistoryVersion }}</strong>，
        随后活跃版变为 <strong>V{{ nextActiveVersion }}</strong>。
        <template v-if="!dialog.inherit">新活跃版字段清空，需要重新填写。</template>
        <template v-else>新活跃版继承上一版内容（复制式升版）。</template>
        <br />
        <template v-if="nextHistoryVersion >= 2">归档的 V{{ nextHistoryVersion }} 起需填写本次升版原因（必填）。</template>
        <template v-else>首发版 V1 无需填写升版原因。</template>
      </div>
      <el-input
        v-model="dialog.reason"
        type="textarea"
        :rows="3"
        :placeholder="nextHistoryVersion >= 2 ? '升版原因（必填），例如：平台目标调整 / 节点计划变更' : '升版原因（选填）'"
      />
      <el-checkbox v-model="dialog.inherit" style="margin-top: 10px">
        继承上一版内容（复制式升版；新活跃版与上一版内容相同，按需再改）
      </el-checkbox>
      <template #footer>
        <div class="dialog-footer">
          <el-button @click="dialog.open = false">取消</el-button>
          <el-button type="primary" :loading="dialog.saving" @click="confirmUpgrade">确定升版</el-button>
        </div>
      </template>
    </el-dialog>

    <el-dialog
      v-model="previewDialog.open"
      :title="`历史版 V${previewDialog.version?.version ?? ''} · 只读查看`"
      width="720px"
      append-to-body
    >
      <div class="form-hint" style="margin-bottom: 10px">
        历史版为已归档快照，不支持保存；如需调整请回到活跃版修改后升版，或点击「恢复到活跃版」。
      </div>
      <div v-if="previewDialog.data" class="version-preview">
        <template v-if="previewDialog.data.scope === 'platform.basic'">
          <div class="preview-row">
            <b>开发团队：</b>
            {{ Object.entries(previewDialog.data.basic.team || {}).filter(([, v]) => v).map(([k, v]) => `${k}: ${v}`).join('；') || '（空）' }}
          </div>
          <div class="preview-row">
            <b>平台晋阶节点（{{ (previewDialog.data.basic.nodes || []).length }}）：</b>
            <span v-if="!(previewDialog.data.basic.nodes || []).length">（空）</span>
            <ul v-else style="margin: 4px 0 0 18px">
              <li v-for="(n, i) in previewDialog.data.basic.nodes" :key="i">
                {{ n.name }} <span class="muted">计划 {{ n.plan_date || '—' }} / 实际 {{ n.actual_date || '—' }}</span>
              </li>
            </ul>
          </div>
          <div class="preview-row"><b>平台方案：</b>{{ previewDialog.data.basic.inputs.platform_scheme || '（空）' }}</div>
          <div class="preview-row">
            <b>三项设计原则：</b>模态 {{ previewDialog.data.basic.inputs.principles?.modal || '—' }}；操控 {{ previewDialog.data.basic.inputs.principles?.handling || '—' }}；舒适 {{ previewDialog.data.basic.inputs.principles?.comfort || '—' }}
          </div>
        </template>
        <template v-else-if="previewDialog.data.scope === 'planning'">
          <div class="preview-row">
            <b>项目：</b>{{ previewDialog.data.planning.project?.name || '（空）' }}
            <span class="muted">（代号 {{ previewDialog.data.planning.project?.code || '—' }}）</span>
          </div>
          <div class="preview-row">
            <b>子项目（{{ (previewDialog.data.planning.sub_projects || []).length }}）：</b>
            <ul v-if="(previewDialog.data.planning.sub_projects || []).length" style="margin: 4px 0 0 18px">
              <li v-for="sp in previewDialog.data.planning.sub_projects" :key="sp.id ?? sp.name">{{ sp.name }}</li>
            </ul>
            <span v-else>（空）</span>
          </div>
          <div class="preview-row"><b>支撑文件：</b>{{ (previewDialog.data.planning.support_files || []).length }} 个</div>
        </template>
        <template v-else-if="previewDialog.data.scope === 'platform.system_target'">
          <div class="preview-row">
            <b>已填目标单元格：</b>
            {{ countSystemCells(previewDialog.data.system_target) }} 个
          </div>
          <div class="preview-note muted">历史版只读预览以结构数据为准，详细单元格请点击「恢复到活跃版」后在页面查看。</div>
        </template>
        <template v-else-if="previewDialog.data.target">
          <div class="preview-row">
            <b>车型列：</b>{{ (previewDialog.data.target.entities || []).map((e: any) => e.name || e.role).join('、') || '（空）' }}
          </div>
          <div class="preview-row">
            <b>已填单元格：</b>
            {{ countTargetCells(previewDialog.data.target) }} 个
          </div>
          <div class="preview-row">
            <b>自定义指标：</b>
            {{ (previewDialog.data.target.datasets || []).flatMap((d: any) => (d.metrics || []).filter((m: any) => m.is_custom)).map((m: any) => m.name).join('、') || '（无）' }}
          </div>
          <div class="preview-row"><b>市场定位：</b>{{ previewDialog.data.target.definition?.market_position || '（空）' }}</div>
          <div class="preview-row"><b>备注：</b>{{ previewDialog.data.target.definition?.notes || '（空）' }}</div>
        </template>
      </div>
      <template #footer>
        <div class="dialog-footer">
          <el-button @click="previewDialog.open = false">关闭</el-button>
          <el-button type="warning" @click="restore(previewDialog.version)">恢复到活跃版</el-button>
        </div>
      </template>
    </el-dialog>
  </div>
</template>

<style scoped>
.version-item.is-current {
  border-color: var(--vd-primary);
  background: #f0f6ff;
}
.version-meta.is-cleared {
  color: #d97706;
  font-weight: 600;
}
.version-preview {
  font-size: 13px;
  line-height: 1.8;
}
.preview-row {
  margin-bottom: 6px;
  word-break: break-all;
}
</style>
