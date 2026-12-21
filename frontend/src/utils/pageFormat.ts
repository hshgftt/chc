import type { Cell, ValueForm } from '@/types/page'

const num = (v?: number | null): string => {
  if (v === null || v === undefined) return ''
  const rounded = Math.round(v * 1e6) / 1e6
  return String(rounded)
}

/** 一格值的展示文本；判定、导出、表格里都用它，保证「看到的一样」。 */
export function formatCell(cell?: Cell | null, unit?: string | null): string {
  if (!cell) return ''
  const u = unit ? ` ${unit}` : ''
  switch (cell.value_form) {
    case 'plain':
      return `${num(cell.num_min ?? cell.num_max)}${u}`
    case 'lte':
      return `≤ ${num(cell.num_max)}${u}`
    case 'gte':
      return `≥ ${num(cell.num_min)}${u}`
    case 'pm': {
      const mid = ((cell.num_min ?? 0) + (cell.num_max ?? 0)) / 2
      const tol = ((cell.num_max ?? 0) - (cell.num_min ?? 0)) / 2
      return `${num(mid)} ± ${num(Math.abs(tol))}${u}`
    }
    case 'range_closed':
      return `[${num(cell.num_min)}, ${num(cell.num_max)}]${u}`
    case 'range_lo_open':
      return `(${num(cell.num_min)}, ${num(cell.num_max)}]${u}`
    case 'range_hi_open':
      return `[${num(cell.num_min)}, ${num(cell.num_max)})${u}`
    case 'formula_gte':
      return cell.text_value || `≥ ${num(cell.num_min)}${u}`
    case 'text':
      return cell.text_value ?? ''
    default:
      // chc1 系统目标等表格存纯文本，value_form 为空：有数值格式化，否则原样显示
      if (cell.num_min !== null || cell.num_max !== null) {
        const a = num(cell.num_min)
        const b = num(cell.num_max)
        return (a || b) && a !== b ? `${a} ~ ${b}${u}` : `${a || b}${u}`
      }
      return cell.text_value ?? ''
  }
}

export const FORM_OPTIONS: Array<{ value: ValueForm; label: string }> = [
  { value: 'plain', label: '纯数值' },
  { value: 'lte', label: '≤ 上限' },
  { value: 'gte', label: '≥ 下限' },
  { value: 'pm', label: 'x ± y' },
  { value: 'range_closed', label: '[a, b]' },
  { value: 'range_lo_open', label: '(a, b]' },
  { value: 'range_hi_open', label: '[a, b)' },
  { value: 'text', label: '纯文本' },
]

/** 编辑器的两个输入框按值形式换标签 */
export function formFieldLabels(form: ValueForm): [string, string] | null {
  switch (form) {
    case 'plain':
      return ['数值', '']
    case 'lte':
      return ['上限', '']
    case 'gte':
      return ['下限', '']
    case 'pm':
      return ['中心值', '公差']
    case 'range_closed':
    case 'range_lo_open':
    case 'range_hi_open':
      return ['下界', '上界']
    default:
      return null
  }
}

/** 编辑器输入 → 落库三元组 */
export function toCell(form: ValueForm, a: string, b: string, text?: string): Cell {
  const x = a.trim() === '' ? null : Number(a)
  const y = b.trim() === '' ? null : Number(b)
  const base = { version: null, updated_by: null, updated_at: null }
  switch (form) {
    case 'plain':
      return { ...base, value_form: 'plain', num_min: x, num_max: x, text_value: null }
    case 'lte':
      return { ...base, value_form: 'lte', num_min: null, num_max: x, text_value: null }
    case 'gte':
      return { ...base, value_form: 'gte', num_min: x, num_max: null, text_value: null }
    case 'pm':
      return {
        ...base,
        value_form: 'pm',
        num_min: x === null || y === null ? null : x - Math.abs(y),
        num_max: x === null || y === null ? null : x + Math.abs(y),
        text_value: null,
      }
    case 'range_closed':
    case 'range_lo_open':
    case 'range_hi_open':
      return { ...base, value_form: form, num_min: x, num_max: y, text_value: null }
    default:
      return { ...base, value_form: 'text', num_min: null, num_max: null, text_value: text ?? '' }
  }
}

/** 格值 → 编辑器初值（反向转换，用于回填） */
export function fromCell(cell?: Cell | null): { form: ValueForm; a: string; b: string; text: string } {
  if (!cell) return { form: 'plain', a: '', b: '', text: '' }
  if (cell.value_form === 'text') return { form: 'text', a: '', b: '', text: cell.text_value ?? '' }
  if (!cell.value_form && cell.num_min === null && cell.num_max === null) {
    return { form: 'text', a: '', b: '', text: cell.text_value ?? '' }
  }
  const f = (cell.value_form || 'plain') as ValueForm
  if (f === 'plain') return { form: f, a: num(cell.num_min ?? cell.num_max), b: '', text: '' }
  if (f === 'lte') return { form: f, a: num(cell.num_max), b: '', text: '' }
  if (f === 'gte') return { form: f, a: num(cell.num_min), b: '', text: '' }
  if (f === 'pm') {
    const mid = ((cell.num_min ?? 0) + (cell.num_max ?? 0)) / 2
    const tol = Math.abs(((cell.num_max ?? 0) - (cell.num_min ?? 0)) / 2)
    return { form: f, a: num(mid), b: num(tol), text: '' }
  }
  return { form: f, a: num(cell.num_min), b: num(cell.num_max), text: cell.text_value ?? '' }
}

export const VERDICT_LABEL: Record<string, string> = {
  COMPETITIVE: '有竞争力',
  NON_COMPETITIVE: '无竞争力',
  L: 'L',
  A: 'A',
  C: 'C',
  U: 'U',
}
