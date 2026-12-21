/** 平台开发 → 三级目录树（每个平台下的 8 个页面） */
export interface PlatformPage {
  key: string
  label: string
  /** 视图配方 page_key（数据零迁移，页面重排只改映射） */
  pageKey: string
  desc?: string
}

export const PLATFORM_PAGES: PlatformPage[] = [
  { key: 'basic', label: '基本信息', pageKey: 'platform-basic' },
  { key: 'target', label: '平台目标', pageKey: 'platform-target' },
  {
    key: 'system-target',
    label: '系统&零部件性能目标',
    pageKey: 'platform-system-parts',
    desc: '配方引擎驱动；单元格改动 450ms 防抖自动批量保存（带乐观锁）。',
  },
  {
    key: 'sim-basic',
    label: '基础性能仿真设计',
    pageKey: 'platform-sim-basic',
    desc: 'K&C / 模态仿真方案由平台结构派生，可手填并自动保存。',
  },
  {
    key: 'sim-extended',
    label: '拓展性能仿真设计',
    pageKey: 'platform-sim-ext',
    desc: '弹簧、稳定杆、轮胎、阻尼与操控 / 舒适仿真方案。',
  },
  {
    key: 'virtual-tuning',
    label: '虚拟调校',
    pageKey: 'platform-virtual-tuning',
    desc: '需求文档中仅有标题，保留入口；按同一套配方加面板即可。',
  },
  {
    key: 'real-vehicle',
    label: '实车验证',
    pageKey: 'platform-real-vehicle',
    desc: '保留入口，暂不开发具体内容。',
  },
  {
    key: 'documents',
    label: '体系文件',
    pageKey: 'platform-docs',
    desc: '按最新发布版本导出 / 自动生成体系文件。',
  },
]

export function platformPageLabel(key: string): string {
  return PLATFORM_PAGES.find((p) => p.key === key || p.pageKey === key)?.label || key
}

export function platformPageKey(routeKey: string): string {
  return PLATFORM_PAGES.find((p) => p.key === routeKey)?.pageKey || routeKey
}
