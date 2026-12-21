<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import type { SourceIn } from '@/types/page'
import type { PageContext } from '@/composables/usePageView'
import { useMetaStore } from '@/stores/meta'
import { useToastStore } from '@/stores/toast'

const props = defineProps<{ ctx: PageContext; panel: any }>()
const meta = useMetaStore()
const toast = useToastStore()

const ROLE_META: Array<{ role: string; label: string; single: boolean }> = [
  { role: 'basic', label: '基础车', single: true },
  { role: 'other_basic', label: '其他基础车', single: false },
  { role: 'core_competitor', label: '核心竞品', single: true },
  { role: 'market_competitor', label: '市场竞品', single: false },
  { role: 'other_competitor', label: '其他竞品', single: false },
]

const draft = ref<SourceIn[]>([])
const vehicles = computed<any[]>(() => meta.vehicles)
const canEdit = computed(() => props.ctx.editable.value)

function reset() {
  const flat: SourceIn[] = []
  const sources = props.ctx.data.value?.sources || {}
  for (const [role, items] of Object.entries(sources)) {
    for (const it of items as any[]) {
      flat.push({
        key: `e:${it.source_id}`,
        role,
        seq: it.seq,
        vehicle_id: it.vehicle_id || null,
        attachment_id: it.attachment_id || null,
      })
    }
  }
  draft.value = flat
}

watch(() => props.ctx.data.value?.revision.id, reset, { immediate: true })

const rowsOf = (role: string) => draft.value.filter((s) => s.role === role)
function add(role: string, single: boolean) {
  const list = rowsOf(role)
  draft.value.push({ role, seq: single ? 1 : list.length + 1, vehicle_id: null })
}
function remove(item: SourceIn) {
  const idx = draft.value.indexOf(item)
  if (idx >= 0) draft.value.splice(idx, 1)
}
function renumber() {
  const counts: Record<string, number> = {}
  for (const s of draft.value) {
    counts[s.role] = (counts[s.role] || 0) + 1
    s.seq = counts[s.role]
  }
}
const invalid = computed(() => draft.value.some((s) => !s.vehicle_id))

async function save() {
  if (!canEdit.value) return
  if (invalid.value) return
  renumber()
  try {
    await props.ctx.saveSources(draft.value)
    toast.push('车型来源已更新，列已重排', 'ok')
  } catch (e: any) {
    toast.push(e.message || '保存来源失败', 'err')
  }
}
</script>

<template>
  <div class="sub-card">
    <div class="sub-card-head">
      <span class="panel-title" style="font-size: 13px">{{ panel.label }}</span>
      <span v-if="invalid" class="tag tag-amber">每行都要选车</span>
      <div style="flex: 1"></div>
      <el-button size="small" :disabled="!canEdit" @click="reset">还原</el-button>
      <el-button size="small" type="primary" :disabled="!canEdit || invalid" @click="save">保存来源</el-button>
    </div>
    <p v-if="panel.hint" class="form-hint" style="margin: 0 12px 8px">{{ panel.hint }}</p>
    <div style="padding: 0 12px 12px">
      <div v-for="meta in ROLE_META" :key="meta.role" style="display: flex; flex-wrap: wrap; gap: 8px; align-items: center; margin-bottom: 6px">
        <span class="tag" style="min-width: 86px; justify-content: center">{{ meta.label }}</span>
        <div v-for="(s, i) in rowsOf(meta.role)" :key="`${meta.role}-${i}`" style="display: flex; gap: 4px">
          <el-select v-model="s.vehicle_id" size="small" filterable placeholder="选择车型…" style="width: 260px" :disabled="!canEdit">
            <el-option v-for="v in vehicles" :key="v.id" :label="v.full_name" :value="v.id" />
          </el-select>
          <el-button size="small" :disabled="!canEdit" title="移除" @click="remove(s)">✕</el-button>
        </div>
        <el-button
          size="small"
          :disabled="!canEdit || (meta.single && rowsOf(meta.role).length >= 1)"
          @click="add(meta.role, meta.single)"
        >
          + 添加
        </el-button>
      </div>
    </div>
  </div>
</template>
