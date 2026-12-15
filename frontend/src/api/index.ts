import http from './http'

// ---------------- 平台结构 ----------------
export const listPlatforms = () => http.get<any, any>('/platforms')
export const syncPlatforms = () => http.post<any, any>('/platforms/sync')
export const getPlatformStructure = (id: number) => http.get<any, any>(`/platforms/${id}/structure`)
export const getPlatformOptions = (id: number) => http.get<any, any>(`/platforms/${id}/options`)
export const getPlatformBasic = (id: number) => http.get<any, any>(`/platforms/${id}/basic`)
export const savePlatformBasic = (id: number, payload: any) => http.put<any, any>(`/platforms/${id}/basic`, payload)
export const upgradePlatformBasic = (id: number, payload: any) =>
  http.post<any, any>(`/platforms/${id}/basic/upgrade`, payload)
export const getPlatformTarget = (id: number) => http.get<any, any>(`/platforms/${id}/target`)
export const savePlatformTarget = (id: number, payload: any) => http.put<any, any>(`/platforms/${id}/target`, payload)
export const getSystemTarget = (id: number) => http.get<any, any>(`/platforms/${id}/system-target`)
export const saveSystemTarget = (id: number, payload: any) => http.put<any, any>(`/platforms/${id}/system-target`, payload)

// ---------------- 项目 / 开发策划 ----------------
export const listProjects = () => http.get<any, any>('/projects')
export const createProject = (payload: any) => http.post<any, any>('/projects', payload)
export const getPlanning = (projectId: number) => http.get<any, any>(`/projects/${projectId}/planning`)
export const savePlanning = (projectId: number, payload: any) =>
  http.put<any, any>(`/projects/${projectId}/planning`, payload)
export const deleteProject = (projectId: number) => http.delete<any, any>(`/projects/${projectId}`)

// ---------------- 目标定义 ----------------
export const getTargetDefinition = (subProjectId: number) =>
  http.get<any, any>(`/sub-projects/${subProjectId}/target-definition`)
export const saveTargetDefinition = (subProjectId: number, payload: any) =>
  http.put<any, any>(`/sub-projects/${subProjectId}/target-definition`, payload)
export const bdsFill = (subProjectId: number, dataset: string, score: string) =>
  http.post<any, any>(`/sub-projects/${subProjectId}/target-definition/bds-fill`, { dataset, score })

// ---------------- 车辆库 ----------------
export const listVehicles = (q?: string) => http.get<any, any>('/vehicles', { params: q ? { q } : {} })
export const getVehicleValues = (vehicleId: number) => http.get<any, any>(`/vehicles/${vehicleId}/values`)

export const getMeta = () => http.get<any, any>('/meta')

// ---------------- 版本管控（升版 / 历史版本 / 恢复） ----------------
export const listVersions = (ownerType: string, ownerId: number, scope: string) =>
  http.get<any, any>('/versions', { params: { owner_type: ownerType, owner_id: ownerId, scope } })
export const createVersion = (payload: {
  owner_type: string
  owner_id: number
  scope: string
  reason?: string | null
  inherit_prev?: boolean
}) => http.post<any, any>('/versions', payload)
export const getVersion = (versionId: number) => http.get<any, any>(`/versions/${versionId}`)
export const previewVersion = (versionId: number) => http.get<any, any>(`/versions/${versionId}/preview`)
export const previewLatestVersion = (ownerType: string, ownerId: number, scope: string) =>
  http.get<any, any>('/versions/latest-preview', { params: { owner_type: ownerType, owner_id: ownerId, scope } })
export const restoreVersion = (versionId: number) => http.post<any, any>(`/versions/${versionId}/restore`)
export const updateActiveReason = (payload: { owner_type: string; owner_id: number; scope: string; reason: string }) =>
  http.put<any, any>('/versions/reason', payload)
