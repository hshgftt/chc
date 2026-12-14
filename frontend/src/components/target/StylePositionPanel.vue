<script setup lang="ts">
import { computed } from 'vue'
import { ElMessage } from 'element-plus'
import {
  entitiesByRole,
  fillEntityFromVehicle,
  newEntityKey,
  removeEntity,
  ROLE_LABEL,
} from '@/utils/targetState'

const props = defineProps<{
  data: any
  definition: any
  context: any
  vehicles: any[]
  /** project = 目标定义页（核心/市场竞品限一台）；platform = 平台目标页（各类竞品均可多台增删） */
  mode?: 'project' | 'platform'
}>()

const isPlatform = computed(() => props.mode === 'platform')
const selfLabel = computed(() => (isPlatform.value ? '本平台' : '本项目'))
const styleLabel = computed(() => (isPlatform.value ? '平台方案' : '驾驶风格定位'))
const styleSource = computed(() => (isPlatform.value ? '平台基本信息（同源）' : '开发策划（项目级字段，同源）'))
const positionLabel = computed(() => (isPlatform.value ? '平台性能定位' : '性能市场定位'))

const positionMeta = computed(() => {
  const map: Record<string, any> = {}
  for (const m of props.data?.options?.market_positions || []) map[m.code] = m
  return map
})

const vehicleName = (id: number | null) => props.vehicles.find((v) => v.id === id)?.full_name || ''

const basicIds = computed(() => entitiesByRole(props.data, 'basic').map((e) => e.vehicle_id))
const otherBasicIds = computed(() => entitiesByRole(props.data, 'other_basic').map((e) => e.vehicle_id))
const coreId = computed(() => entitiesByRole(props.data, 'core_competitor')[0]?.vehicle_id ?? null)
const marketId = computed(() => entitiesByRole(props.data, 'market_competitor')[0]?.vehicle_id ?? null)
const coreList = computed(() => entitiesByRole(props.data, 'core_competitor'))
const marketList = computed(() => entitiesByRole(props.data, 'market_competitor'))
const others = computed(() => entitiesByRole(props.data, 'other_competitor'))

async function addEntity(role: string, vehicleId: number | null, sortOrder = 0) {
  const ent = {
    id: null,
    key: newEntityKey(),
    role,
    vehicle_id: vehicleId,
    name: vehicleId ? vehicleName(vehicleId) : '',
    sort_order: sortOrder,
  }
  props.data.entities.push(ent)
  if (vehicleId) {
    try {
      await fillEntityFromVehicle(props.data, ent, vehicleId)
    } catch (e: any) {
      ElMessage.error(e.message)
    }
  }
  return ent
}

async function onMultiChange(role: string, ids: number[]) {
  const current = entitiesByRole(props.data, role)
  for (const ent of current) {
    if (ent.vehicle_id !== null && !ids.includes(ent.vehicle_id)) removeEntity(props.data, ent.key)
  }
  let order = entitiesByRole(props.data, role).length
  for (const vid of ids) {
    if (!entitiesByRole(props.data, role).some((e) => e.vehicle_id === vid)) {
      await addEntity(role, vid, order++)
    }
  }
}

async function onSingleChange(role: string, vehicleId: number | null) {
  for (const ent of entitiesByRole(props.data, role)) removeEntity(props.data, ent.key)
  if (vehicleId) await addEntity(role, vehicleId, 0)
}

async function onRowSelect(entity: any, vehicleId: number | null) {
  entity.vehicle_id = vehicleId
  entity.name = vehicleId ? vehicleName(vehicleId) : ''
  if (vehicleId) {
    try {
      await fillEntityFromVehicle(props.data, entity, vehicleId)
    } catch (e: any) {
      ElMessage.error(e.message)
    }
  }
}

function addRow(role: string) {
  props.data.entities.push({
    id: null,
    key: newEntityKey(),
    role,
    vehicle_id: null,
    name: '',
    sort_order: entitiesByRole(props.data, role).length,
  })
}

function removeRow(ent: any) {
  removeEntity(props.data, ent.key)
}
</script>

<template>
  <div class="table-scroll">
    <table class="grid-table" style="width: 100%">
      <thead>
        <tr>
          <th style="width: 160px; text-align: left">类别</th>
          <th style="text-align: left">内容描述</th>
          <th style="width: 220px; text-align: left">输入来源</th>
        </tr>
      </thead>
      <tbody>
        <tr>
          <td class="sticky-col" style="left: 0; width: 160px">{{ styleLabel }}</td>
          <td style="white-space: normal">
            <span v-if="context.driving_style" class="tag tag-blue" style="white-space: pre-wrap">{{ context.driving_style }}</span>
            <span v-else class="muted">未填写</span>
          </td>
          <td class="muted">{{ styleSource }}</td>
        </tr>
        <tr>
          <td class="sticky-col" style="left: 0">{{ positionLabel }}</td>
          <td>
            <div class="inline-row">
              <el-select v-model="definition.market_position" clearable placeholder="选择 L / A / C / U" style="width: 180px" size="small">
                <el-option v-for="m in data.options.market_positions" :key="m.code" :label="`${m.code} · ${m.label}`" :value="m.code" />
              </el-select>
              <span
                v-if="definition.market_position"
                class="badge"
                :class="`badge-${definition.market_position}`"
              >{{ definition.market_position }} · {{ positionMeta[definition.market_position]?.label }}</span>
            </div>
          </td>
          <td class="muted">本页填写（落 target.definition）</td>
        </tr>

        <!-- 基础车：多选 -->
        <tr>
          <td class="sticky-col" style="left: 0">基础车</td>
          <td>
            <el-select
              :model-value="basicIds"
              multiple
              filterable
              collapse-tags
              collapse-tags-tooltip
              placeholder="可多选，选车后自动带入整车参数与目标数据"
              style="width: 100%; max-width: 620px"
              size="small"
              @change="(v: any) => onMultiChange('basic', v)"
            >
              <el-option v-for="v in vehicles" :key="v.id" :label="v.full_name" :value="v.id" />
            </el-select>
          </td>
          <td class="muted">车辆库（多选）· 带入「{{ selfLabel }}」整车参数与实测值</td>
        </tr>

        <template v-if="!isPlatform">
          <tr>
            <td class="sticky-col" style="left: 0">核心竞品车</td>
            <td>
              <el-select
                :model-value="coreId"
                filterable
                clearable
                placeholder="限一台"
                style="width: 100%; max-width: 620px"
                size="small"
                @change="(v: any) => onSingleChange('core_competitor', v)"
              >
                <el-option v-for="v in vehicles" :key="v.id" :label="v.full_name" :value="v.id" />
              </el-select>
            </td>
            <td class="muted">车辆库（限一台）· 目标竞争力/LACU 的比较基准</td>
          </tr>
          <tr>
            <td class="sticky-col" style="left: 0">市场竞品车</td>
            <td>
              <el-select
                :model-value="marketId"
                filterable
                clearable
                placeholder="限一台"
                style="width: 100%; max-width: 620px"
                size="small"
                @change="(v: any) => onSingleChange('market_competitor', v)"
              >
                <el-option v-for="v in vehicles" :key="v.id" :label="v.full_name" :value="v.id" />
              </el-select>
            </td>
            <td class="muted">车辆库（限一台）</td>
          </tr>
        </template>

        <!-- 平台模式：其他基础车多选 + 核心/市场/其他竞品可多台增删 -->
        <template v-else>
          <tr>
            <td class="sticky-col" style="left: 0">其他基础车</td>
            <td>
              <el-select
                :model-value="otherBasicIds"
                multiple
                filterable
                collapse-tags
                collapse-tags-tooltip
                placeholder="可多选"
                style="width: 100%; max-width: 620px"
                size="small"
                @change="(v: any) => onMultiChange('other_basic', v)"
              >
                <el-option v-for="v in vehicles" :key="v.id" :label="v.full_name" :value="v.id" />
              </el-select>
            </td>
            <td class="muted">车辆库（多选）</td>
          </tr>
          <tr>
            <td class="sticky-col" style="left: 0">核心竞品车</td>
            <td>
              <div v-for="ent in coreList" :key="ent.key" class="inline-row" style="margin-bottom: 6px">
                <el-select
                  :model-value="ent.vehicle_id"
                  filterable
                  clearable
                  placeholder="选择核心竞品车"
                  style="width: 520px"
                  size="small"
                  @change="(v: any) => onRowSelect(ent, v)"
                >
                  <el-option v-for="v in vehicles" :key="v.id" :label="v.full_name" :value="v.id" />
                </el-select>
                <el-button link type="danger" size="small" @click="removeRow(ent)">删除</el-button>
              </div>
              <el-button link type="primary" size="small" @click="addRow('core_competitor')">+ 添加核心竞品车</el-button>
            </td>
            <td class="muted">车辆库（可多台）· 目标竞争力/LACU 的比较基准</td>
          </tr>
          <tr>
            <td class="sticky-col" style="left: 0">市场竞品车</td>
            <td>
              <div v-for="ent in marketList" :key="ent.key" class="inline-row" style="margin-bottom: 6px">
                <el-select
                  :model-value="ent.vehicle_id"
                  filterable
                  clearable
                  placeholder="选择市场竞品车"
                  style="width: 520px"
                  size="small"
                  @change="(v: any) => onRowSelect(ent, v)"
                >
                  <el-option v-for="v in vehicles" :key="v.id" :label="v.full_name" :value="v.id" />
                </el-select>
                <el-button link type="danger" size="small" @click="removeRow(ent)">删除</el-button>
              </div>
              <el-button link type="primary" size="small" @click="addRow('market_competitor')">+ 添加市场竞品车</el-button>
            </td>
            <td class="muted">车辆库（可多台）</td>
          </tr>
        </template>

        <tr>
          <td class="sticky-col" style="left: 0">其他竞品车</td>
          <td>
            <div v-for="ent in others" :key="ent.key" class="inline-row" style="margin-bottom: 6px">
              <el-select
                :model-value="ent.vehicle_id"
                filterable
                clearable
                placeholder="选择竞品车"
                style="width: 520px"
                size="small"
                @change="(v: any) => onRowSelect(ent, v)"
              >
                <el-option v-for="v in vehicles" :key="v.id" :label="v.full_name" :value="v.id" />
              </el-select>
              <el-button link type="danger" size="small" @click="removeRow(ent)">删除</el-button>
            </div>
            <el-button link type="primary" size="small" @click="addRow('other_competitor')">+ 添加其他竞品车</el-button>
          </td>
          <td class="muted">车辆库（多台，每行一台）</td>
        </tr>
      </tbody>
    </table>
  </div>
  <div class="form-hint" style="margin-top: 8px">
    列即数据：基础车/竞品车只是 target_entity 里的行，增删列不需要改表结构；选车后其指标写入 matrix_cell 对应列。
  </div>
</template>
