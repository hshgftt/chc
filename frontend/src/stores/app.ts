import { computed, ref, watch } from 'vue'
import { defineStore } from 'pinia'
import * as api from '@/api'

/**
 * 全局应用状态：平台列表、项目列表（带缓存）与「当前项目 / 当前子项目」上下文。
 *
 * - 之前这些状态散落在各页面的 localStorage 里（vd.projectId / vd.targetProjectId / vd.subProjectId），
 *   侧栏、开发策划、目标定义各自请求平台/项目列表，切页后上下文容易不一致。
 * - 现在统一由 store 持有，选中项持久化到 localStorage（vd.state.v1），刷新后仍能恢复。
 */

const LS_KEY = 'vd.state.v1'

interface Persisted {
  projectId: number | null
  subProjectId: number | null
}

function readPersisted(): Persisted {
  let parsed: Partial<Persisted> = {}
  try {
    parsed = JSON.parse(localStorage.getItem(LS_KEY) || '{}') || {}
  } catch {
    parsed = {}
  }
  // 兼容旧版本单独写入的 key
  const legacyProject = Number(localStorage.getItem('vd.targetProjectId') || localStorage.getItem('vd.projectId') || '')
  const legacySub = Number(localStorage.getItem('vd.subProjectId') || '')
  return {
    projectId: parsed.projectId ?? (legacyProject || null),
    subProjectId: parsed.subProjectId ?? (legacySub || null),
  }
}

export const useAppStore = defineStore('app', () => {
  const persisted = readPersisted()

  // ---------- 平台 ----------
  const platforms = ref<any[]>([])
  const platformsLoaded = ref(false)
  let platformTask: Promise<any[]> | null = null

  async function ensurePlatforms(force = false) {
    if (platformsLoaded.value && !force) return platforms.value
    if (platformTask && !force) return platformTask
    platformTask = api
      .listPlatforms()
      .then((res: any) => {
        platforms.value = res.items || []
        platformsLoaded.value = true
        return platforms.value
      })
      .catch(() => {
        platforms.value = []
        return platforms.value
      })
      .finally(() => {
        platformTask = null
      })
    return platformTask
  }

  function platformById(id: number | null | undefined) {
    return platforms.value.find((p) => p.id === id) || null
  }

  // ---------- 项目 ----------
  const projects = ref<any[]>([])
  const projectsLoaded = ref(false)
  let projectTask: Promise<any[]> | null = null

  async function ensureProjects(force = false) {
    if (projectsLoaded.value && !force) return projects.value
    if (projectTask && !force) return projectTask
    projectTask = api
      .listProjects()
      .then((res: any) => {
        projects.value = res.items || []
        projectsLoaded.value = true
        return projects.value
      })
      .finally(() => {
        projectTask = null
      })
    return projectTask
  }

  // ---------- 当前上下文 ----------
  const currentProjectId = ref<number | null>(persisted.projectId)
  const currentSubProjectId = ref<number | null>(persisted.subProjectId)

  function setCurrentProject(id: number | null) {
    if (currentProjectId.value !== id) currentSubProjectId.value = null
    currentProjectId.value = id
  }

  function setCurrentSubProject(id: number | null) {
    currentSubProjectId.value = id
  }

  watch(
    [currentProjectId, currentSubProjectId],
    () => {
      try {
        localStorage.setItem(
          LS_KEY,
          JSON.stringify({ projectId: currentProjectId.value, subProjectId: currentSubProjectId.value }),
        )
      } catch {
        /* 忽略存储异常 */
      }
    },
    { flush: 'sync' },
  )

  const currentProject = computed(() => projects.value.find((p) => p.id === currentProjectId.value) || null)

  return {
    platforms,
    platformsLoaded,
    ensurePlatforms,
    platformById,
    projects,
    projectsLoaded,
    ensureProjects,
    currentProjectId,
    currentSubProjectId,
    currentProject,
    setCurrentProject,
    setCurrentSubProject,
  }
})
