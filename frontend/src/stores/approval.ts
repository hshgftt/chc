import { ref } from 'vue'
import { defineStore } from 'pinia'
import * as api from '@/api'

/**
 * 审批状态：当前用户可审批的待处理审批（GET /approvals?status=pending&mine=true）。
 *
 * - 版本条据此判断当前版本是否显示「通过 / 驳回」；
 * - 侧栏「待我审批」据此展示全局待办；
 * - 切换用户 / 提交 / 审批后由调用方触发 loadPendingMine 刷新。
 */
export const useApprovalStore = defineStore('approval', () => {
  const pendingMine = ref<any[]>([])
  const loading = ref(false)

  async function loadPendingMine() {
    loading.value = true
    try {
      const res = await api.listApprovals({ status: 'pending', mine: true })
      pendingMine.value = res.items || []
    } catch {
      pendingMine.value = []
    } finally {
      loading.value = false
    }
  }

  function forRevision(revisionId: string | null | undefined) {
    if (!revisionId) return null
    return pendingMine.value.find((a: any) => a.revision_id === revisionId) || null
  }

  async function approve(approvalId: string, comment?: string | null) {
    const res = await api.approveApproval(approvalId, comment ?? null)
    await loadPendingMine()
    return res
  }

  async function reject(approvalId: string, comment?: string | null) {
    const res = await api.rejectApproval(approvalId, comment ?? null)
    await loadPendingMine()
    return res
  }

  return { pendingMine, loading, loadPendingMine, forRevision, approve, reject }
})
