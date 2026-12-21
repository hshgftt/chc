import { computed, ref } from 'vue'
import { defineStore } from 'pinia'
import * as api from '@/api'
import { getCurrentUserId, setCurrentUserId } from '@/api/http'

/**
 * 会话状态：当前操作用户 + 用户列表。
 *
 * - 当前用户以 employee_no 标识，通过请求头 X-User-Id 传给后端（未设置时后端默认管理员）；
 * - 持久化在 localStorage（vd.userId），切换用户即时生效，不需要整页刷新；
 * - 审批按钮等依赖用户身份的状态（如 approval store 的待我审批）通过 watch currentUserId 自动刷新。
 */
export const useSessionStore = defineStore('session', () => {
  const users = ref<any[]>([])
  const usersLoaded = ref(false)
  const currentUserId = ref<string>(getCurrentUserId())

  const currentUser = computed(() => {
    if (!currentUserId.value) return null
    return (
      users.value.find((u) => u.employee_no === currentUserId.value || u.id === currentUserId.value) || null
    )
  })
  const isAdmin = computed(() => !!currentUser.value?.is_admin)

  async function ensureUsers(force = false) {
    if (usersLoaded.value && !force) return users.value
    const res = await api.listUsers()
    users.value = res.items || []
    usersLoaded.value = true
    // 未指定用户时默认管理员（与后端缺省一致），显式写入以免后续请求依赖后端默认值
    if (!currentUserId.value && users.value.length) {
      const admin = users.value.find((u) => u.is_admin) || users.value[0]
      switchUser(admin.employee_no)
    }
    return users.value
  }

  function switchUser(idOrNo: string) {
    const u = users.value.find((x) => x.employee_no === idOrNo || x.id === idOrNo)
    const no = u ? u.employee_no : idOrNo
    currentUserId.value = no
    setCurrentUserId(no)
  }

  return { users, usersLoaded, currentUserId, currentUser, isAdmin, ensureUsers, switchUser }
})
