import { computed, watch, type ComputedRef } from 'vue'
import type { Cell, FormValueIn, PageView, Row, SourceIn } from '@/types/page'
import { cellKey, slotKeyOf, usePageViewStore } from '@/stores/pageView'
import type { PageScopeKind } from '@/stores/pageView'
import { useRevisionStore } from '@/stores/revision'

export { cellKey }

/** 页面挂在谁名下：platform = 平台开发 8 页；sub = 子项目（目标定义） */
export interface PageScope {
  kind: PageScopeKind
  scopeType: 'platform' | 'sub_project'
  id: () => string
}

export interface PageContext {
  data: ComputedRef<PageView | null>
  loading: ComputedRef<boolean>
  saving: ComputedRef<boolean>
  error: ComputedRef<string | null>
  pendingCount: ComputedRef<number>
  conflictCount: ComputedRef<number>
  editable: ComputedRef<boolean>
  isHistory: ComputedRef<boolean>
  cellOf: (rowId: string, fieldKey: string, dimKey: string) => Cell | null
  isPending: (rowId: string, fieldKey: string, dimKey: string) => boolean
  setCell: (rowId: string, fieldKey: string, dimKey: string, cell: Cell | null) => void
  flush: () => Promise<void>
  load: (opts?: { revision?: string | null }) => Promise<void>
  boot: () => Promise<void>
  /** 提交审批前先把待保存的格子写完 */
  submit: (reason: string | null, comment: string | null) => Promise<void>
  revisions: ComputedRef<any[]>
  saveForm: (items: FormValueIn[]) => Promise<void>
  saveSources: (sources: SourceIn[]) => Promise<void>
  addNote: (note: { note_type?: string; row_id?: string | null; content?: string | null }) => Promise<void>
  pin: (refRevisionId: string | null) => Promise<void>
  bdsFill: (dataset: string, score: string) => Promise<void>
}

/**
 * 页面装配结果的「组件门面」：状态和动作都在 Pinia pageView store 里（按页面分槽，
 * 切页不丢、devtools 可见），这里只把当前页的槽位包成组件习惯的 PageContext。
 *
 * 版本线复用 revision store（审批 / 权限 / 引用同一份真相）：
 * - 切到历史版 → 只读加载该 revision；回到当前版 → 加载 draft；
 * - 版本状态变化（提交 / 撤销 / 审批 / 恢复 / 引用切换）→ 先 flush pending，再重载页面；
 * - 上次停靠的历史版本记在 localStorage，失效自动回退当前版。
 */
export function usePageView(scope: PageScope, pageKey: string): PageContext {
  const store = usePageViewStore()
  const rev = useRevisionStore()
  const key = slotKeyOf(scope.kind, scope.id() || '__pending__', pageKey)
  store.ensureSlot(key)
  const slot = computed(() => store.slots[key])

  const data = computed(() => slot.value.data)
  const loading = computed(() => slot.value.loading)
  const saving = computed(() => slot.value.saving)
  const error = computed(() => slot.value.error)
  const pendingCount = computed(() => Object.keys(slot.value.pending).length)
  const conflictCount = computed(() => slot.value.conflictCount)
  const versionState = computed(() => rev.stateOf(scope.scopeType, scope.id()))
  const editable = computed(
    () => Boolean(data.value?.revision.is_editable && versionState.value.is_editable && !versionState.value.readonly),
  )
  const isHistory = computed(() => Boolean(versionState.value.readonly || (data.value && data.value.revision.status !== 'draft')))
  const revisions = computed(() => rev.itemsOf(scope.scopeType, scope.id()))

  const rowIndex = computed(() => {
    const map = new Map<string, Row>()
    for (const panel of data.value?.panels ?? []) {
      for (const row of panel.rows) map.set(row.row_id, row)
    }
    return map
  })

  function cellOf(rowId: string, fieldKey: string, dimKey: string): Cell | null {
    const k = cellKey(rowId, fieldKey, dimKey)
    const pendingCell = slot.value.pending[k]
    if (pendingCell) {
      return {
        value_form: pendingCell.value_form,
        num_min: pendingCell.num_min,
        num_max: pendingCell.num_max,
        text_value: pendingCell.text_value,
        version: pendingCell.version,
      }
    }
    return rowIndex.value.get(rowId)?.values[`${fieldKey}|${dimKey}`] ?? null
  }

  function isPending(rowId: string, fieldKey: string, dimKey: string): boolean {
    return Boolean(slot.value.pending[cellKey(rowId, fieldKey, dimKey)])
  }

  function setCell(rowId: string, fieldKey: string, dimKey: string, cell: Cell | null) {
    const current = cellOf(rowId, fieldKey, dimKey)
    store.setCell(key, rowId, fieldKey, dimKey, cell, current?.version ?? null)
  }

  const token = computed(() => {
    const s = versionState.value
    if (!s.loaded || !scope.id()) return ''
    return `${scope.scopeType}:${scope.id()}|${s.revision_id}:${s.status}:${rev.stampOf(scope.scopeType, scope.id())}`
  })

  watch(token, async (val, old) => {
    if (!val || !old || val === old) return
    const s = versionState.value
    store.writeStop(key, s.readonly ? s.revision_id : null)
    await store.flush(key)
    await store.loadSlot(key, { revision: s.readonly ? s.revision_id : 'current' })
  })

  async function boot() {
    if (!scope.id()) return
    await rev.load(scope.scopeType, scope.id())
    const stop = store.readStop(key)
    if (stop) {
      const item = rev.itemsOf(scope.scopeType, scope.id()).find((r) => r.id === stop && r.status === 'published')
      if (item) rev.viewHistory(scope.scopeType, scope.id(), item)
      else store.writeStop(key, null)
    }
    await store.loadSlot(key, { revision: versionState.value.readonly ? versionState.value.revision_id : 'current' })
  }

  async function submit(reason: string | null, comment: string | null) {
    await store.flush(key)
    const cur = rev.currentOf(scope.scopeType, scope.id())
    if (!cur) return
    await rev.submit(scope.scopeType, scope.id(), { reason, submit_comment: comment })
  }

  return {
    data,
    loading,
    saving,
    error,
    pendingCount,
    conflictCount,
    editable,
    isHistory,
    cellOf,
    isPending,
    setCell,
    flush: () => store.flush(key),
    load: (opts) => store.loadSlot(key, opts),
    boot,
    submit,
    revisions,
    saveForm: (items) =>
      store.saveForm(
        key,
        items.map((it) => ({ ...it, page_key: data.value?.page_key || pageKey })),
      ),
    saveSources: (sources) => store.saveSources(key, sources),
    addNote: (note) => store.addNote(key, note),
    pin: (refRevisionId) => store.pin(key, refRevisionId),
    bdsFill: (dataset, score) => store.bdsFill(key, dataset, score),
  }
}
