<script setup lang="ts">
import { ElMessage } from 'element-plus'

const props = defineProps<{
  files: any[]
  constants: any
}>()
const emit = defineEmits<{ (e: 'add'): void; (e: 'remove', index: number): void }>()

function onUpload(file: any) {
  ElMessage.info('附件上传暂未接入，当前仅保留字段结构')
}
</script>

<template>
  <div class="table-scroll">
    <table class="grid-table" style="width: 100%">
      <thead>
        <tr>
          <th style="min-width: 170px; text-align: left">文件类型</th>
          <th style="min-width: 160px; text-align: left">文件编号</th>
          <th style="min-width: 260px; text-align: left">文件名</th>
          <th style="width: 150px">上传</th>
          <th style="width: 80px">操作</th>
        </tr>
      </thead>
      <tbody>
        <tr v-for="(f, idx) in files" :key="idx">
          <td>
            <select class="cell-select" v-model="f.file_type">
              <option :value="null">请选择</option>
              <option v-for="t in constants.support_file_types" :key="t" :value="t">{{ t }}</option>
              <option v-if="f.file_type && !constants.support_file_types.includes(f.file_type)" :value="f.file_type">{{ f.file_type }}</option>
            </select>
          </td>
          <td><input class="cell-input" v-model="f.file_no" placeholder="如 IN-001" /></td>
          <td><input class="cell-input" v-model="f.file_name" placeholder="文件名" /></td>
          <td style="text-align: center">
            <span v-if="f.attachment" class="tag tag-blue">{{ f.attachment.name || '已上传' }}</span>
            <el-button v-else link type="primary" size="small" @click="onUpload(f)">上传</el-button>
          </td>
          <td style="text-align: center">
            <el-button link type="danger" size="small" @click="emit('remove', idx)">删除</el-button>
          </td>
        </tr>
        <tr v-if="!files.length">
          <td colspan="5" class="muted" style="text-align: center; padding: 18px">暂无支撑文件</td>
        </tr>
      </tbody>
    </table>
  </div>
  <div style="margin-top: 10px">
    <el-button type="primary" plain size="small" @click="emit('add')">+ 添加支撑文件</el-button>
  </div>
</template>
