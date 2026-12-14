<script setup lang="ts">
const props = defineProps<{
  subProjects: any[]
  platforms: any[]
  platformOptions: Record<string, any>
}>()
const emit = defineEmits<{ (e: 'add'): void; (e: 'remove', index: number): void }>()

function optionsFor(sp: any) {
  const pid = sp.platform_id
  return pid ? props.platformOptions[String(pid)] || { front_suspensions: [], rear_suspensions: [] } : { front_suspensions: [], rear_suspensions: [] }
}

function onPlatformChange(sp: any) {
  // 平台变化 → 前/后悬可选项随之变化，清空已选方案
  sp.front_suspension = null
  sp.rear_suspension = null
}
</script>

<template>
  <div class="table-scroll">
    <table class="grid-table" style="width: 100%">
      <thead>
        <tr>
          <th style="width: 60px">序号</th>
          <th style="min-width: 220px; text-align: left">项目名称（子项目）</th>
          <th style="min-width: 190px; text-align: left">平台</th>
          <th style="min-width: 220px; text-align: left">前悬（来自平台结构）</th>
          <th style="min-width: 220px; text-align: left">后悬（来自平台结构）</th>
          <th style="width: 80px">操作</th>
        </tr>
      </thead>
      <tbody>
        <tr v-for="(sp, idx) in subProjects" :key="sp.id ?? `new-${idx}`">
          <td style="text-align: center" class="muted">{{ idx + 1 }}</td>
          <td>
            <input class="cell-input" v-model="sp.name" placeholder="如 长续航版" />
          </td>
          <td>
            <select class="cell-select" v-model="sp.platform_id" @change="onPlatformChange(sp)">
              <option :value="null">未选择</option>
              <option v-for="p in platforms" :key="p.id" :value="p.id">{{ p.name }}</option>
            </select>
          </td>
          <td>
            <select class="cell-select" v-model="sp.front_suspension">
              <option :value="null">未选择</option>
              <option v-for="o in optionsFor(sp).front_suspensions" :key="o" :value="o">{{ o }}</option>
              <option v-if="sp.front_suspension && !optionsFor(sp).front_suspensions.includes(sp.front_suspension)" :value="sp.front_suspension">
                {{ sp.front_suspension }}
              </option>
            </select>
          </td>
          <td>
            <select class="cell-select" v-model="sp.rear_suspension">
              <option :value="null">未选择</option>
              <option v-for="o in optionsFor(sp).rear_suspensions" :key="o" :value="o">{{ o }}</option>
              <option v-if="sp.rear_suspension && !optionsFor(sp).rear_suspensions.includes(sp.rear_suspension)" :value="sp.rear_suspension">
                {{ sp.rear_suspension }}
              </option>
            </select>
          </td>
          <td style="text-align: center">
            <el-button link type="danger" size="small" @click="emit('remove', idx)">删除</el-button>
          </td>
        </tr>
        <tr v-if="!subProjects.length">
          <td colspan="6" class="muted" style="text-align: center; padding: 18px">暂无子项目，点击下方按钮添加</td>
        </tr>
      </tbody>
    </table>
  </div>
  <div style="margin-top: 10px">
    <el-button type="primary" plain size="small" @click="emit('add')">+ 添加子项目</el-button>
  </div>
</template>
