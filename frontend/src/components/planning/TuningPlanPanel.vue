<script setup lang="ts">
import { ElMessage } from 'element-plus'
import TuningResultCell from './TuningResultCell.vue'
import { fmtNum } from '@/utils/rules'

const props = defineProps<{
  subProjects: any[]
  project: any
  constants: any
}>()

function rowsOf(kind: string) {
  const out: { sp: any; plan: any }[] = []
  for (const sp of props.subProjects) {
    for (const plan of sp.tuning_plans || []) {
      if (plan.kind === kind) out.push({ sp, plan })
    }
  }
  return out
}

function addRow(kind: string) {
  if (!props.subProjects.length) {
    ElMessage.warning('请先添加子项目')
    return
  }
  const sp = props.subProjects[0]
  sp.tuning_plans.push({
    record_key: null,
    kind,
    damper_type: null,
    supplier: null,
    spring_type: null,
    spring_supplier: null,
    stabilizer_type: null,
    stabilizer_supplier: null,
    tire_front_model: null,
    tire_front_supplier: null,
    tire_rear_model: null,
    tire_rear_supplier: null,
    steering_model: null,
    steering_hw_supplier: null,
    steering_sw_supplier: null,
    result: {
      mode: null,
      borrow_project_code: null,
      borrow_sub_project_id: null,
      same_as_sub_project_id: null,
      other_note: null,
      attachments: [],
    },
    logic: '',
  })
}

function removeRow(row: { sp: any; plan: any }) {
  const idx = row.sp.tuning_plans.indexOf(row.plan)
  if (idx >= 0) row.sp.tuning_plans.splice(idx, 1)
}

function changeProject(row: { sp: any; plan: any }, ev: Event) {
  const val = Number((ev.target as HTMLSelectElement).value)
  if (!val || val === row.sp.id) return
  const target = props.subProjects.find((s) => s.id === val)
  if (!target) return
  const idx = row.sp.tuning_plans.indexOf(row.plan)
  if (idx >= 0) row.sp.tuning_plans.splice(idx, 1)
  target.tuning_plans.push(row.plan)
}

function isTireInvalid(model: string | null | undefined) {
  if (!model) return false
  return !/^\d{3}\/\d{2}\s?R\d{2}(\.\d)?$/i.test(model.trim())
}

function setVal(plan: any, key: string, ev: Event) {
  const raw = (ev.target as HTMLInputElement | HTMLSelectElement).value
  plan[key] = raw === '' ? null : raw
}
</script>

<template>
  <div v-for="kind in constants.tuning_kinds" :key="kind.code" class="sub-card">
    <div class="sub-card-head">
      <span>{{ kind.label }}</span>
      <span class="muted small">（{{ rowsOf(kind.code).length }} 行）</span>
      <span style="flex: 1"></span>
      <el-button type="primary" link size="small" @click="addRow(kind.code)">+ 添加行</el-button>
    </div>
    <div class="table-scroll" style="border: none; border-radius: 0">
      <table class="grid-table">
        <thead>
          <!-- 减振器 -->
          <tr v-if="kind.code === 'damper'">
            <th class="sticky-col" style="min-width: 130px">项目</th>
            <th>设计前轴荷(kg)</th>
            <th>设计后轴荷(kg)</th>
            <th>半载质心高(mm)</th>
            <th>类型</th>
            <th>供应商</th>
            <th>策划结果</th>
            <th style="min-width: 180px">策划逻辑</th>
            <th>操作</th>
          </tr>
          <!-- 弹簧 & 稳定杆 -->
          <tr v-else-if="kind.code === 'spring_stabilizer'">
            <th class="sticky-col" style="min-width: 130px">项目</th>
            <th>所属平台</th>
            <th>设计前轴荷(kg)</th>
            <th>设计后轴荷(kg)</th>
            <th>半载质心高(mm)</th>
            <th>弹簧类型</th>
            <th>弹簧供应商</th>
            <th>弹簧策划结果</th>
            <th>稳定杆类型</th>
            <th>稳定杆供应商</th>
            <th>稳定杆策划结果</th>
            <th style="min-width: 160px">策划逻辑</th>
            <th>操作</th>
          </tr>
          <!-- 轮胎 -->
          <tr v-else-if="kind.code === 'tire'">
            <th class="sticky-col" style="min-width: 130px">项目</th>
            <th>所属平台</th>
            <th>设计前轴荷(kg)</th>
            <th>设计后轴荷(kg)</th>
            <th>半载质心高(mm)</th>
            <th>前轮胎型号</th>
            <th>前轮胎供应商</th>
            <th>后轮胎型号</th>
            <th>后轮胎供应商</th>
            <th>策划结果</th>
            <th style="min-width: 160px">策划逻辑</th>
            <th>操作</th>
          </tr>
          <!-- 转向 -->
          <tr v-else>
            <th class="sticky-col" style="min-width: 130px">项目</th>
            <th>所属平台</th>
            <th>设计前轴荷(kg)</th>
            <th>设计后轴荷(kg)</th>
            <th>半载质心高(mm)</th>
            <th>型号</th>
            <th>硬件供应商</th>
            <th>软件供应商</th>
            <th>策划结果</th>
            <th style="min-width: 160px">策划逻辑</th>
            <th>操作</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="row in rowsOf(kind.code)" :key="row.plan.record_key || row.plan">
            <td class="sticky-col">
              <select class="cell-select" :value="row.sp.id ?? ''" @change="changeProject(row, $event)">
                <option v-for="s in subProjects" :key="s.id" :value="s.id">{{ s.name }}</option>
              </select>
            </td>

            <!-- 减振器 -->
            <template v-if="kind.code === 'damper'">
              <td><span class="cell-text readonly">{{ fmtNum(row.sp.vehicle_param.front_axle_load) || '—' }}</span></td>
              <td><span class="cell-text readonly">{{ fmtNum(row.sp.vehicle_param.rear_axle_load) || '—' }}</span></td>
              <td><span class="cell-text readonly">{{ fmtNum(row.sp.vehicle_param.cg_height) || '—' }}</span></td>
              <td>
                <select class="cell-select" :value="row.plan.damper_type ?? ''" @change="setVal(row.plan, 'damper_type', $event)">
                  <option value="">—</option>
                  <option v-for="o in constants.damper_types" :key="o" :value="o">{{ o }}</option>
                </select>
              </td>
              <td><input class="cell-input" :value="row.plan.supplier ?? ''" @change="setVal(row.plan, 'supplier', $event)" /></td>
              <td>
                <TuningResultCell :result="row.plan.result" :sub-projects="subProjects" :self-sub-project-id="row.sp.id" :project-code="project.code || ''" />
              </td>
              <td><input class="cell-input" :value="row.plan.logic ?? ''" placeholder="策划逻辑" @change="setVal(row.plan, 'logic', $event)" /></td>
            </template>

            <!-- 弹簧 & 稳定杆 -->
            <template v-else-if="kind.code === 'spring_stabilizer'">
              <td><span class="cell-text readonly">{{ row.sp.platform_name || '—' }}</span></td>
              <td><span class="cell-text readonly">{{ fmtNum(row.sp.vehicle_param.front_axle_load) || '—' }}</span></td>
              <td><span class="cell-text readonly">{{ fmtNum(row.sp.vehicle_param.rear_axle_load) || '—' }}</span></td>
              <td><span class="cell-text readonly">{{ fmtNum(row.sp.vehicle_param.cg_height) || '—' }}</span></td>
              <td>
                <select class="cell-select" :value="row.plan.spring_type ?? ''" @change="setVal(row.plan, 'spring_type', $event)">
                  <option value="">—</option>
                  <option v-for="o in constants.spring_types" :key="o" :value="o">{{ o }}</option>
                </select>
              </td>
              <td><input class="cell-input" style="width: 90px" :value="row.plan.spring_supplier ?? ''" @change="setVal(row.plan, 'spring_supplier', $event)" /></td>
              <td>
                <TuningResultCell :result="row.plan.result" :sub-projects="subProjects" :self-sub-project-id="row.sp.id" :project-code="project.code || ''" />
              </td>
              <td>
                <select class="cell-select" :value="row.plan.stabilizer_type ?? ''" @change="setVal(row.plan, 'stabilizer_type', $event)">
                  <option value="">—</option>
                  <option v-for="o in constants.stabilizer_types" :key="o" :value="o">{{ o }}</option>
                </select>
              </td>
              <td><input class="cell-input" style="width: 90px" :value="row.plan.stabilizer_supplier ?? ''" @change="setVal(row.plan, 'stabilizer_supplier', $event)" /></td>
              <td>
                <TuningResultCell :result="row.plan.result" :sub-projects="subProjects" :self-sub-project-id="row.sp.id" :project-code="project.code || ''" />
              </td>
              <td><input class="cell-input" :value="row.plan.logic ?? ''" placeholder="策划逻辑" @change="setVal(row.plan, 'logic', $event)" /></td>
            </template>

            <!-- 轮胎 -->
            <template v-else-if="kind.code === 'tire'">
              <td><span class="cell-text readonly">{{ row.sp.platform_name || '—' }}</span></td>
              <td><span class="cell-text readonly">{{ fmtNum(row.sp.vehicle_param.front_axle_load) || '—' }}</span></td>
              <td><span class="cell-text readonly">{{ fmtNum(row.sp.vehicle_param.rear_axle_load) || '—' }}</span></td>
              <td><span class="cell-text readonly">{{ fmtNum(row.sp.vehicle_param.cg_height) || '—' }}</span></td>
              <td>
                <input
                  class="cell-input"
                  :class="{ invalid: isTireInvalid(row.plan.tire_front_model) }"
                  style="width: 105px"
                  :value="row.plan.tire_front_model ?? ''"
                  placeholder="245/45 R19"
                  @change="setVal(row.plan, 'tire_front_model', $event)"
                />
              </td>
              <td><input class="cell-input" style="width: 90px" :value="row.plan.tire_front_supplier ?? ''" @change="setVal(row.plan, 'tire_front_supplier', $event)" /></td>
              <td>
                <input
                  class="cell-input"
                  :class="{ invalid: isTireInvalid(row.plan.tire_rear_model) }"
                  style="width: 105px"
                  :value="row.plan.tire_rear_model ?? ''"
                  placeholder="275/40 R19"
                  @change="setVal(row.plan, 'tire_rear_model', $event)"
                />
              </td>
              <td><input class="cell-input" style="width: 90px" :value="row.plan.tire_rear_supplier ?? ''" @change="setVal(row.plan, 'tire_rear_supplier', $event)" /></td>
              <td>
                <TuningResultCell :result="row.plan.result" :sub-projects="subProjects" :self-sub-project-id="row.sp.id" :project-code="project.code || ''" />
              </td>
              <td><input class="cell-input" :value="row.plan.logic ?? ''" placeholder="策划逻辑" @change="setVal(row.plan, 'logic', $event)" /></td>
            </template>

            <!-- 转向 -->
            <template v-else>
              <td><span class="cell-text readonly">{{ row.sp.platform_name || '—' }}</span></td>
              <td><span class="cell-text readonly">{{ fmtNum(row.sp.vehicle_param.front_axle_load) || '—' }}</span></td>
              <td><span class="cell-text readonly">{{ fmtNum(row.sp.vehicle_param.rear_axle_load) || '—' }}</span></td>
              <td><span class="cell-text readonly">{{ fmtNum(row.sp.vehicle_param.cg_height) || '—' }}</span></td>
              <td><input class="cell-input" style="width: 90px" :value="row.plan.steering_model ?? ''" @change="setVal(row.plan, 'steering_model', $event)" /></td>
              <td><input class="cell-input" style="width: 90px" :value="row.plan.steering_hw_supplier ?? ''" @change="setVal(row.plan, 'steering_hw_supplier', $event)" /></td>
              <td><input class="cell-input" style="width: 90px" :value="row.plan.steering_sw_supplier ?? ''" @change="setVal(row.plan, 'steering_sw_supplier', $event)" /></td>
              <td>
                <TuningResultCell :result="row.plan.result" :sub-projects="subProjects" :self-sub-project-id="row.sp.id" :project-code="project.code || ''" />
              </td>
              <td><input class="cell-input" :value="row.plan.logic ?? ''" placeholder="策划逻辑" @change="setVal(row.plan, 'logic', $event)" /></td>
            </template>

            <td style="text-align: center">
              <el-button link type="danger" size="small" @click="removeRow(row)">删除</el-button>
            </td>
          </tr>
          <tr v-if="!rowsOf(kind.code).length">
            <td :colspan="13" class="muted" style="text-align: center; padding: 16px">暂无数据，点击右上角「添加行」</td>
          </tr>
        </tbody>
      </table>
    </div>
  </div>
</template>
