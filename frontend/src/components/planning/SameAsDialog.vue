<script setup lang="ts">
import { ref, watch } from 'vue'
import { ElMessage } from 'element-plus'

const props = defineProps<{
  modelValue: boolean
  title: string
  options: { id: number; name: string }[]
  fields: { key: string; label: string }[]
}>()
const emit = defineEmits<{
  (e: 'update:modelValue', v: boolean): void
  (e: 'confirm', payload: { refId: number; keys: string[] }): void
}>()

const refId = ref<number | null>(null)
const checked = ref<string[]>([])

watch(
  () => props.modelValue,
  (open) => {
    if (open) {
      refId.value = null
      checked.value = props.fields.map((f) => f.key) // 打开时默认全选
    }
  },
)

const allChecked = () => checked.value.length === props.fields.length && props.fields.length > 0

function toggleAll() {
  checked.value = allChecked() ? [] : props.fields.map((f) => f.key)
}

function confirm() {
  if (!refId.value) {
    ElMessage.warning('请先选择要视同的项目')
    return
  }
  if (!checked.value.length) {
    ElMessage.warning('请至少勾选一个阶段/字段')
    return
  }
  emit('confirm', { refId: refId.value, keys: [...checked.value] })
  emit('update:modelValue', false)
}
</script>

<template>
  <el-dialog
    :model-value="modelValue"
    :title="title"
    width="560px"
    :close-on-click-modal="false"
    @update:model-value="emit('update:modelValue', $event)"
  >
    <div style="display: flex; flex-direction: column; gap: 12px">
      <div class="inline-row">
        <span class="form-label" style="width: 80px">视同项目</span>
        <el-select v-model="refId" placeholder="选择参照子项目" style="width: 260px" size="small">
          <el-option v-for="o in options" :key="o.id" :label="o.name" :value="o.id" />
        </el-select>
      </div>
      <div>
        <div class="inline-row" style="justify-content: space-between; margin-bottom: 6px">
          <span class="form-label">勾选范围（已选 {{ checked.length }} / {{ fields.length }}）</span>
          <el-button link type="primary" size="small" @click="toggleAll">{{ allChecked() ? '全不选' : '全选' }}</el-button>
        </div>
        <div class="same-as-grid">
          <el-checkbox-group v-model="checked">
            <el-checkbox v-for="f in fields" :key="f.key" :value="f.key">{{ f.label }}</el-checkbox>
          </el-checkbox-group>
        </div>
      </div>
      <div class="form-hint">确定后，当前行所勾选项的值将写为「视同{参照项目名称}」。</div>
    </div>
    <template #footer>
      <div class="dialog-footer">
        <el-button @click="emit('update:modelValue', false)">取消</el-button>
        <el-button type="primary" @click="confirm">确定</el-button>
      </div>
    </template>
  </el-dialog>
</template>

<style scoped>
.same-as-grid {
  max-height: 240px;
  overflow: auto;
  border: 1px solid var(--vd-border);
  border-radius: 6px;
  padding: 8px 10px;
  background: #fafcff;
}
.same-as-grid :deep(.el-checkbox) {
  width: 48%;
  margin-right: 0;
}
</style>
