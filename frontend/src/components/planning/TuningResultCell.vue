<script setup lang="ts">
import { computed, ref } from 'vue'
import { ElMessage } from 'element-plus'

const props = defineProps<{
  result: any
  subProjects: any[]
  selfSubProjectId: string | null
  projectCode: string
}>()

const visible = ref(false)

function ensure() {
  if (!props.result.attachments) props.result.attachments = []
}

const subName = (id: any) => props.subProjects.find((s) => s.id === id)?.name || '（未选择）'

const summary = computed(() => {
  const r = props.result || {}
  switch (r.mode) {
    case 'new':
      return '全新调校'
    case 'borrow':
      return `借用·${r.borrow_sub_project_id ? subName(r.borrow_sub_project_id) : '未选择'}`
    case 'same_as':
      return `视同${r.same_as_sub_project_id ? subName(r.same_as_sub_project_id) : '未选择'}`
    case 'other':
      return `其它${r.other_note ? '·' + r.other_note : '（待填说明）'}`
    default:
      return ''
  }
})

const otherOptions = computed(() => props.subProjects.filter((s) => s.id !== props.selfSubProjectId))

function onModeChange(mode: string) {
  ensure()
  const r = props.result
  if (mode !== 'borrow') {
    r.borrow_project_code = null
    r.borrow_sub_project_id = null
  } else {
    r.borrow_project_code = props.projectCode
  }
  if (mode !== 'same_as') r.same_as_sub_project_id = null
  if (mode !== 'other') r.other_note = null
}

function clearResult() {
  const r = props.result
  r.mode = null
  r.borrow_project_code = null
  r.borrow_sub_project_id = null
  r.same_as_sub_project_id = null
  r.other_note = null
  r.attachments = []
  visible.value = false
}

function confirm() {
  const r = props.result
  if (r.mode === 'other' && !(r.other_note || '').trim()) {
    ElMessage.warning('选择「其它」时必须填写补充说明')
    return
  }
  if (r.mode === 'same_as' && !r.same_as_sub_project_id) {
    ElMessage.warning('请选择要视同的子项目')
    return
  }
  if (r.mode === 'borrow' && !r.borrow_sub_project_id) {
    ElMessage.warning('请选择要借用的子项目')
    return
  }
  visible.value = false
}
</script>

<template>
  <el-popover v-model:visible="visible" trigger="click" placement="bottom-start" :width="320">
    <template #reference>
      <span
        class="tag"
        :class="result?.mode === 'other' && !result?.other_note ? 'tag-amber' : result?.mode ? 'tag-blue' : ''"
        style="cursor: pointer; max-width: 150px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; display: inline-block"
      >
        {{ summary || '请选择' }}
      </span>
    </template>
    <div style="display: flex; flex-direction: column; gap: 10px">
      <div style="font-weight: 600">策划结果</div>
      <el-radio-group v-model="result.mode" size="small" @change="onModeChange">
        <el-radio value="new">全新调校</el-radio>
        <el-radio value="borrow">借用</el-radio>
        <el-radio value="same_as">视同</el-radio>
        <el-radio value="other">其它</el-radio>
      </el-radio-group>
      <template v-if="result.mode === 'borrow'">
        <el-select v-model="result.borrow_sub_project_id" size="small" placeholder="选择被借用子项目（本项目内）" @change="ensure">
          <el-option v-for="s in otherOptions" :key="s.id" :label="s.name" :value="s.id" />
        </el-select>
        <div class="form-hint">项目：{{ projectCode }}，借用项目={{ result.borrow_project_code || projectCode }}</div>
      </template>
      <template v-if="result.mode === 'same_as'">
        <el-select v-model="result.same_as_sub_project_id" size="small" placeholder="选择要视同的子项目" @change="ensure">
          <el-option v-for="s in otherOptions" :key="s.id" :label="s.name" :value="s.id" />
        </el-select>
      </template>
      <template v-if="result.mode === 'other'">
        <el-input
          v-model="result.other_note"
          type="textarea"
          :rows="2"
          size="small"
          placeholder="补充说明（必填，保存/升版时校验）"
        />
        <div class="form-hint">附件：<span class="muted">上传能力暂未接入</span></div>
      </template>
      <div style="display: flex; justify-content: flex-end; gap: 8px">
        <el-button size="small" @click="clearResult">清空</el-button>
        <el-button size="small" type="primary" @click="confirm">完成</el-button>
      </div>
    </div>
  </el-popover>
</template>
