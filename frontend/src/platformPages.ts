/** 平台开发 → 三级目录树（每个平台下的 8 个页面） */
export interface PlatformPage {
  key: string
  label: string
  desc?: string
}

export const PLATFORM_PAGES: PlatformPage[] = [
  { key: 'basic', label: '基本信息' },
  { key: 'target', label: '平台目标' },
  {
    key: 'system-target',
    label: '系统&零部件性能目标',
    desc: '本轮实现 KC 与衬套（衬套目标 / 刚度 / 参数 / 液压衬套），行与列均来自平台结构接口 JSON；其余模块待补充结构定义。',
  },
  { key: 'sim-basic', label: '基础性能仿真设计', desc: 'K&C / 模态仿真方案与结果导入，待开发。' },
  { key: 'sim-extended', label: '拓展性能仿真设计', desc: '弹簧、稳定杆、轮胎、阻尼与操控/舒适仿真，待开发。' },
  { key: 'virtual-tuning', label: '虚拟调校', desc: '需求文档中仅有标题，具体需求待补充。' },
  { key: 'real-vehicle', label: '实车验证', desc: '保留入口，暂不开发具体内容。' },
  { key: 'documents', label: '体系文件', desc: '按最新版本导出/自动生成体系文件，待开发。' },
]

export function platformPageLabel(key: string): string {
  return PLATFORM_PAGES.find((p) => p.key === key)?.label || key
}
