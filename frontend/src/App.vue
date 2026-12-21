<script setup lang="ts">
import { computed, onMounted, reactive, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ElMessage, ElMessageBox } from 'element-plus'
import { PLATFORM_PAGES } from '@/platformPages'
import { useAppStore } from '@/stores/app'
import { useSessionStore } from '@/stores/session'
import { useApprovalStore } from '@/stores/approval'
import { useRevisionStore } from '@/stores/revision'

const route = useRoute()
const router = useRouter()
const store = useAppStore()
const session = useSessionStore()
const approval = useApprovalStore()
const rev = useRevisionStore()

const platforms = computed(() => store.platforms)
const expandedPlatforms = reactive<Record<string, boolean>>({})
const openSections = reactive({ platform: true, vehicle: true })

const activePlatformId = computed(() => {
  const pid = route.params.platformId
  return pid ? String(pid) : null
})

function platformPath(pid: string, page: string) {
  return `/platform/${pid}/${page}`
}

function togglePlatform(pid: string) {
  expandedPlatforms[pid] = !expandedPlatforms[pid]
}

function toggleSection(key: 'platform' | 'vehicle') {
  openSections[key] = !openSections[key]
}

async function loadPlatforms() {
  const list = await store.ensurePlatforms()
  const target = activePlatformId.value || list[0]?.id
  if (target) expandedPlatforms[target] = true
}

watch(
  () => route.params.platformId,
  (pid) => {
    if (pid) expandedPlatforms[String(pid)] = true
  },
)

// ---------------- 当前用户（演示切换，X-User-Id） ----------------
const userId = computed({
  get: () => session.currentUserId,
  set: (v: string) => session.switchUser(v),
})

// ---------------- 待我审批 ----------------
const approvalDialog = ref(false)

const SCOPE_LABEL: Record<string, string> = {
  platform: '平台开发',
  project: '开发策划',
  sub_project: '目标定义',
}
const scopeLabel = (t: string) => SCOPE_LABEL[t] || t
const fmtTime = (s: string | null) => (s || '').slice(0, 16).replace('T', ' ')

function openApprovals() {
  approval.loadPendingMine().catch(() => {})
  approvalDialog.value = true
}

async function decide(a: any, action: 'approve' | 'reject') {
  let comment = ''
  try {
    const res: any = await ElMessageBox.prompt(
      action === 'approve'
        ? `${scopeLabel(a.scope_type)} V${a.rev_no} 审批通过后发布并自动开启下一版草稿。审批意见（选填）：`
        : `${scopeLabel(a.scope_type)} V${a.rev_no} 驳回后退回草稿。请填写驳回原因：`,
      action === 'approve' ? '审批通过' : '驳回',
      {
        confirmButtonText: action === 'approve' ? '通过' : '驳回',
        cancelButtonText: '取消',
        inputType: 'textarea',
        inputPlaceholder: action === 'approve' ? '审批意见（选填）' : '驳回原因（必填）',
        inputValidator:
          action === 'reject' ? (v: string) => !!(v || '').trim() || '请填写驳回原因' : undefined,
      },
    )
    comment = (res?.value || '').trim()
  } catch {
    return
  }
  try {
    if (action === 'approve') {
      const r = await rev.approve(a.scope_type, a.scope_id, a.id, comment || null)
      ElMessage.success(
        `已通过并发布 V${r.revision?.rev_no ?? ''}，已自动开启 V${r.new_draft?.rev_no ?? ''} 草稿`,
      )
    } else {
      await rev.reject(a.scope_type, a.scope_id, a.id, comment)
      ElMessage.success('已驳回，版本退回草稿')
    }
  } catch (e: any) {
    ElMessage.error(e.message)
  }
}

watch(
  () => session.currentUserId,
  () => {
    approval.loadPendingMine().catch(() => {})
  },
)

onMounted(async () => {
  loadPlatforms()
  try {
    await session.ensureUsers()
  } catch {
    /* 用户列表加载失败时保持后端默认用户 */
  }
  approval.loadPendingMine().catch(() => {})
})

function goDefault() {
  if (platforms.value.length) router.push(platformPath(platforms.value[0].id, 'basic'))
}
</script>

<template>
  <div class="app-shell">
    <aside class="sidebar">
      <div class="brand">
        <div class="brand-mark">VD</div>
        <div>
          <div class="brand-title">VD 项目管理</div>
          <div class="brand-sub">性能开发协同平台</div>
        </div>
      </div>

      <div class="sidebar-scroll">
        <!-- 一级：车型看板 -->
        <div class="tree-section">
          <router-link to="/dashboard" class="nav-item" :class="{ active: route.path === '/dashboard' }">
            <span class="nav-icon">◈</span>车型看板
          </router-link>
          <div class="nav-item" :class="{ active: approvalDialog }" @click="openApprovals">
            <span class="nav-icon">✓</span>待我审批
            <span v-if="approval.pendingMine.length" class="tag tag-amber" style="margin-left: 6px">
              {{ approval.pendingMine.length }}
            </span>
          </div>
        </div>

        <!-- 一级：平台开发 → 二级：平台 → 三级：页面 -->
        <div class="tree-section">
          <div class="tree-section-head" @click="toggleSection('platform')">
            <span class="tree-caret" :class="{ open: openSections.platform }">▶</span>
            平台开发
          </div>
          <div v-show="openSections.platform" class="tree-children">
            <div v-for="p in platforms" :key="p.id">
              <div class="tree-node-head" @click="togglePlatform(p.id)">
                <span class="tree-caret" :class="{ open: expandedPlatforms[p.id] }">▶</span>
                <span style="flex: 1">{{ p.name }}</span>
                <span class="module-count">{{ p.module_count }}</span>
              </div>
              <div v-show="expandedPlatforms[p.id]" class="tree-children">
                <router-link
                  v-for="pg in PLATFORM_PAGES"
                  :key="pg.key"
                  :to="platformPath(p.id, pg.key)"
                  class="tree-leaf"
                  :class="{ active: route.path === platformPath(p.id, pg.key) }"
                >
                  {{ pg.label }}
                </router-link>
              </div>
            </div>
            <div v-if="!platforms.length" class="tree-leaf" @click="goDefault">暂无平台</div>
          </div>
        </div>

        <!-- 一级：车型开发 -->
        <div class="tree-section">
          <div class="tree-section-head" @click="toggleSection('vehicle')">
            <span class="tree-caret" :class="{ open: openSections.vehicle }">▶</span>
            车型开发
          </div>
          <div v-show="openSections.vehicle" class="tree-children">
            <router-link
              to="/development-planning"
              class="nav-item sub"
              :class="{ active: route.path === '/development-planning' }"
            >
              开发策划
            </router-link>
            <router-link
              to="/target-definition"
              class="nav-item sub"
              :class="{ active: route.path === '/target-definition' }"
            >
              目标定义
            </router-link>
          </div>
        </div>
      </div>

      <div class="sidebar-foot">
        <div style="margin-bottom: 8px">
          <div class="muted" style="font-size: 11px; margin-bottom: 4px">当前用户（演示切换）</div>
          <el-select v-model="userId" size="small" style="width: 100%">
            <el-option
              v-for="u in session.users"
              :key="u.id"
              :label="`${u.name}（${u.employee_no}${u.is_admin ? ' · 管理员' : ''}）`"
              :value="u.employee_no"
            />
          </el-select>
        </div>
        数据模型 v2：结构层 / 版本层 / 值层 / 权限审批 / 提醒通知 / 审计
      </div>
    </aside>
    <div class="main-area">
      <router-view :key="route.fullPath" />
    </div>

    <!-- 待我审批（全局待办） -->
    <el-dialog v-model="approvalDialog" title="待我审批" width="680px" append-to-body>
      <div v-if="!approval.pendingMine.length" class="empty-state" style="padding: 24px">
        暂无待审批事项
      </div>
      <div v-for="a in approval.pendingMine" :key="a.id" class="sub-card" style="margin-bottom: 10px">
        <div class="sub-card-head">
          <span class="tag tag-amber">待审批</span>
          <b style="margin-left: 6px">{{ scopeLabel(a.scope_type) }} · V{{ a.rev_no }}</b>
          <span class="muted small" style="margin-left: 8px">
            提交人：{{ a.submitted_by_name || '—' }} · {{ fmtTime(a.submitted_at) }}
          </span>
        </div>
        <div style="padding: 4px 0 8px; line-height: 1.8; font-size: 13px">
          <div>升版原因：{{ a.reason || '—' }}</div>
          <div v-if="a.submit_comment" class="muted">提交说明：{{ a.submit_comment }}</div>
        </div>
        <div class="dialog-footer">
          <el-button size="small" type="success" @click="decide(a, 'approve')">通过</el-button>
          <el-button size="small" type="danger" plain @click="decide(a, 'reject')">驳回</el-button>
        </div>
      </div>
    </el-dialog>
  </div>
</template>
