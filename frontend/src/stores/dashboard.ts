import { computed, ref } from 'vue'
import { defineStore } from 'pinia'
import * as api from '@/api'
import { useAppStore } from './app'
import { useToastStore } from './toast'

/** 车型看板：检索关键字与加载状态收敛到 Pinia，组件只负责渲染。 */
export const useDashboardStore = defineStore('dashboard', () => {
  const app = useAppStore()
  const toast = useToastStore()
  const keyword = ref('')
  const loading = ref(false)

  const filtered = computed(() => {
    const k = keyword.value.trim().toLowerCase()
    if (!k) return app.projects
    return app.projects.filter((p: any) =>
      [p.code, p.name, p.brand, p.series, p.platform_name].some((x) =>
        String(x || '').toLowerCase().includes(k),
      ),
    )
  })

  async function load() {
    loading.value = true
    try {
      await app.ensureProjects(true)
    } catch (e: any) {
      toast.push(e.message || '加载项目失败', 'err')
    } finally {
      loading.value = false
    }
  }

  function openProject(p: any) {
    app.setCurrentProject(p.id)
  }

  return { keyword, loading, filtered, load, openProject }
})
