<script setup lang="ts">
import { computed, onMounted, reactive, watch } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { useRevisionStore } from '@/stores/revision'
import { useApprovalStore } from '@/stores/approval'
import { useSessionStore } from '@/stores/session'

/**
 * 版本条（v2：草稿 → 提交审批 → 待审批 → 审批通过发布 → 自动开新草稿）。
 *
 * 状态与操作都在 Pinia store（revision / approval / session）里，本组件只负责展示与弹窗：
 * - 每个 scope（platform / project / sub_project）一条版本线；
 * - 草稿可编辑；「提交审批」需填写原因（rev_no >= 2 必填）与提交说明，提交时冻结引用版本；
 * - 待审批不可编辑：提交人/管理员可「撤销提交」，审批人（或管理员，且非提交人）可「通过 / 驳回」；
 * - 通过 = 发布当前版本 + 自动开启下一版草稿；驳回 = 退回草稿；
 * - 已发布历史版只读查看（页面按 revision_id 加载）或「恢复到当前草稿」；
 * - 引用状态 follow_latest / pinned，上游已更新时可「确认」。
 */
const props = defineProps<{
  ownerType: 'platform' | 'project' | 'sub_project'
  ownerId: string | null
  /** 可选：自定义「保存并提交审批」（如平台基本信息：保存表单 + 提交一步完成） */
  submitHandler?: (reason: string, comment: string) => Promise<void>
}>()

const rev = useRevisionStore()
const approval = useApprovalStore()
const session = useSessionStore()

const current = computed<any | null>(() => rev.currentOf(props.ownerType, props.ownerId))
const items = computed<any[]>(() => rev.itemsOf(props.ownerType, props.ownerId))
const refs = computed<any[]>(() => rev.refsOf(props.ownerType, props.ownerId))
const viewing = computed<any | null>(() => rev.viewingRevision(props.ownerType, props.ownerId))
const loading = computed(() => rev.loadingOf(props.ownerType, props.ownerId))
const state = computed(() => rev.stateOf(props.ownerType, props.ownerId))
const decidableApproval = computed(() => approval.forRevision(current.value?.id))

const submitDialog = reactive({ open: false, reason: '', comment: '', saving: false })
const restoreDialog = reactive({
  open: false,
  item: null as any,
  refsMode: 'pinned' as 'pinned' | 'follow_latest',
  saving: false,
})
const refDialog = reactive({
  open: false,
  ref: null as any,
  mode: 'follow_latest' as 'follow_latest' | 'pinned',
  refRevisionId: '',
  options: [] as any[],
  saving: false,
})

const STATUS_LABEL: Record<string, string> = {
  draft: '草稿',
  pending_review: '待审批',
  published: '已发布',
}
const statusLabel = (s: string | null | undefined) => (s ? STATUS_LABEL[s] || s : '')
const statusTagClass = (s: string | null | undefined) =>
  s === 'published' ? 'tag-blue' : s === 'pending_review' ? 'tag-amber' : ''

const chipNo = computed(() => viewing.value?.rev_no ?? current.value?.rev_no ?? 1)
const summary = computed(() => {
  if (viewing.value) return `查看历史版 V${viewing.value.rev_no}（只读）`
  const cur = current.value
  if (!cur) return ''
  const parts = [`当前 V${cur.rev_no} · ${statusLabel(cur.status)}`]
  const line = rev.lineOf(props.ownerType, props.ownerId)
  if (cur.status === 'pending_review' && line?.submitted_by) parts.push(`${line.submitted_by.name} 提交`)
  if (cur.reason) parts.push(cur.reason)
  return parts.join(' · ')
})
const canSubmit = computed(() => !viewing.value && current.value?.status === 'draft')
const canCancel = computed(() => !viewing.value && current.value?.status === 'pending_review')
const canDecide = computed(() => canCancel.value && !!decidableApproval.value?.can_decide)

const refScopeLabel = (t: string) =>
  t === 'project' ? '开发策划' : t === 'platform' ? '平台' : t === 'sub_project' ? '子项目' : t
const fmtTime = (s: string | null) => (s || '').slice(0, 16).replace('T', ' ')

async function load() {
  if (!props.ownerId) return
  try {
    await rev.load(props.ownerType, props.ownerId)
  } catch (e: any) {
    ElMessage.error(e.message)
  }
}

// ---------------- 提交审批 ----------------
function openSubmit() {
  if (!canSubmit.value) {
    if (current.value?.status === 'pending_review') ElMessage.info('当前版本已提交审批，等待审批人处理')
    return
  }
  submitDialog.reason = current.value?.reason || ''
  submitDialog.comment = ''
  submitDialog.open = true
}

async function confirmSubmit() {
  const cur = current.value
  if (!cur || !props.ownerId) return
  const reason = submitDialog.reason.trim()
  if (cur.rev_no >= 2 && !reason) {
    ElMessage.warning('升版必须填写升版原因')
    return
  }
  submitDialog.saving = true
  try {
    if (props.submitHandler) {
      await props.submitHandler(reason, submitDialog.comment.trim())
      await rev.refresh(props.ownerType, props.ownerId)
    } else {
      await rev.submit(props.ownerType, props.ownerId, {
        reason: reason || null,
        submit_comment: submitDialog.comment.trim() || null,
      })
    }
    submitDialog.open = false
    ElMessage.success(`V${cur.rev_no} 已提交审批`)
  } catch (e: any) {
    ElMessage.error(e.message)
  } finally {
    submitDialog.saving = false
  }
}

async function cancelSubmit() {
  const cur = current.value
  if (!cur || !props.ownerId) return
  try {
    await ElMessageBox.confirm(`确定撤销 V${cur.rev_no} 的审批提交？撤销后可继续编辑。`, '撤销提交', {
      type: 'warning',
      confirmButtonText: '撤销提交',
      cancelButtonText: '取消',
    })
  } catch {
    return
  }
  try {
    await rev.cancelSubmit(props.ownerType, props.ownerId)
    ElMessage.success('已撤销提交，可继续编辑')
  } catch (e: any) {
    ElMessage.error(e.message)
  }
}

// ---------------- 审批通过 / 驳回 ----------------
async function approve() {
  const ap = decidableApproval.value
  if (!ap || !props.ownerId) return
  let comment = ''
  try {
    const res: any = await ElMessageBox.prompt(
      `通过后 V${current.value?.rev_no} 将发布，并自动开启下一版草稿。可填写审批意见（选填）：`,
      '审批通过',
      {
        confirmButtonText: '通过',
        cancelButtonText: '取消',
        inputType: 'textarea',
        inputPlaceholder: '审批意见（选填）',
      },
    )
    comment = (res?.value || '').trim()
  } catch {
    return
  }
  try {
    const r = await rev.approve(props.ownerType, props.ownerId, ap.id, comment || null)
    ElMessage.success(
      `已通过并发布 V${r.revision?.rev_no ?? ''}，已自动开启 V${r.new_draft?.rev_no ?? ''} 草稿`,
    )
  } catch (e: any) {
    ElMessage.error(e.message)
  }
}

async function reject() {
  const ap = decidableApproval.value
  if (!ap || !props.ownerId) return
  let comment = ''
  try {
    const res: any = await ElMessageBox.prompt('驳回后版本退回草稿状态，提交人可修改后重新提交。请填写驳回原因：', '驳回', {
      confirmButtonText: '驳回',
      cancelButtonText: '取消',
      inputType: 'textarea',
      inputPlaceholder: '驳回原因（必填）',
      inputValidator: (v: string) => !!(v || '').trim() || '请填写驳回原因',
    })
    comment = (res?.value || '').trim()
  } catch {
    return
  }
  try {
    await rev.reject(props.ownerType, props.ownerId, ap.id, comment)
    ElMessage.success('已驳回，版本退回草稿')
  } catch (e: any) {
    ElMessage.error(e.message)
  }
}

// ---------------- 历史版只读查看 / 恢复 ----------------
function viewHistory(v: any) {
  if (!props.ownerId) return
  rev.viewHistory(props.ownerType, props.ownerId, v)
}

function backToCurrent() {
  if (!props.ownerId) return
  rev.backToCurrent(props.ownerType, props.ownerId)
}

function openRestore(v: any) {
  if (current.value?.status !== 'draft') {
    ElMessage.warning('当前版本不在草稿状态，不可恢复历史版')
    return
  }
  restoreDialog.item = v
  restoreDialog.refsMode = 'pinned'
  restoreDialog.open = true
}

async function confirmRestore() {
  const cur = current.value
  const item = restoreDialog.item
  if (!cur || !item || !props.ownerId) return
  restoreDialog.saving = true
  try {
    await rev.restore(props.ownerType, props.ownerId, item.id, restoreDialog.refsMode)
    restoreDialog.open = false
    ElMessage.success(`已把历史版 V${item.rev_no} 的内容恢复到当前草稿 V${cur.rev_no}`)
  } catch (e: any) {
    ElMessage.error(e.message)
  } finally {
    restoreDialog.saving = false
  }
}

// ---------------- 引用状态 ----------------
async function openRefDialog(r: any) {
  refDialog.ref = r
  refDialog.mode = r.mode === 'pinned' ? 'pinned' : 'follow_latest'
  refDialog.refRevisionId = r.ref_revision_id || r.resolved_revision_id || ''
  refDialog.options = []
  try {
    const res = await rev.load(r.ref_scope_type, r.ref_scope_id)
    refDialog.options = res?.published || []
  } catch (e: any) {
    ElMessage.error(e.message)
    return
  }
  refDialog.open = true
}

async function confirmRefDialog() {
  const cur = current.value
  const r = refDialog.ref
  if (!cur || !r || !props.ownerId) return
  if (refDialog.mode === 'pinned' && !refDialog.refRevisionId) {
    ElMessage.warning('请选择要固定的已发布版本')
    return
  }
  refDialog.saving = true
  try {
    await rev.setRefMode(props.ownerType, props.ownerId, r, {
      mode: refDialog.mode,
      ref_revision_id: refDialog.mode === 'pinned' ? refDialog.refRevisionId : null,
    })
    refDialog.open = false
    ElMessage.success('引用模式已更新')
  } catch (e: any) {
    ElMessage.error(e.message)
  } finally {
    refDialog.saving = false
  }
}

async function confirmUpstream(r: any) {
  if (!props.ownerId) return
  try {
    await rev.confirmRef(props.ownerType, props.ownerId, r)
    ElMessage.success('已确认上游版本变化')
  } catch (e: any) {
    ElMessage.error(e.message)
  }
}

/** 一键采用上游最新已发布版（钉住该版，消除“已更新 / 有新版本”提示） */
async function adoptLatest(r: any) {
  if (!props.ownerId || !r.resolved_revision_id) return
  try {
    await rev.setRefMode(props.ownerType, props.ownerId, r, {
      mode: 'pinned',
      ref_revision_id: r.resolved_revision_id,
    })
    ElMessage.success(`已改为引用上游 V${r.resolved_rev_no ?? '—'}`)
  } catch (e: any) {
    ElMessage.error(e.message)
  }
}

watch(
  () => [props.ownerId, props.ownerType],
  () => {
    load()
  },
)
// 切换用户后，审批按钮（能否审批）需要按新身份刷新
watch(
  () => session.currentUserId,
  () => {
    approval.loadPendingMine().catch(() => {})
  },
)
onMounted(load)

defineExpose({ reload: load, openSubmit })
</script>

<template>
  <div class="version-bar" v-loading="loading">
    <el-popover placement="bottom-end" :width="460" trigger="click">
      <template #reference>
        <span class="version-chip" :class="{ muted: viewing !== null }" style="cursor: pointer">
          V{{ chipNo }}
        </span>
      </template>
      <div class="version-list">
        <div class="version-list-title">
          版本记录（当前 V{{ current?.rev_no ?? '-' }} · {{ statusLabel(current?.status) }}）
        </div>
        <div
          v-for="v in items"
          :key="v.id"
          class="version-item"
          :class="{ 'is-current': viewing?.id === v.id }"
        >
          <div class="version-item-head">
            <span class="version-chip small">V{{ v.rev_no }}</span>
            <span class="tag" :class="statusTagClass(v.status)">{{ statusLabel(v.status) }}</span>
            <span v-if="v.is_effective" class="tag tag-blue">当前生效</span>
            <span v-if="viewing?.id === v.id" class="tag">查看中</span>
            <span class="version-time">{{ fmtTime(v.published_at || v.created_at) }}</span>
          </div>
          <div class="version-reason">
            {{ v.reason || (v.rev_no === 1 ? '（首发版，未填写原因）' : '（未填写原因）') }}
          </div>
          <div class="version-actions">
            <el-button
              v-if="v.status === 'published'"
              link
              type="primary"
              size="small"
              @click="viewHistory(v)"
            >
              只读查看
            </el-button>
            <el-button
              v-if="v.status === 'published' && current?.status === 'draft'"
              link
              type="warning"
              size="small"
              @click="openRestore(v)"
            >
              恢复到当前草稿
            </el-button>
            <span v-if="v.status === 'draft'" class="muted" style="font-size: 12px">当前草稿（可编辑）</span>
            <span v-if="v.status === 'pending_review'" class="muted" style="font-size: 12px">
              待审批中，暂不可编辑
            </span>
          </div>
        </div>
        <div v-if="!items.length" class="muted" style="padding: 8px 0; font-size: 12px">尚无版本记录</div>
      </div>
    </el-popover>

    <span class="version-meta" :title="summary">{{ summary }}</span>
    <span v-if="!viewing && current" class="tag" :class="statusTagClass(current.status)">
      {{ statusLabel(current.status) }}
    </span>

    <span v-for="r in refs" :key="r.id" class="ref-line">
      <span class="tag" :class="{ 'tag-amber': r.upstream_changed }">
        {{ refScopeLabel(r.ref_scope_type) }} V{{ r.resolved_rev_no ?? '—' }}
        {{ r.mode === 'pinned' ? '（固定）' : '（跟随最新）' }}
        <template v-if="r.upstream_changed">
          · 上游已更新（上次确认 V{{ r.last_seen_rev_no }}）
        </template>
      </span>
      <template v-if="!viewing && current?.status === 'draft'">
        <el-button v-if="r.upstream_changed" link type="warning" size="small" @click="confirmUpstream(r)">
          确认
        </el-button>
        <el-button
          v-if="r.upstream_changed && r.resolved_revision_id"
          link
          type="success"
          size="small"
          @click="adoptLatest(r)"
        >
          采用最新
        </el-button>
        <el-button link type="primary" size="small" @click="openRefDialog(r)">切换引用</el-button>
      </template>
    </span>

    <template v-if="viewing">
      <el-button size="small" type="warning" plain @click="backToCurrent">
        回到当前版本 V{{ current?.rev_no }}
      </el-button>
      <el-button
        v-if="current?.status === 'draft'"
        size="small"
        type="warning"
        plain
        @click="openRestore(viewing)"
      >
        恢复到当前草稿
      </el-button>
    </template>
    <template v-else-if="current">
      <el-button v-if="canSubmit" size="small" type="primary" plain :disabled="!ownerId" @click="openSubmit">
        提交审批
      </el-button>
      <template v-if="canCancel">
        <el-button size="small" plain @click="cancelSubmit">撤销提交</el-button>
        <template v-if="canDecide">
          <el-button size="small" type="success" @click="approve">通过</el-button>
          <el-button size="small" type="danger" plain @click="reject">驳回</el-button>
        </template>
      </template>
    </template>

    <!-- 提交审批弹窗 -->
    <el-dialog v-model="submitDialog.open" title="提交审批" width="520px" :close-on-click-modal="false" append-to-body>
      <div class="form-hint" style="margin-bottom: 10px; line-height: 1.8">
        提交后 <strong>V{{ current?.rev_no }}</strong> 进入待审批状态，审批通过后发布并自动开启下一版草稿（克隆本版内容）。
        <template v-if="(current?.rev_no || 1) >= 2">本次为升版，升版原因必填。</template>
        <template v-else>首发版 V1 升版原因选填。</template>
      </div>
      <div class="form-item" style="margin-bottom: 10px">
        <label class="form-label">
          升版原因<span v-if="(current?.rev_no || 1) >= 2" class="req">*</span>
        </label>
        <el-input
          v-model="submitDialog.reason"
          type="textarea"
          :rows="3"
          :placeholder="(current?.rev_no || 1) >= 2 ? '升版原因（必填），例如：平台目标调整 / 节点计划变更' : '升版原因（选填）'"
        />
      </div>
      <div class="form-item">
        <label class="form-label">提交说明</label>
        <el-input
          v-model="submitDialog.comment"
          type="textarea"
          :rows="2"
          placeholder="提交说明（选填），例如：已完成内部评审"
        />
      </div>
      <template #footer>
        <div class="dialog-footer">
          <el-button @click="submitDialog.open = false">取消</el-button>
          <el-button type="primary" :loading="submitDialog.saving" @click="confirmSubmit">提交审批</el-button>
        </div>
      </template>
    </el-dialog>

    <!-- 恢复历史版弹窗 -->
    <el-dialog v-model="restoreDialog.open" title="恢复到当前草稿" width="500px" :close-on-click-modal="false" append-to-body>
      <div class="form-hint" style="margin-bottom: 10px; line-height: 1.8">
        将历史版 <strong>V{{ restoreDialog.item?.rev_no }}</strong> 的内容复制到当前草稿
        <strong>V{{ current?.rev_no }}</strong>（覆盖草稿当前内容；历史版不动、不产生新版本号）。
      </div>
      <div class="form-item">
        <label class="form-label">引用处理方式</label>
        <el-radio-group v-model="restoreDialog.refsMode">
          <el-radio value="pinned">固定为历史版冻结的上游版本</el-radio>
          <el-radio value="follow_latest">跟随上游最新已发布版本</el-radio>
        </el-radio-group>
      </div>
      <template #footer>
        <div class="dialog-footer">
          <el-button @click="restoreDialog.open = false">取消</el-button>
          <el-button type="warning" :loading="restoreDialog.saving" @click="confirmRestore">确定恢复</el-button>
        </div>
      </template>
    </el-dialog>

    <!-- 引用模式弹窗 -->
    <el-dialog v-model="refDialog.open" title="切换引用模式" width="500px" :close-on-click-modal="false" append-to-body>
      <div class="form-hint" style="margin-bottom: 10px; line-height: 1.8">
        引用：{{ refScopeLabel(refDialog.ref?.ref_scope_type) }}。草稿阶段可跟随最新已发布版本，或固定到某个已发布版本；
        提交审批时会自动冻结为固定版本。
      </div>
      <div class="form-item" style="margin-bottom: 10px">
        <label class="form-label">引用模式</label>
        <el-radio-group v-model="refDialog.mode">
          <el-radio value="follow_latest">跟随最新已发布版本</el-radio>
          <el-radio value="pinned">固定版本</el-radio>
        </el-radio-group>
      </div>
      <div v-if="refDialog.mode === 'pinned'" class="form-item">
        <label class="form-label">固定到版本</label>
        <el-select v-model="refDialog.refRevisionId" placeholder="选择已发布版本" style="width: 100%">
          <el-option
            v-for="p in refDialog.options"
            :key="p.id"
            :label="`V${p.rev_no}${p.reason ? ' · ' + p.reason : ''}${p.is_effective ? '（当前生效）' : ''}`"
            :value="p.id"
          />
        </el-select>
      </div>
      <template #footer>
        <div class="dialog-footer">
          <el-button @click="refDialog.open = false">取消</el-button>
          <el-button type="primary" :loading="refDialog.saving" @click="confirmRefDialog">确定</el-button>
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
.ref-line {
  display: inline-flex;
  align-items: center;
  gap: 4px;
}
</style>
