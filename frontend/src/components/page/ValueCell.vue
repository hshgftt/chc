<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, ref } from 'vue'
import type { Cell, ValueForm } from '@/types/page'
import { FORM_OPTIONS, formatCell, formFieldLabels, fromCell, toCell } from '@/utils/pageFormat'

const props = defineProps<{
  cell: Cell | null
  unit?: string | null
  readonly?: boolean
  pending?: boolean
}>()

const emit = defineEmits<{ (e: 'save', cell: Cell | null): void }>()

const root = ref<HTMLElement | null>(null)
const inputA = ref<HTMLInputElement | null>(null)
const open = ref(false)
const form = ref<ValueForm>('plain')
const a = ref('')
const b = ref('')
const text = ref('')

const text$ = computed(() => formatCell(props.cell, props.unit))
const labels = computed(() => formFieldLabels(form.value))
const isText = computed(() => form.value === 'text')

function begin() {
  if (props.readonly) return
  const init = fromCell(props.cell)
  form.value = init.form
  a.value = init.a
  b.value = init.b
  text.value = init.text
  open.value = true
  document.addEventListener('mousedown', onOutside, true)
  void nextTick(() => inputA.value?.focus())
}

function close() {
  open.value = false
  document.removeEventListener('mousedown', onOutside, true)
}

function commit() {
  if (!open.value) return
  emit('save', toCell(form.value, a.value, b.value, text.value))
  close()
}

function clear() {
  emit('save', null)
  close()
}

function onOutside(e: MouseEvent) {
  if (!root.value?.contains(e.target as Node)) commit()
}

function onKey(e: KeyboardEvent) {
  if (e.key === 'Enter') commit()
  if (e.key === 'Escape') close()
}

onBeforeUnmount(() => document.removeEventListener('mousedown', onOutside, true))
</script>

<template>
  <div ref="root" class="vc-cell" :class="{ readonly, active: open }" @click="begin">
    <template v-if="!open">
      <span v-if="text$">{{ text$ }}</span>
      <span v-else class="muted">—</span>
      <span v-if="pending" class="vc-dot" title="待保存" />
    </template>
    <div v-else class="vc-editor" @click.stop @mousedown.stop>
      <div class="form-hint" style="font-size: 11px">目标形式决定比较口径，选错会导致判定不一致</div>
      <div style="margin-bottom: 6px">
        <select v-model="form" class="cell-select" style="width: 100%">
          <option v-for="o in FORM_OPTIONS" :key="o.value" :value="o.value">{{ o.label }}</option>
        </select>
      </div>
      <div v-if="isText" style="margin-bottom: 6px">
        <input v-model="text" class="cell-input" placeholder="文本" @keydown="onKey" />
      </div>
      <div v-else style="display: flex; gap: 4px; align-items: center; margin-bottom: 6px">
        <input ref="inputA" v-model="a" class="cell-input" :placeholder="labels?.[0]" @keydown="onKey" />
        <input v-if="labels?.[1]" v-model="b" class="cell-input" :placeholder="labels[1]" @keydown="onKey" />
        <span v-if="unit" class="muted" style="font-size: 11px">{{ unit }}</span>
      </div>
      <div style="display: flex; gap: 4px; justify-content: flex-end">
        <el-button size="small" link type="danger" @click="clear">清空</el-button>
        <el-button size="small" @click="close">取消</el-button>
        <el-button size="small" type="primary" @click="commit">确定</el-button>
      </div>
    </div>
  </div>
</template>

<style scoped>
.vc-cell {
  min-height: 26px;
  padding: 3px 5px;
  border-radius: 4px;
  cursor: pointer;
  position: relative;
  text-align: center;
}
.vc-cell:not(.readonly):hover {
  background: #eef4ff;
  outline: 1px solid #b8cdf0;
}
.vc-cell.active {
  outline: 2px solid var(--vd-primary, #2563eb);
}
.vc-cell.readonly {
  cursor: default;
}
.vc-dot {
  position: absolute;
  right: 2px;
  top: 2px;
  width: 6px;
  height: 6px;
  border-radius: 50%;
  background: #d97706;
}
.vc-editor {
  position: absolute;
  z-index: 30;
  min-width: 240px;
  padding: 10px;
  background: #fff;
  border: 1px solid #d5dce8;
  border-radius: 6px;
  box-shadow: 0 6px 24px rgba(15, 23, 42, 0.16);
  text-align: left;
  cursor: default;
}
</style>
