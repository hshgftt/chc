import { defineStore } from 'pinia'
import * as api from '@/api'

/**
 * 元数据缓存：体系常量、车辆库、项目版本列表。
 * 这些是跨页面共用的只读数据，放组件里会随路由切换反复请求；统一由 Pinia 持有。
 */
export const useMetaStore = defineStore('meta', {
  state: () => ({
    meta: null as any,
    metaLoaded: false,
    vehicles: [] as any[],
    vehiclesLoaded: false,
    projectRevisions: {} as Record<string, any[]>,
  }),
  actions: {
    async loadMeta(force = false) {
      if (this.metaLoaded && !force) return this.meta
      this.meta = await api.getMeta()
      this.metaLoaded = true
      return this.meta
    },

    async loadVehicles(force = false) {
      if (this.vehiclesLoaded && !force) return this.vehicles
      const res: any = await api.listVehicles()
      this.vehicles = res.items || []
      this.vehiclesLoaded = true
      return this.vehicles
    },

    async loadProjectRevisions(projectId: string, force = false) {
      if (!projectId) return []
      if (this.projectRevisions[projectId] && !force) return this.projectRevisions[projectId]
      const res: any = await api.listRevisions('project', projectId)
      this.projectRevisions[projectId] = res.items || []
      return this.projectRevisions[projectId]
    },

    vehicleName(id: string | null | undefined) {
      if (!id) return '—'
      return this.vehicles.find((v) => v.id === id)?.full_name || id
    },

    invalidateProjectRevisions(projectId?: string) {
      if (projectId) delete this.projectRevisions[projectId]
      else this.projectRevisions = {}
    },
  },
})
