import { computed, watch, type Ref } from 'vue'
import { useRevisionStore, type ScopeType } from '@/stores/revision'

/**
 * 页面接入版本线的最小样板：
 * - 返回响应式的版本状态（readonly / is_editable / rev_no / status ...）；
 * - 当同一 scope 的版本状态变化（提交 / 撤销 / 通过 / 驳回 / 恢复 / 引用切换）或只读查看切换时，
 *   自动调用页面自己的 reload() 重新加载数据；切换 scope 由页面自身负责加载，避免重复请求。
 */
export function useRevisionScope(
  ownerType: ScopeType,
  ownerId: Ref<string | null | undefined>,
  reload: () => void | Promise<void>,
) {
  const rev = useRevisionStore()
  const state = computed(() => rev.stateOf(ownerType, ownerId.value))
  const key = computed(() => (ownerId.value ? `${ownerType}:${ownerId.value}` : ''))
  const loadToken = computed(() => {
    const s = state.value
    if (!s.loaded || !key.value) return ''
    if (s.readonly) return `${key.value}|ro:${s.revision_id}`
    return `${key.value}|cur:${s.revision_id}:${s.status}:${rev.stampOf(ownerType, ownerId.value)}`
  })

  watch(loadToken, (val, old) => {
    if (!val || !old) return
    if (val.split('|')[0] !== old.split('|')[0]) return
    if (val !== old) reload()
  })

  return { state }
}
