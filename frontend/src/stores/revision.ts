import { reactive, ref } from 'vue'
import { defineStore } from 'pinia'
import * as api from '@/api'
import { useApprovalStore } from './approval'

/**
 * 版本线状态（按 scope = `${scope_type}:${scope_id}` 缓存）。
 *
 * - lines：listRevisions 的返回（current / current_approval / submitted_by / published / items / effective_rev_no）；
 * - viewing：每个 scope 正在只读查看的历史版 revision id（null = 查看当前版本）；
 * - stamps：数据变更戳（恢复历史版 / 引用切换后自增），页面据此重新加载当前草稿数据；
 * - 所有会改变版本状态的操作都收敛为 action，组件只负责弹窗与提示。
 */
export type ScopeType = 'platform' | 'project' | 'sub_project'

export interface VersionState {
  loaded: boolean
  revision_id: string | null
  rev_no: number
  status: 'draft' | 'pending_review' | 'published' | null
  is_editable: boolean
  readonly: boolean
  readonly_rev_no: number | null
  refs: any[]
  current_approval: any | null
  submitted_by: any | null
  effective_rev_no: number | null
}

const keyOf = (scopeType: string, scopeId: string | null | undefined) =>
  scopeId ? `${scopeType}:${scopeId}` : ''

export const useRevisionStore = defineStore('revision', () => {
  const lines = ref<Record<string, any>>({})
  const loadingMap = reactive<Record<string, boolean>>({})
  const viewing = reactive<Record<string, string | null>>({})
  const stamps = reactive<Record<string, number>>({})

  function lineOf(scopeType: string, scopeId: string | null | undefined) {
    const k = keyOf(scopeType, scopeId)
    return k ? lines.value[k] || null : null
  }

  function currentOf(scopeType: string, scopeId: string | null | undefined) {
    return lineOf(scopeType, scopeId)?.current || null
  }

  function itemsOf(scopeType: string, scopeId: string | null | undefined): any[] {
    return lineOf(scopeType, scopeId)?.items || []
  }

  function refsOf(scopeType: string, scopeId: string | null | undefined): any[] {
    return currentOf(scopeType, scopeId)?.refs || []
  }

  function loadingOf(scopeType: string, scopeId: string | null | undefined) {
    const k = keyOf(scopeType, scopeId)
    return k ? !!loadingMap[k] : false
  }

  function viewingRevision(scopeType: string, scopeId: string | null | undefined) {
    const k = keyOf(scopeType, scopeId)
    const id = k ? viewing[k] : null
    if (!id) return null
    return itemsOf(scopeType, scopeId).find((r: any) => r.id === id) || null
  }

  function stampOf(scopeType: string, scopeId: string | null | undefined) {
    const k = keyOf(scopeType, scopeId)
    return k ? stamps[k] || 0 : 0
  }

  function bump(scopeType: string, scopeId: string | null | undefined) {
    const k = keyOf(scopeType, scopeId)
    if (k) stamps[k] = (stamps[k] || 0) + 1
  }

  function stateOf(
    scopeType: ScopeType,
    scopeId: string | null | undefined,
  ): VersionState {
    const line = lineOf(scopeType, scopeId)
    const cur = line?.current || null
    const ro = viewingRevision(scopeType, scopeId)
    return {
      loaded: !!line,
      revision_id: ro ? ro.id : cur?.id ?? null,
      rev_no: ro ? ro.rev_no : cur?.rev_no ?? 0,
      status: ro ? 'published' : cur?.status ?? null,
      is_editable: !ro && cur?.status === 'draft',
      readonly: !!ro,
      readonly_rev_no: ro?.rev_no ?? null,
      refs: cur?.refs || [],
      current_approval: line?.current_approval ?? null,
      submitted_by: line?.submitted_by ?? null,
      effective_rev_no: line?.effective_rev_no ?? null,
    }
  }

  function isEditable(scopeType: ScopeType, scopeId: string | null | undefined) {
    return stateOf(scopeType, scopeId).is_editable
  }

  async function load(scopeType: ScopeType, scopeId: string | null | undefined) {
    const k = keyOf(scopeType, scopeId)
    if (!k) return null
    loadingMap[k] = true
    try {
      const res = await api.listRevisions(scopeType, scopeId as string)
      lines.value[k] = res
      const vid = viewing[k]
      if (vid && !(res.items || []).some((r: any) => r.id === vid)) viewing[k] = null
      return res
    } finally {
      loadingMap[k] = false
    }
  }

  /** 重新加载版本线并通知页面刷新数据（用于自定义保存并提交等场景） */
  async function refresh(scopeType: ScopeType, scopeId: string | null | undefined) {
    await load(scopeType, scopeId)
    bump(scopeType, scopeId)
    useApprovalStore()
      .loadPendingMine()
      .catch(() => {})
  }

  async function submit(
    scopeType: ScopeType,
    scopeId: string | null | undefined,
    payload: { reason?: string | null; submit_comment?: string | null; domain_key?: string },
  ) {
    const cur = currentOf(scopeType, scopeId)
    if (!cur) return
    await api.submitRevision(cur.id, payload)
    viewing[keyOf(scopeType, scopeId)] = null
    await load(scopeType, scopeId)
    bump(scopeType, scopeId)
    useApprovalStore()
      .loadPendingMine()
      .catch(() => {})
  }

  async function cancelSubmit(scopeType: ScopeType, scopeId: string | null | undefined) {
    const cur = currentOf(scopeType, scopeId)
    if (!cur) return
    await api.cancelRevision(cur.id)
    await load(scopeType, scopeId)
    bump(scopeType, scopeId)
  }

  async function restore(
    scopeType: ScopeType,
    scopeId: string | null | undefined,
    fromRevisionId: string,
    refsMode: 'pinned' | 'follow_latest',
  ) {
    const cur = currentOf(scopeType, scopeId)
    if (!cur) return
    await api.restoreRevision(cur.id, { from_revision_id: fromRevisionId, refs_mode: refsMode })
    viewing[keyOf(scopeType, scopeId)] = null
    await load(scopeType, scopeId)
    bump(scopeType, scopeId)
  }

  async function setRefMode(
    scopeType: ScopeType,
    scopeId: string | null | undefined,
    ref: any,
    payload: { mode: 'follow_latest' | 'pinned'; ref_revision_id?: string | null },
  ) {
    const cur = currentOf(scopeType, scopeId)
    if (!cur) return
    await api.setRefMode(cur.id, ref.ref_scope_type, ref.ref_scope_id, payload)
    await load(scopeType, scopeId)
    bump(scopeType, scopeId)
  }

  async function confirmRef(
    scopeType: ScopeType,
    scopeId: string | null | undefined,
    ref: any,
  ) {
    const cur = currentOf(scopeType, scopeId)
    if (!cur) return
    await api.confirmRef(cur.id, ref.ref_scope_type, ref.ref_scope_id)
    await load(scopeType, scopeId)
    bump(scopeType, scopeId)
  }

  async function approve(
    scopeType: ScopeType,
    scopeId: string | null | undefined,
    approvalId: string,
    comment?: string | null,
  ) {
    const approval = useApprovalStore()
    const res = await approval.approve(approvalId, comment)
    viewing[keyOf(scopeType, scopeId)] = null
    await load(scopeType, scopeId)
    bump(scopeType, scopeId)
    return res
  }

  async function reject(
    scopeType: ScopeType,
    scopeId: string | null | undefined,
    approvalId: string,
    comment?: string | null,
  ) {
    const approval = useApprovalStore()
    const res = await approval.reject(approvalId, comment)
    await load(scopeType, scopeId)
    bump(scopeType, scopeId)
    return res
  }

  function viewHistory(scopeType: ScopeType, scopeId: string | null | undefined, rev: any) {
    const k = keyOf(scopeType, scopeId)
    if (k) viewing[k] = rev?.id || null
  }

  function backToCurrent(scopeType: ScopeType, scopeId: string | null | undefined) {
    const k = keyOf(scopeType, scopeId)
    if (k) viewing[k] = null
  }

  return {
    lines,
    loadingMap,
    viewing,
    stamps,
    lineOf,
    currentOf,
    itemsOf,
    refsOf,
    loadingOf,
    viewingRevision,
    stampOf,
    bump,
    stateOf,
    isEditable,
    load,
    refresh,
    submit,
    cancelSubmit,
    restore,
    setRefMode,
    confirmRef,
    approve,
    reject,
    viewHistory,
    backToCurrent,
  }
})
