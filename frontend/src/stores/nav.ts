import { defineStore } from 'pinia'

/** 导航 / 布局状态：树展开、侧栏区块、全局弹窗。跨路由保留，不再散落在 App.vue 的 reactive 里。 */
export const useNavStore = defineStore('nav', {
  state: () => ({
    expandedPlatforms: {} as Record<string, boolean>,
    openSections: { platform: true, vehicle: true } as { platform: boolean; vehicle: boolean },
    approvalDialog: false,
  }),
  actions: {
    togglePlatform(id: string) {
      this.expandedPlatforms = { ...this.expandedPlatforms, [id]: !this.expandedPlatforms[id] }
    },
    expandPlatform(id: string) {
      if (!id || this.expandedPlatforms[id]) return
      this.expandedPlatforms = { ...this.expandedPlatforms, [id]: true }
    },
    toggleSection(key: 'platform' | 'vehicle') {
      this.openSections[key] = !this.openSections[key]
    },
    openApprovals() {
      this.approvalDialog = true
    },
    closeApprovals() {
      this.approvalDialog = false
    },
  },
})
