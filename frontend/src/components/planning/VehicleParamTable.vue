<script setup lang="ts">
const props = defineProps<{
  subProjects: any[]
  constants: any
  platforms: any[]
  platformOptions: Record<string, any>
}>()

interface Col {
  key: string
  label: string
  type?: 'number' | 'text' | 'select' | 'readonly' | 'platform' | 'front' | 'rear'
  options?: string[]
  cond?: 'rear' | 'frontHyd' | 'rearHyd'
}

const groups: { name: string; cols: Col[] }[] = [
  {
    name: '尺寸',
    cols: [
      { key: 'wheelbase', label: '轴距(mm)', type: 'number' },
      { key: 'track_width', label: '轮距(mm)', type: 'number' },
      { key: 'cg_height', label: '质心高(mm)', type: 'number' },
      { key: 'cg_y', label: '质心Y坐标(mm)', type: 'number' },
    ],
  },
  {
    name: '载荷',
    cols: [
      { key: 'front_axle_load', label: '前轴荷-半载(kg)', type: 'number' },
      { key: 'rear_axle_load', label: '后轴荷-半载(kg)', type: 'number' },
      { key: 'design_mass', label: '设计质量-半载(kg)', type: 'number' },
      { key: 'front_axle_ratio', label: '前轴荷占比(%)', type: 'readonly' },
    ],
  },
  {
    name: '惯量',
    cols: [
      { key: 'iyy', label: '转动惯量 Iyy(kg·mm²)', type: 'number' },
      { key: 'izz', label: '转动惯量 Izz(kg·mm²)', type: 'number' },
    ],
  },
  {
    name: '动力学指数',
    cols: [
      { key: 'ydi', label: '横摆动态指数 YDI', type: 'number' },
      { key: 'pdi', label: '俯仰动态指数 PDI', type: 'number' },
    ],
  },
  {
    name: '悬架',
    cols: [
      { key: '__platform', label: '平台', type: 'platform' },
      { key: '__front', label: '前悬', type: 'front' },
      { key: '__rear', label: '后悬', type: 'rear' },
    ],
  },
  {
    name: '转向',
    cols: [
      { key: 'steering_supplier', label: '转向系统供应商', type: 'text' },
      { key: 'steering_type', label: '转向类型', type: 'select' },
      { key: 'rear_steering_supplier', label: '后轮转向供应商', type: 'text', cond: 'rear' },
      { key: 'rear_steering_type', label: '后轮转向类型', type: 'select' },
      { key: 'rear_steering_max_angle', label: '后轮转向最大角度(°)', type: 'number', cond: 'rear' },
    ],
  },
  {
    name: '动力总成',
    cols: [
      { key: 'energy_type', label: '能源类型', type: 'select' },
      { key: 'drive_type', label: '驱动方式', type: 'select' },
      { key: 'accel_0_100', label: '百公里加速(s)', type: 'number' },
      { key: 'ev_range', label: '纯电续航(km)', type: 'number' },
    ],
  },
  {
    name: '悬置',
    cols: [
      { key: 'front_mount_layout', label: '悬置布置-前', type: 'select' },
      { key: 'front_mount_type', label: '悬置类型-前', type: 'select' },
      { key: 'front_hydraulic_mount_position', label: '液压悬置位置-前', type: 'text', cond: 'frontHyd' },
      { key: 'rear_mount_layout', label: '悬置布置-后', type: 'select' },
      { key: 'rear_mount_type', label: '悬置类型-后', type: 'select' },
      { key: 'rear_hydraulic_mount_position', label: '液压悬置位置-后', type: 'text', cond: 'rearHyd' },
    ],
  },
]

function optionsForCol(col: Col): string[] {
  switch (col.key) {
    case 'steering_type':
      return props.constants.steering_types
    case 'rear_steering_type':
      return props.constants.rear_steering_types
    case 'energy_type':
      return props.constants.energy_types
    case 'drive_type':
      return props.constants.drive_types
    case 'front_mount_layout':
    case 'rear_mount_layout':
      return props.constants.mount_layouts
    case 'front_mount_type':
    case 'rear_mount_type':
      return props.constants.mount_types
    default:
      return []
  }
}

function platformOpts(sp: any) {
  return sp.platform_id ? props.platformOptions[String(sp.platform_id)] || {} : {}
}

function disabled(col: Col, sp: any): boolean {
  const vp = sp.vehicle_param
  if (col.cond === 'rear') return vp.rear_steering_type !== '填写'
  if (col.cond === 'frontHyd') return vp.front_mount_type !== '液压'
  if (col.cond === 'rearHyd') return vp.rear_mount_type !== '液压'
  return false
}

function onNumber(col: Col, sp: any, ev: Event) {
  const raw = (ev.target as HTMLInputElement).value.trim()
  const vp = sp.vehicle_param
  if (raw === '') {
    vp[col.key] = null
  } else {
    const n = Number(raw)
    if (!Number.isFinite(n)) return
    vp[col.key] = n
  }
  if (col.key === 'front_axle_load' || col.key === 'rear_axle_load') {
    const f = Number(vp.front_axle_load)
    const r = Number(vp.rear_axle_load)
    if (vp.front_axle_load !== null && vp.rear_axle_load !== null && f + r > 0) {
      vp.front_axle_ratio = Math.round((f / (f + r)) * 10000) / 100
    }
  }
}

function onText(col: Col, sp: any, ev: Event) {
  const raw = (ev.target as HTMLInputElement).value
  sp.vehicle_param[col.key] = raw === '' ? null : raw
}

function onSelect(col: Col, sp: any, ev: Event) {
  const raw = (ev.target as HTMLSelectElement).value
  sp.vehicle_param[col.key] = raw === '' ? null : raw
  if (col.key === 'rear_steering_type' && raw !== '填写') {
    sp.vehicle_param.rear_steering_supplier = null
    sp.vehicle_param.rear_steering_max_angle = null
  }
}

function onPlatform(sp: any, ev: Event) {
  const raw = (ev.target as HTMLSelectElement).value
  sp.platform_id = raw === '' ? null : Number(raw)
  sp.front_suspension = null
  sp.rear_suspension = null
}

function onSuspension(sp: any, field: 'front_suspension' | 'rear_suspension', ev: Event) {
  const raw = (ev.target as HTMLSelectElement).value
  sp[field] = raw === '' ? null : raw
}
</script>

<template>
  <div class="table-scroll" style="max-height: 560px">
    <table class="grid-table">
      <thead>
        <tr>
          <th rowspan="2" class="sticky-col" style="min-width: 130px; left: 0">项目</th>
          <th v-for="g in groups" :key="g.name" :colspan="g.cols.length" class="group-th">{{ g.name }}</th>
        </tr>
        <tr>
          <th v-for="col in groups.flatMap((g) => g.cols)" :key="col.key">{{ col.label }}</th>
        </tr>
      </thead>
      <tbody>
        <tr v-for="sp in subProjects" :key="sp.id ?? sp.name">
          <td class="sticky-col" style="min-width: 130px; left: 0">{{ sp.name || '未命名' }}</td>
          <template v-for="col in groups.flatMap((g) => g.cols)" :key="col.key">
            <!-- 平台 -->
            <td v-if="col.type === 'platform'">
              <select class="cell-select" :value="sp.platform_id ?? ''" @change="onPlatform(sp, $event)">
                <option value="">未选择</option>
                <option v-for="p in platforms" :key="p.id" :value="p.id">{{ p.name }}</option>
              </select>
            </td>
            <!-- 前悬 / 后悬 -->
            <td v-else-if="col.type === 'front' || col.type === 'rear'">
              <select
                class="cell-select"
                :value="(col.type === 'front' ? sp.front_suspension : sp.rear_suspension) ?? ''"
                @change="onSuspension(sp, col.type === 'front' ? 'front_suspension' : 'rear_suspension', $event)"
              >
                <option value="">未选择</option>
                <option v-for="o in (col.type === 'front' ? platformOpts(sp).front_suspensions : platformOpts(sp).rear_suspensions) || []" :key="o" :value="o">{{ o }}</option>
                <option
                  v-if="(col.type === 'front' ? sp.front_suspension : sp.rear_suspension) && !((col.type === 'front' ? platformOpts(sp).front_suspensions : platformOpts(sp).rear_suspensions) || []).includes(col.type === 'front' ? sp.front_suspension : sp.rear_suspension)"
                  :value="col.type === 'front' ? sp.front_suspension : sp.rear_suspension"
                >
                  {{ col.type === 'front' ? sp.front_suspension : sp.rear_suspension }}
                </option>
              </select>
            </td>
            <!-- 只读（前轴荷占比） -->
            <td v-else-if="col.type === 'readonly'">
              <span class="cell-text readonly">{{ sp.vehicle_param[col.key] ?? '—' }}</span>
            </td>
            <!-- 数字 -->
            <td v-else-if="col.type === 'number'">
              <input
                class="cell-input num"
                style="width: 76px"
                :disabled="disabled(col, sp)"
                :value="sp.vehicle_param[col.key] ?? ''"
                :placeholder="disabled(col, sp) ? '—' : ''"
                @change="onNumber(col, sp, $event)"
              />
            </td>
            <!-- 下拉 -->
            <td v-else-if="col.type === 'select'">
              <select class="cell-select" style="min-width: 88px" :value="sp.vehicle_param[col.key] ?? ''" @change="onSelect(col, sp, $event)">
                <option value="">—</option>
                <option v-for="o in optionsForCol(col)" :key="o" :value="o">{{ o }}</option>
              </select>
            </td>
            <!-- 文本 -->
            <td v-else>
              <input
                class="cell-input"
                style="min-width: 96px"
                :disabled="disabled(col, sp)"
                :value="sp.vehicle_param[col.key] ?? ''"
                :placeholder="disabled(col, sp) ? '—' : ''"
                @change="onText(col, sp, $event)"
              />
            </td>
          </template>
        </tr>
        <tr v-if="!subProjects.length">
          <td :colspan="groups.reduce((n, g) => n + g.cols.length, 0) + 1" class="muted" style="text-align: center; padding: 22px">
            请先在上方「子项目」中添加子项目
          </td>
        </tr>
      </tbody>
    </table>
  </div>
  <div class="form-hint" style="margin-top: 8px">
    联动：前/后轴荷变化自动重算前轴荷占比；后轮转向类型选「无」时禁用供应商与角度；悬置类型非「液压」时禁用液压悬置位置；前/后悬选项来自所选平台的结构接口。
  </div>
</template>
