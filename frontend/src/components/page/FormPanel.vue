<script setup lang="ts">
import { computed, reactive, ref, watch } from 'vue'
import type { Panel } from '@/types/page'
import type { PageContext } from '@/composables/usePageView'
import { useToastStore } from '@/stores/toast'

const props = defineProps<{ panel: Panel; ctx: PageContext }>()
const toast = useToastStore()

const fields = computed<any[]>(() => props.panel.meta?.fields || [])
const sectionKey = computed<string>(() => props.panel.meta?.section_key || '')
const formKey = computed<string>(() => props.panel.meta?.form_key || '')
const readonly = computed(() => !props.ctx.editable.value)

/** 本地草稿：只有点保存才写库，避免每敲一个字就发请求 */
const draft = reactive<Record<string, string>>({})
const baseline = ref<Record<string, string>>({})

function reset() {
  const values: Record<string, any> = props.panel.meta?.values || {}
  const next: Record<string, string> = {}
  for (const f of fields.value) next[f.field_key] = values[f.field_key] ?? ''
  Object.keys(draft).forEach((k) => delete draft[k])
  Object.assign(draft, next)
  baseline.value = { ...next }
}

watch(() => props.panel, reset, { immediate: true })

const dirtyKeys = computed(() =>
  fields.value.map((f) => f.field_key).filter((k) => (draft[k] ?? '') !== (baseline.value[k] ?? '')),
)

async function save() {
  if (!dirtyKeys.value.length) return
  try {
    await props.ctx.saveForm(
      dirtyKeys.value.map((key) => ({
        section_key: sectionKey.value,
        field_key: key,
        value_text: draft[key] === '' ? null : draft[key],
      })),
    )
    reset()
    toast.push('已保存', 'ok')
  } catch (e: any) {
    toast.push(e.message || '保存失败', 'err')
  }
}
</script>

<template>
  <div class="sub-card">
    <div class="sub-card-head">
      <span class="panel-title" style="font-size: 13px">{{ panel.label }}</span>
      <span v-if="dirtyKeys.length" class="tag tag-amber">{{ dirtyKeys.length }} 项待保存</span>
      <span v-if="!readonly" class="muted" style="font-size: 11px">{{ formKey }}</span>
      <div style="flex: 1"></div>
      <span v-if="readonly" class="tag">只读</span>
      <el-button v-else size="small" type="primary" :disabled="!dirtyKeys.length || ctx.saving.value" @click="save">
        保存
      </el-button>
    </div>
    <p v-if="panel.hint" class="form-hint" style="margin: 0 12px 8px">{{ panel.hint }}</p>
    <div class="form-grid cols-3" style="padding: 0 12px 12px">
      <div v-for="f in fields" :key="f.field_key" class="form-item" :class="f.form === 'textarea' ? 'span-4' : f.form === 'date' ? '' : 'span-2'">
        <label class="form-label">
          {{ f.label }}
          <span v-if="f.unit" class="muted">（{{ f.unit }}）</span>
        </label>
        <el-select
          v-if="f.form === 'select'"
          v-model="draft[f.field_key]"
          :disabled="readonly || f.readonly"
          clearable
          placeholder="— 未选 —"
          style="width: 100%"
        >
          <el-option v-for="o in f.options || []" :key="o.value" :label="o.label" :value="o.value" />
        </el-select>
        <el-input
          v-else-if="f.form === 'textarea'"
          v-model="draft[f.field_key]"
          type="textarea"
          :rows="2"
          :readonly="readonly || f.readonly"
          :placeholder="f.placeholder || ''"
        />
        <el-input
          v-else
          v-model="draft[f.field_key]"
          :type="f.form === 'date' ? 'date' : 'text'"
          :readonly="readonly || f.readonly"
          :placeholder="f.placeholder || ''"
        />
      </div>
    </div>
  </div>
</template>
