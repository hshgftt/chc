import * as api from '@/api'

export const ROLE_LABEL: Record<string, string> = {
  self: '本项目',
  basic: '基础车',
  other_basic: '其他基础车',
  core_competitor: '核心竞品',
  market_competitor: '市场竞品',
  other_competitor: '其他竞品',
}

export function newEntityKey() {
  return 'tmp-' + Math.random().toString(36).slice(2, 10)
}

export function getDataset(data: any, code: string) {
  return data?.datasets?.find((d: any) => d.code === code) || null
}

export function selfEntity(data: any) {
  return (data?.entities || []).find((e: any) => e.role === 'self')
}

export function entitiesByRole(data: any, role: string) {
  return (data?.entities || []).filter((e: any) => e.role === role)
}

/** 取单元格（不存在则创建，保证响应式） */
export function ensureCell(ds: any, metricKey: string, entityKey: string) {
  if (!ds.cells) ds.cells = {}
  if (!ds.cells[metricKey]) ds.cells[metricKey] = {}
  if (!ds.cells[metricKey][entityKey]) ds.cells[metricKey][entityKey] = { raw_value: '', format: null }
  return ds.cells[metricKey][entityKey]
}

export function peekCell(ds: any, metricKey: string, entityKey: string): { raw_value: string; format: string | null } {
  return ds?.cells?.[metricKey]?.[entityKey] || { raw_value: '', format: null }
}

export function removeEntity(data: any, key: string) {
  const idx = (data.entities || []).findIndex((e: any) => e.key === key)
  if (idx >= 0) data.entities.splice(idx, 1)
  for (const ds of data.datasets || []) {
    if (!ds.cells) continue
    for (const mk of Object.keys(ds.cells)) {
      if (ds.cells[mk] && key in ds.cells[mk]) delete ds.cells[mk][key]
    }
  }
}

/** 选车后把车辆库指标带入该实体列（覆盖已有值） */
export async function fillEntityFromVehicle(data: any, entity: any, vehicleId: string) {
  const res = await api.getVehicleValues(vehicleId)
  const vehicle = data.vehicles.find((v: any) => v.id === vehicleId)
  if (vehicle) entity.name = vehicle.full_name
  for (const [dsCode, metricMap] of Object.entries(res.datasets || {})) {
    const ds = getDataset(data, dsCode)
    if (!ds) continue
    const validKeys = new Set(ds.metrics.map((m: any) => m.metric_key))
    for (const [mk, val] of Object.entries(metricMap as Record<string, string>)) {
      if (!validKeys.has(mk)) continue
      if (val === '' || val === null || val === undefined) continue
      const cell = ensureCell(ds, mk, entity.key)
      cell.raw_value = val
      cell.format = null
    }
  }
}
