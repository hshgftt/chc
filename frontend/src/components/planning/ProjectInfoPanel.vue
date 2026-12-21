<script setup lang="ts">
import { computed } from 'vue'

const props = defineProps<{
  project: any
  constants: any
  platforms: any[]
}>()
const emit = defineEmits<{ (e: 'platform-change', platformId: string | null): void }>()

const improvementError = computed(() => {
  const imp = props.project.improvement || {}
  return imp.has === true && !(imp.directions && imp.directions.length)
})

function ensureImprovement() {
  if (!props.project.improvement) props.project.improvement = { has: null, directions: [], other: '' }
  if (!props.project.improvement.directions) props.project.improvement.directions = []
}

function onHasChange(val: any) {
  ensureImprovement()
  if (val !== true) props.project.improvement.directions = []
  if (val !== false) props.project.improvement.other = ''
}

function onBrandChange() {
  // 品牌变更 → 清空大系列（联动重置下游选项）
  props.project.series = ''
}

function onPlatformChange(val: any) {
  emit('platform-change', val ?? null)
}

const showTypeNote = computed(() => !!props.project.project_type)
</script>

<template>
  <div class="form-grid">
    <div class="form-item">
      <label class="form-label">项目代号<span class="req">*</span></label>
      <el-input v-model="project.code" placeholder="如 VP1" />
    </div>
    <div class="form-item">
      <label class="form-label">项目名称</label>
      <el-input v-model="project.name" placeholder="项目名称" />
    </div>
    <div class="form-item">
      <label class="form-label">品牌</label>
      <el-select v-model="project.brand" clearable placeholder="请选择" @change="onBrandChange">
        <el-option v-for="b in constants.brands" :key="b" :label="b" :value="b" />
      </el-select>
    </div>
    <div class="form-item">
      <label class="form-label">大系列</label>
      <el-input v-model="project.series" placeholder="品牌变更后重置" />
    </div>

    <div class="form-item">
      <label class="form-label">是否出口</label>
      <el-select v-model="project.is_export" clearable placeholder="请选择">
        <el-option label="是" :value="true" />
        <el-option label="否" :value="false" />
      </el-select>
    </div>
    <div class="form-item">
      <label class="form-label">销售地区</label>
      <el-select
        v-model="project.sales_regions"
        multiple
        filterable
        allow-create
        default-first-option
        :reserve-keyword="false"
        placeholder="输入后回车添加，如 中国 / 欧洲"
      />
    </div>
    <div class="form-item">
      <label class="form-label">所属平台</label>
      <el-select v-model="project.platform_id" clearable placeholder="选择平台（同步到各子项目）" @change="onPlatformChange">
        <el-option v-for="p in platforms" :key="p.id" :label="`${p.name}（${p.platform_type || '-'}）`" :value="p.id" />
      </el-select>
    </div>
    <div class="form-item">
      <label class="form-label">项目类型</label>
      <el-select v-model="project.project_type" clearable placeholder="请选择">
        <el-option v-for="t in constants.project_types" :key="t" :label="t" :value="t" />
      </el-select>
    </div>

    <div v-if="showTypeNote" class="form-item span-2">
      <label class="form-label">项目类型说明</label>
      <el-input v-model="project.project_type_note" placeholder="补充说明项目类型" />
    </div>
    <div class="form-item">
      <label class="form-label">产品总监</label>
      <el-input v-model="project.product_director" />
    </div>
    <div class="form-item">
      <label class="form-label">研发经理</label>
      <el-input v-model="project.rd_manager" />
    </div>
    <div class="form-item">
      <label class="form-label">项目主管</label>
      <el-input v-model="project.project_supervisor" />
    </div>
    <div class="form-item">
      <label class="form-label">性能主管</label>
      <el-input v-model="project.performance_supervisor" />
    </div>

    <div class="form-item">
      <label class="form-label">动力学驾驶风格定位<span class="form-hint" style="margin-left: 6px">与目标定义页同源</span></label>
      <el-input v-model="project.driving_style" placeholder="如 运动型 / 舒适型（影响 BDS 衍生指标）" />
    </div>
    <div class="form-item">
      <label class="form-label">动力学性能市场定位</label>
      <el-select v-model="project.market_position" clearable placeholder="请选择">
        <el-option v-for="m in constants.market_positions" :key="m.code" :label="`${m.code} · ${m.label}`" :value="m.code" />
      </el-select>
    </div>
    <div class="form-item span-2">
      <label class="form-label">性能提升点</label>
      <div class="inline-row">
        <el-select
          v-model="project.improvement.has"
          clearable
          placeholder="有 / 无"
          style="width: 120px"
          @change="onHasChange"
        >
          <el-option label="有" :value="true" />
          <el-option label="无" :value="false" />
        </el-select>
        <template v-if="project.improvement.has === true">
          <el-checkbox-group v-model="project.improvement.directions">
            <el-checkbox v-for="d in constants.improvement_directions" :key="d" :value="d">{{ d }}</el-checkbox>
          </el-checkbox-group>
        </template>
        <template v-if="project.improvement.has === false">
          <el-input v-model="project.improvement.other" placeholder="补充说明（可选）" style="width: 220px" />
        </template>
      </div>
      <div v-if="improvementError" class="form-error">选择「有」时必须至少勾选一个方向</div>
    </div>

    <div class="form-item span-2">
      <label class="form-label">项目变化点</label>
      <el-input v-model="project.change_points" type="textarea" :rows="2" placeholder="相对上一代 / 平台的变化点" />
    </div>
    <div class="form-item span-2">
      <label class="form-label">项目开发背景</label>
      <el-input v-model="project.background" type="textarea" :rows="2" placeholder="项目背景说明" />
    </div>
  </div>
</template>
