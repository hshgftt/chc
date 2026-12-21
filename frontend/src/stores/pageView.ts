import { defineStore } from 'pinia'
import * as api from '@/api'
import type { Cell, CellIn, FormValueIn, PageView, SourceIn } from '@/types/page'

/** 一格身份：行 + 字段 + 维度。前后端用同一个拼接规则。 */
export const cellKey = (rowId: string, fieldKey: string, dimKey: string) => `${rowId}|${fieldKey}|${dimKey}`

export type PageScopeKind = 'platform' | 'sub'

export const slotKeyOf = (kind: PageScopeKind, scopeId: string, pageKey: string) =>
  `${kind}:${scopeId}:${pageKey}`

function parseSlotKey(key: string): { kind: PageScopeKind; scopeId: string; pageKey: string } {
  const [kind, scopeId, ...rest] = key.split(':')
  return { kind: kind as PageScopeKind, scopeId, pageKey: rest.join(':') }
}

/** 一个页面实例的完整状态：同一页面反复进出不丢数据，切页回来秒开 */
export interface PageSlot {
  key: string
  kind: PageScopeKind
  scopeId: string
  pageKey: string
  stopKey: string
  data: PageView | null
  revisions: any[]
  loading: boolean
  saving: boolean
  error: string | null
  conflictCount: number
  /** 尚未提交的格子改动（450ms 防抖批量 PUT） */
  pending: Record<string, CellIn>
}

/** 定时器与在途请求不放进响应式状态 */
const timers = new Map<string, number>()
const inflightFlush = new Map<string, Promise<void>>()

/**
 * 页面装配结果的前端状态（Pinia）。
 *
 * 三条规则（与 chc 的 pageView 一致）：
 * 1. 值只有一份真相（后端 payload）；本地只存「还没提交出去的格子」（pending）。
 * 2. 编辑走防抖批量 PUT，一次请求提交整片改动，天然幂等；带 version 走乐观锁。
 * 3. 保存成功后直接用后端回传 payload 替换本地状态，不在前端重算判定。
 *
 * 按 kind:scopeId:pageKey 分槽；平台页与子项目页共用这套状态机。
 */
export const usePageViewStore = defineStore('pageView', {
  state: () => ({ slots: {} as Record<string, PageSlot> }),
  actions: {
    ensureSlot(key: string): PageSlot {
      if (!this.slots[key]) {
        const { kind, scopeId, pageKey } = parseSlotKey(key)
        this.slots[key] = {
          key,
          kind,
          scopeId,
          pageKey,
          stopKey: `vd.stopRev:${key}`,
          data: null,
          revisions: [],
          loading: false,
          saving: false,
          error: null,
          conflictCount: 0,
          pending: {},
        }
      }
      return this.slots[key]
    },

    readStop(key: string): string | null {
      try {
        return window.localStorage.getItem(this.slots[key]?.stopKey || '') || null
      } catch {
        return null
      }
    },

    writeStop(key: string, id: string | null) {
      try {
        const stopKey = this.slots[key]?.stopKey
        if (!stopKey) return
        if (id) window.localStorage.setItem(stopKey, id)
        else window.localStorage.removeItem(stopKey)
      } catch {
        /* 隐私模式忽略 */
      }
    },

    /**
     * 记下一格改动：写 pending + 450ms 防抖。
     * expectedVersion 取编辑前后端返回的 version，冲突时后端回 409 STALE_VERSION + conflicts。
     */
    setCell(
      key: string,
      rowId: string,
      fieldKey: string,
      dimKey: string,
      cell: Cell | null,
      expectedVersion?: number | null,
    ) {
      const slot = this.slots[key]
      const k = cellKey(rowId, fieldKey, dimKey)
      const item: CellIn = cell
        ? {
            row_id: rowId,
            field_key: fieldKey,
            dim_key: dimKey,
            value_form: cell.value_form ?? 'plain',
            num_min: cell.num_min ?? null,
            num_max: cell.num_max ?? null,
            text_value: cell.text_value ?? null,
            version: expectedVersion ?? cell.version ?? null,
          }
        : {
            row_id: rowId,
            field_key: fieldKey,
            dim_key: dimKey,
            value_form: 'plain',
            num_min: null,
            num_max: null,
            text_value: null,
            version: expectedVersion ?? null,
          }
      slot.pending = { ...slot.pending, [k]: item }
      const timer = timers.get(key)
      if (timer) window.clearTimeout(timer)
      timers.set(
        key,
        window.setTimeout(() => {
          timers.delete(key)
          void this.flush(key)
        }, 450),
      )
    },

    /** 立即提交当前槽的 pending（同一槽并发只跑一个请求） */
    async flush(key: string): Promise<void> {
      const running = inflightFlush.get(key)
      if (running) return running
      const slot = this.slots[key]
      if (!slot || !Object.keys(slot.pending).length) return
      const snapshot = { ...slot.pending }
      slot.saving = true
      const p = (async () => {
        try {
          const resp = await api.putPageCells(slot.kind, slot.scopeId, slot.pageKey, Object.values(snapshot))
          slot.data = resp
          // 提交期间用户又改了同一格：保留新的 pending，不要被覆盖
          const next = { ...slot.pending }
          for (const k of Object.keys(snapshot)) {
            if (next[k] === snapshot[k]) delete next[k]
          }
          slot.pending = next
          slot.error = null
          slot.conflictCount = 0
        } catch (e: any) {
          // 乐观锁冲突不清空 pending，用户可刷新后再点「立即保存」
          slot.error = e?.message || '保存失败'
          slot.conflictCount = e?.conflicts?.length || 0
        } finally {
          slot.saving = false
          inflightFlush.delete(key)
        }
      })()
      inflightFlush.set(key, p)
      return p
    },

    async loadSlot(key: string, opts: { revision?: string | null } = {}): Promise<void> {
      const slot = this.slots[key]
      slot.loading = true
      try {
        slot.data = await api.getPage(slot.kind, slot.scopeId, slot.pageKey, opts.revision ?? undefined)
        slot.pending = {}
        slot.error = null
        slot.conflictCount = 0
      } catch (e: any) {
        // 停靠的历史版失效（被回滚 / 删库）时回退当前版，不留白屏
        if (opts.revision && opts.revision !== 'current') {
          this.writeStop(key, null)
          slot.loading = false
          return this.loadSlot(key)
        }
        slot.error = e?.message || '加载失败'
      } finally {
        slot.loading = false
      }
    },

    async saveForm(key: string, items: FormValueIn[]): Promise<void> {
      if (!items.length) return
      const slot = this.slots[key]
      slot.saving = true
      try {
        slot.data = await api.putPageForm(slot.kind, slot.scopeId, slot.pageKey, items)
        slot.error = null
      } catch (e: any) {
        slot.error = e?.message || '保存失败'
        throw e
      } finally {
        slot.saving = false
      }
    },

    async saveSources(key: string, sources: SourceIn[]): Promise<void> {
      const slot = this.slots[key]
      await this.flush(key)
      slot.data = await api.putPageSources(slot.kind, slot.scopeId, slot.pageKey, sources)
    },

    async addNote(
      key: string,
      note: { note_type?: string; row_id?: string | null; content?: string | null },
    ): Promise<void> {
      const slot = this.slots[key]
      await api.postPageNote(slot.kind, slot.scopeId, slot.pageKey, note)
      await this.loadSlot(key)
    },

    async pin(key: string, refRevisionId: string | null): Promise<void> {
      const slot = this.slots[key]
      await api.pinPageRef(slot.scopeId, slot.pageKey, refRevisionId)
      await this.loadSlot(key)
    },

    async bdsFill(key: string, dataset: string, score: string): Promise<void> {
      const slot = this.slots[key]
      await api.postPageBdsFill(slot.scopeId, slot.pageKey, dataset, score)
      await this.loadSlot(key)
    },
  },
})
