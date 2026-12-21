import { computed, ref } from 'vue'
import { defineStore } from 'pinia'
import * as api from '@/api'
import { useAppStore } from './app'
import { useToastStore } from './toast'

/**
 * 开发策划页状态（对齐 chc 的 planning store）：
 * - view 是后端返回的整页草稿，只有一份真相；子项目 / 子表都直接改它；
 * - 页面切换 / 版本切换由 action 统一 load，组件不再持有业务数据；
 * - 保存按整页单事务提交，校验与提示收敛在 store。
 */
export const usePlanningStore = defineStore('planning', () => {
  const app = useAppStore()
  const toast = useToastStore()
  const view = ref<any | null>(null)
  const loading = ref(false)
  const saving = ref(false)

  const project = computed(() => view.value?.project || null)
  const subProjects = computed(() => view.value?.sub_projects || [])
  const supportFiles = computed(() => view.value?.support_files || [])
  const constants = computed(() => view.value?.constants || null)
  const platformOptions = computed(() => view.value?.platform_options || null)

  function emptyVehicleParam() {
    return {
      wheelbase: null,
      track_width: null,
      front_axle_load: null,
      rear_axle_load: null,
      design_mass: null,
      front_axle_ratio: null,
      cg_height: null,
      cg_y: null,
      iyy: null,
      izz: null,
      ydi: null,
      pdi: null,
      steering_supplier: null,
      steering_type: null,
      rear_steering_supplier: null,
      rear_steering_type: null,
      rear_steering_max_angle: null,
      energy_type: null,
      drive_type: null,
      accel_0_100: null,
      ev_range: null,
      front_mount_layout: null,
      front_mount_type: null,
      front_hydraulic_mount_position: null,
      rear_mount_layout: null,
      rear_mount_type: null,
      rear_hydraulic_mount_position: null,
    }
  }

  async function load(projectId: string | null, revisionId?: string | null) {
    if (!projectId) {
      view.value = null
      return null
    }
    loading.value = true
    try {
      view.value = await api.getPlanning(projectId, revisionId)
      return view.value
    } catch (e: any) {
      toast.push(e.message || '加载开发策划失败', 'err')
      view.value = null
      return null
    } finally {
      loading.value = false
    }
  }

  async function boot() {
    await Promise.all([app.ensureProjects(true), app.ensurePlatforms()])
    const current = app.projects.find((p: any) => p.id === app.currentProjectId) || app.projects[0]
    if (current) {
      app.setCurrentProject(current.id)
      await load(current.id)
    } else {
      app.setCurrentProject(null)
      view.value = null
    }
  }

  async function selectProject(projectId: string) {
    app.setCurrentProject(projectId)
    await load(projectId)
  }

  async function createProject(form: any) {
    const created: any = await api.createProject(form)
    await app.ensureProjects(true)
    app.setCurrentProject(created.project.id)
    view.value = created
    toast.push('项目已创建', 'ok')
    return created
  }

  async function removeProject() {
    if (!app.currentProjectId) return
    await api.deleteProject(app.currentProjectId)
    toast.push('项目已删除', 'ok')
    await boot()
  }

  function onProjectPlatformChange(platformId: string | null) {
    if (!view.value) return
    for (const sp of view.value.sub_projects) {
      sp.platform_id = platformId
      sp.front_suspension = null
      sp.rear_suspension = null
    }
  }

  function addSubProject() {
    if (!view.value) return
    const platformId = view.value.project.platform_id
    view.value.sub_projects.push({
      id: null,
      name: '',
      platform_id: platformId,
      platform_name: app.platformById(platformId)?.name || null,
      front_suspension: null,
      rear_suspension: null,
      vehicle_param: emptyVehicleParam(),
      tuning_plans: [],
      work_stage: { category: null, stages: {} },
      project_node: { nodes: {} },
      process_controls: [],
    })
  }

  function cleanRefsInCellMap(map: any, removedId: string) {
    if (!map) return
    for (const key of Object.keys(map)) {
      const cell = map[key]
      if (cell && cell.state === 'same_as' && cell.ref === removedId) {
        map[key] = { ...cell, state: null, ref: null }
      }
    }
  }

  function removeSubProject(idx: number) {
    if (!view.value) return
    const sp = view.value.sub_projects[idx]
    const removedId = sp.id
    if (removedId) {
      for (const other of view.value.sub_projects) {
        if (other === sp) continue
        cleanRefsInCellMap(other.work_stage?.stages, removedId)
        cleanRefsInCellMap(other.project_node?.nodes, removedId)
        for (const pc of other.process_controls || []) cleanRefsInCellMap(pc.items, removedId)
        for (const plan of other.tuning_plans || []) {
          const r = plan.result || {}
          if (r.mode === 'same_as' && r.same_as_sub_project_id === removedId) r.mode = null
          if (r.mode === 'borrow' && r.borrow_sub_project_id === removedId) r.mode = null
        }
      }
    }
    view.value.sub_projects.splice(idx, 1)
  }

  function addSupportFile() {
    view.value?.support_files.push({
      record_key: null,
      file_type: null,
      file_no: null,
      file_name: null,
      attachment: null,
    })
  }

  function removeSupportFile(idx: number) {
    view.value?.support_files.splice(idx, 1)
  }

  function validate(): string | null {
    const p = view.value
    if (!p) return null
    if (!(p.project.code || '').trim()) return '项目代号不能为空'
    const imp = p.project.improvement || {}
    if (imp.has === true && !(imp.directions || []).length) return '性能提升点选择「有」时至少勾选一个方向'
    const names = new Set<string>()
    for (const sp of p.sub_projects) {
      const name = (sp.name || '').trim()
      if (!name) return '子项目名称不能为空'
      if (names.has(name)) return `子项目名称重复：${name}`
      names.add(name)
    }
    for (const sp of p.sub_projects) {
      for (const plan of sp.tuning_plans || []) {
        const r = plan.result || {}
        if (r.mode === 'other' && !(r.other_note || '').trim()) {
          return `调校策划「${sp.name}」的「其它」结果必须填写补充说明`
        }
      }
    }
    return null
  }

  function collectTireNotices(): string[] {
    const out: string[] = []
    const re = /^\d{3}\/\d{2}\s?R\d{2}(\.\d)?$/i
    for (const sp of subProjects.value) {
      for (const plan of sp.tuning_plans || []) {
        if (plan.kind !== 'tire') continue
        for (const [field, label] of [
          ['tire_front_model', '前轮胎型号'],
          ['tire_rear_model', '后轮胎型号'],
        ] as const) {
          const v = plan[field]
          if (v && !re.test(String(v).trim())) out.push(`${sp.name} ${label}「${v}」格式不规范`)
        }
      }
    }
    return out
  }

  async function save() {
    const p = view.value
    if (!p || !app.currentProjectId) return false
    const err = validate()
    if (err) {
      toast.push(err, 'err')
      return false
    }
    saving.value = true
    try {
      const payload = {
        project: { ...p.project },
        sub_projects: p.sub_projects.map((sp: any) => ({
          id: sp.id ?? null,
          name: sp.name,
          platform_id: sp.platform_id,
          front_suspension: sp.front_suspension,
          rear_suspension: sp.rear_suspension,
          vehicle_param: sp.vehicle_param,
          tuning_plans: (sp.tuning_plans || []).map((plan: any) => {
            const { record_key, ...rest } = plan
            return rest
          }),
          work_stage: sp.work_stage,
          project_node: sp.project_node,
          process_controls: (sp.process_controls || []).map((pc: any) => ({
            stage_code: pc.stage_code,
            category: pc.category,
            items: pc.items || {},
          })),
        })),
        support_files: (p.support_files || []).map((f: any) => {
          const { record_key, ...rest } = f
          return rest
        }),
      }
      view.value = await api.savePlanning(app.currentProjectId, payload)
      await app.ensureProjects(true)
      const notices = collectTireNotices()
      if (notices.length) {
        toast.push(
          `已保存，但轮胎型号需确认：${notices[0]}${notices.length > 1 ? ` 等 ${notices.length} 项` : ''}`,
          'warn',
        )
      } else {
        toast.push('保存成功', 'ok')
      }
      return true
    } catch (e: any) {
      toast.push(e.message || '保存失败', 'err')
      return false
    } finally {
      saving.value = false
    }
  }

  return {
    view,
    loading,
    saving,
    project,
    subProjects,
    supportFiles,
    constants,
    platformOptions,
    load,
    boot,
    selectProject,
    createProject,
    removeProject,
    onProjectPlatformChange,
    addSubProject,
    removeSubProject,
    addSupportFile,
    removeSupportFile,
    validate,
    save,
  }
})
