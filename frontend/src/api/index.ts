import http from './http'

const revParam = (revisionId?: string | null) => (revisionId ? { params: { revision_id: revisionId } } : {})

// ---------------- 平台结构 ----------------
export const listPlatforms = () => http.get<any, any>('/platforms')
export const syncPlatforms = () => http.post<any, any>('/platforms/sync')
export const getPlatformStructure = (id: string) => http.get<any, any>(`/platforms/${id}/structure`)
export const getPlatformOptions = (id: string) => http.get<any, any>(`/platforms/${id}/options`)

// ---------------- 平台开发：基本信息 / 平台目标 / 系统目标 ----------------
export const getPlatformBasic = (id: string, revisionId?: string | null) =>
  http.get<any, any>(`/platforms/${id}/basic`, revParam(revisionId))
/** 保存并提交审批（写草稿 + submit，V2 起 reason 必填） */
export const savePlatformBasic = (id: string, payload: any) =>
  http.put<any, any>(`/platforms/${id}/basic`, payload)
/** 仅保存草稿（不提交审批） */
export const savePlatformBasicDraft = (id: string, payload: any, revisionId?: string | null) =>
  http.put<any, any>(`/platforms/${id}/basic/draft`, payload, revParam(revisionId))

export const getPlatformTarget = (id: string, revisionId?: string | null) =>
  http.get<any, any>(`/platforms/${id}/target`, revParam(revisionId))
export const savePlatformTarget = (id: string, payload: any, revisionId?: string | null) =>
  http.put<any, any>(`/platforms/${id}/target`, payload, revParam(revisionId))

export const getSystemTarget = (id: string, revisionId?: string | null) =>
  http.get<any, any>(`/platforms/${id}/system-target`, revParam(revisionId))
export const saveSystemTarget = (id: string, payload: any, revisionId?: string | null) =>
  http.put<any, any>(`/platforms/${id}/system-target`, payload, revParam(revisionId))

// ---------------- 项目 / 开发策划 ----------------
export const listProjects = () => http.get<any, any>('/projects')
export const createProject = (payload: any) => http.post<any, any>('/projects', payload)
export const getPlanning = (projectId: string, revisionId?: string | null) =>
  http.get<any, any>(`/projects/${projectId}/planning`, revParam(revisionId))
export const savePlanning = (projectId: string, payload: any) =>
  http.put<any, any>(`/projects/${projectId}/planning`, payload)
export const deleteProject = (projectId: string) => http.delete<any, any>(`/projects/${projectId}`)

// ---------------- 目标定义 ----------------
export const getTargetDefinition = (subProjectId: string, revisionId?: string | null) =>
  http.get<any, any>(`/sub-projects/${subProjectId}/target-definition`, revParam(revisionId))
export const saveTargetDefinition = (subProjectId: string, payload: any) =>
  http.put<any, any>(`/sub-projects/${subProjectId}/target-definition`, payload)
export const bdsFill = (subProjectId: string, dataset: string, score: string, revisionId?: string | null) =>
  http.post<any, any>(
    `/sub-projects/${subProjectId}/target-definition/bds-fill`,
    { dataset, score },
    revParam(revisionId),
  )

// ---------------- 车辆库 ----------------
export const listVehicles = (q?: string) => http.get<any, any>('/vehicles', { params: q ? { q } : {} })
export const getVehicleValues = (vehicleId: string) => http.get<any, any>(`/vehicles/${vehicleId}/values`)

export const getMeta = () => http.get<any, any>('/meta')

// ---------------- 通用页面装配（配方引擎 + 单元格防抖批量保存） ----------------
export type PageScopeKind = 'platform' | 'sub'

const pageBase = (kind: PageScopeKind, scopeId: string) =>
  kind === 'platform' ? `/platforms/${scopeId}` : `/sub-projects/${scopeId}`

export const getPage = (kind: PageScopeKind, scopeId: string, pageKey: string, revision?: string | null) =>
  http.get<any, any>(`${pageBase(kind, scopeId)}/pages/${pageKey}`, revision ? { params: { revision } } : {})

export const putPageCells = (kind: PageScopeKind, scopeId: string, pageKey: string, items: any[]) =>
  http.put<any, any>(`${pageBase(kind, scopeId)}/pages/${pageKey}/cells`, { items })

export const putPageForm = (kind: PageScopeKind, scopeId: string, pageKey: string, items: any[]) =>
  http.put<any, any>(`${pageBase(kind, scopeId)}/pages/${pageKey}/form`, { items })

export const putPageSources = (kind: PageScopeKind, scopeId: string, pageKey: string, sources: any[]) =>
  http.put<any, any>(`${pageBase(kind, scopeId)}/pages/${pageKey}/sources`, sources)

export const postPageNote = (
  kind: PageScopeKind,
  scopeId: string,
  pageKey: string,
  note: { note_type?: string; row_id?: string | null; content?: string | null },
) => http.post<any, any>(`${pageBase(kind, scopeId)}/pages/${pageKey}/notes`, note)

export const pinPageRef = (subProjectId: string, pageKey: string, refRevisionId: string | null) =>
  http.put<any, any>(`/sub-projects/${subProjectId}/pages/${pageKey}/pin`, {
    ref_revision_id: refRevisionId,
  })

export const postPageBdsFill = (subProjectId: string, pageKey: string, dataset: string, score: string) =>
  http.post<any, any>(`/sub-projects/${subProjectId}/pages/${pageKey}/bds-fill`, { dataset, score })

// ---------------- 版本线 / 引用 / 审批 ----------------
export const listRevisions = (scopeType: string, scopeId: string) =>
  http.get<any, any>('/revisions', { params: { scope_type: scopeType, scope_id: scopeId } })
export const getRevision = (revisionId: string) => http.get<any, any>(`/revisions/${revisionId}`)
export const submitRevision = (
  revisionId: string,
  payload: { reason?: string | null; submit_comment?: string | null; domain_key?: string },
) => http.post<any, any>(`/revisions/${revisionId}/submit`, payload)
export const cancelRevision = (revisionId: string) =>
  http.post<any, any>(`/revisions/${revisionId}/cancel`, {})
export const restoreRevision = (
  revisionId: string,
  payload: { from_revision_id: string; refs_mode?: 'pinned' | 'follow_latest' },
) => http.post<any, any>(`/revisions/${revisionId}/restore`, payload)
export const setRefMode = (
  revisionId: string,
  refScopeType: string,
  refScopeId: string,
  payload: { mode: 'follow_latest' | 'pinned'; ref_revision_id?: string | null },
) => http.put<any, any>(`/revisions/${revisionId}/refs/${refScopeType}/${refScopeId}`, payload)
export const confirmRef = (revisionId: string, refScopeType: string, refScopeId: string) =>
  http.post<any, any>(`/revisions/${revisionId}/refs/${refScopeType}/${refScopeId}/confirm`, {})
export const getRevisionAudit = (revisionId: string, limit = 100) =>
  http.get<any, any>(`/revisions/${revisionId}/audit`, { params: { limit } })

export const listApprovals = (params: {
  status?: string | null
  scope_type?: string
  scope_id?: string
  mine?: boolean
}) => http.get<any, any>('/approvals', { params })
export const approveApproval = (approvalId: string, comment?: string | null) =>
  http.post<any, any>(`/approvals/${approvalId}/approve`, { comment: comment ?? null })
export const rejectApproval = (approvalId: string, comment?: string | null) =>
  http.post<any, any>(`/approvals/${approvalId}/reject`, { comment: comment ?? null })

// ---------------- 成员权限 / 提醒通知 / 审计 ----------------
export const listUsers = () => http.get<any, any>('/users')
export const listMembers = (scopeType: string, scopeId: string) =>
  http.get<any, any>('/members', { params: { scope_type: scopeType, scope_id: scopeId } })
export const assignMember = (payload: {
  scope_type: string
  scope_id: string
  user_id: string
  role: string
  domain_key?: string
}) => http.post<any, any>('/members', payload)
export const removeMember = (memberId: string) => http.delete<any, any>(`/members/${memberId}`)

export const listReminders = (params?: { scope_type?: string; scope_id?: string }) =>
  http.get<any, any>('/reminders', { params: params || {} })
export const createReminder = (payload: any) => http.post<any, any>('/reminders', payload)
export const updateReminder = (ruleId: string, payload: any) => http.put<any, any>(`/reminders/${ruleId}`, payload)
export const deleteReminder = (ruleId: string) => http.delete<any, any>(`/reminders/${ruleId}`)
export const scanReminders = () => http.post<any, any>('/reminders/scan', {})
export const listNotifications = (params?: { status?: string; limit?: number }) =>
  http.get<any, any>('/notifications', { params: params || {} })
export const runNotificationWorker = () => http.post<any, any>('/notifications/run-worker', {})
export const listAudit = (params?: { target_type?: string; target_id?: string; limit?: number }) =>
  http.get<any, any>('/audit', { params: params || {} })
