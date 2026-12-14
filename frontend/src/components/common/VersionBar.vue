<script setup lang="ts">
import { computed, onMounted, reactive, ref, watch } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import * as api from '@/api'

/**
 * 版本条：显示当前最新版本、升版入口、历史版本列表与恢复。
 *
 * - 默认升版 = POST /api/versions（把当前已保存的工作区冻结为新版本）；
 * - 传入 upgradeHandler 时改走页面自己的升版保存（如平台基本信息：保存表单 + 冻结新版本一步完成）；
 * - 事件：loaded(latest_version) / upgraded / restored（页面据此重新加载数据）。
 */
const props = defineProps<{
  ownerType: 'platform' | 'project' | 'sub_project'
  ownerId: number | null
  scope: string
  upgradeHandler?: (reason: string) => Promise<void>
}>()

const emit = defineEmits<{
  (e: 'loaded', latestVersion: number): void
  (e: 'upgraded', version: number): void
  (e: 'restored', version: number): void
}>()

const items = ref<any[]>([])
const latestVersion = ref(0)
const loading = ref(false)

const dialog = reactive({ open: false, reason: '', saving: false })

const latest = computed(() => items.value.find((v) => v.is_latest) || null)
const latestMeta = computed(() => {
  const v = latest.value
  if (!v) return '尚未升版'
  const time = (v.created_at || '').slice(0, 16).replace('T', ' ')
  const reason = v.reason ? ` · ${v.reason}` : ' · 首发版'
  return `${time}${reason}`
})

const fmtTime = (s: string | null) => (s || '').slice(0, 16).replace('T', ' ')

async function load() {
  if (!props.ownerId) {
    items.value = []
    latestVersion.value = 0
    emit('loaded', 0)
    return
  }
  loading.value = true
  try {
    const res = await api.listVersions(props.ownerType, props.ownerId, props.scope)
    items.value = res.items || []
    latestVersion.value = res.latest_version || 0
    emit('loaded', latestVersion.value)
  } catch (e: any) {
    ElMessage.error(e.message)
  } finally {
    loading.value = false
  }
}

function openUpgrade() {
  dialog.reason = ''
  dialog.open = true
}

async function confirmUpgrade() {
  const reason = dialog.reason.trim()
  if (latestVersion.value >= 1 && !reason) {
    ElMessage.warning('升版必须填写升版原因')
    return
  }
  dialog.saving = true
  try {
    if (props.upgradeHandler) {
      await props.upgradeHandler(reason)
    } else {
      await api.createVersion({
        owner_type: props.ownerType,
        owner_id: props.ownerId,
        scope: props.scope,
        reason: reason || null,
      })
    }
    dialog.open = false
    await load()
    emit('upgraded', latestVersion.value)
    ElMessage.success(`已升版为 V${latestVersion.value}`)
  } catch (e: any) {
    ElMessage.error(e.message)
  } finally {
    dialog.saving = false
  }
}

async function restore(v: any) {
  try {
    await ElMessageBox.confirm(
      `恢复后会用 V${v.version} 的快照覆盖当前工作区内容（未升版的修改将丢失），确定恢复？`,
      '恢复历史版本',
      { type: 'warning' },
    )
  } catch {
    return
  }
  try {
    const res = await api.restoreVersion(v.id)
    emit('restored', res.version)
    ElMessage.success(`已恢复到 V${res.version} 的内容`)
  } catch (e: any) {
    ElMessage.error(e.message)
  }
}

watch(() => [props.ownerId, props.scope, props.ownerType], load)
onMounted(load)

defineExpose({ reload: load })
</script>

<template>
  <div class="version-bar" v-loading="loading">
    <span class="version-chip" :class="{ muted: !latestVersion }">{{ latestVersion ? `V${latestVersion}` : '未升版' }}</span>
    <span class="version-meta" :title="latestMeta">{{ latestMeta }}</span>
    <el-button size="small" type="primary" plain :disabled="!ownerId" @click="openUpgrade">升版</el-button>
    <el-popover placement="bottom-end" :width="400" trigger="click">
      <template #reference>
        <el-button size="small" :disabled="!ownerId">历史版本</el-button>
      </template>
      <div class="version-list">
        <div class="version-list-title">版本记录（{{ items.length }}）</div>
        <div v-for="v in items" :key="v.id" class="version-item">
          <div class="version-item-head">
            <span class="version-chip small">V{{ v.version }}</span>
            <span v-if="v.is_latest" class="tag tag-blue">最新</span>
            <span class="version-time">{{ fmtTime(v.created_at) }}</span>
          </div>
          <div class="version-reason">{{ v.reason || '（首发版，未填写原因）' }}</div>
          <div class="version-actions">
            <el-button link type="primary" size="small" @click="restore(v)">恢复到此版本</el-button>
          </div>
        </div>
        <div v-if="!items.length" class="muted" style="padding: 8px 0; font-size: 12px">
          尚无版本记录。点击「升版」把当前已保存的内容冻结为 V1。
        </div>
      </div>
    </el-popover>

    <el-dialog v-model="dialog.open" title="升版" width="480px" :close-on-click-modal="false" append-to-body>
      <div class="form-hint" style="margin-bottom: 10px; line-height: 1.7">
        升版会把当前已保存的内容冻结为 <strong>V{{ (latestVersion || 0) + 1 }}</strong>，历史版本只读保留、可随时恢复。<br />
        {{ latestVersion ? '请填写本次升版原因（必填）。' : '首次升版（V1）原因可留空。' }}
      </div>
      <el-input
        v-model="dialog.reason"
        type="textarea"
        :rows="3"
        :placeholder="latestVersion ? '升版原因（必填），例如：平台目标调整 / 节点计划变更' : '升版原因（选填）'"
      />
      <template #footer>
        <div class="dialog-footer">
          <el-button @click="dialog.open = false">取消</el-button>
          <el-button type="primary" :loading="dialog.saving" @click="confirmUpgrade">确定升版</el-button>
        </div>
      </template>
    </el-dialog>
  </div>
</template>
