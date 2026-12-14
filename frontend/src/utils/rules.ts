/**
 * 前端实时判定（与后端 app/services/rules.py 同口径）：
 * 页面编辑时即时反馈；保存后以后端重算结果为准。
 */
const NUMBER_RE = /-?\d+(?:\.\d+)?/
const EPS = 1e-9

export function parseFirstNumber(value: string | null | undefined): number | null {
  if (value === null || value === undefined) return null
  const m = String(value).replace(/−/g, '-').match(NUMBER_RE)
  if (!m) return null
  const n = Number(m[0])
  return Number.isFinite(n) ? n : null
}

function prefixDirection(value: string): 'lower' | 'higher' | null {
  const v = (value || '').trim()
  if (v.startsWith('≤') || v.startsWith('<=')) return 'lower'
  if (v.startsWith('≥') || v.startsWith('>=')) return 'higher'
  return null
}

export function resolveDirection(metricDirection: string | null | undefined, selfValues: string[], coreValues: string[]) {
  for (const v of selfValues) {
    const d = prefixDirection(v)
    if (d) return d
  }
  if (selfValues.some((v) => parseFirstNumber(v) !== null)) return metricDirection || 'higher'
  for (const v of coreValues) {
    const d = prefixDirection(v)
    if (d) return d
  }
  if (coreValues.some((v) => parseFirstNumber(v) !== null)) return metricDirection || 'higher'
  return metricDirection || 'higher'
}

export function judgeCompetitiveness(metricDirection: string | null | undefined, selfValues: string[], coreValues: string[]) {
  const selfNums = selfValues.map(parseFirstNumber).filter((n): n is number => n !== null)
  const coreNums = coreValues.map(parseFirstNumber).filter((n): n is number => n !== null)
  if (!selfNums.length || !coreNums.length) return null
  const dir = resolveDirection(metricDirection, selfValues, coreValues)
  if (dir === 'lower') {
    return Math.min(...selfNums) <= Math.min(...coreNums) + EPS ? 'COMPETITIVE' : 'NON_COMPETITIVE'
  }
  return Math.max(...selfNums) >= Math.max(...coreNums) - EPS ? 'COMPETITIVE' : 'NON_COMPETITIVE'
}

export function judgeLacu(selfValues: string[], coreValues: string[]): string | null {
  const selfScores = selfValues.map(parseFirstNumber).filter((n): n is number => n !== null)
  const coreScores = coreValues.map(parseFirstNumber).filter((n): n is number => n !== null)
  if (!selfScores.length || !coreScores.length) return null
  const diff = Math.max(...selfScores) - Math.max(...coreScores)
  if (diff >= 0.5 - EPS) return 'L'
  if (diff >= 0.25 - EPS) return 'A'
  if (diff >= -EPS) return 'C'
  return 'U'
}

export function normalizeValue(fmt: string | null | undefined, value: string | null | undefined): string {
  const v = (value ?? '').trim()
  if (fmt === 'lte' || fmt === 'gte') {
    const stripped = v.replace(/^[≤≥]+/, '').replace(/^[<>=]+/, '').trim()
    if (!stripped) return ''
    return (fmt === 'lte' ? '≤' : '≥') + stripped
  }
  return v
}

/** 车辆全名去掉 4 位年份及其后部分（表头展示用，下拉仍保留全名） */
export function shortVehicleName(fullName: string | null | undefined): string {
  if (!fullName) return ''
  const parts = String(fullName).split('-')
  if (parts.length >= 3) return `${parts[0]}-${parts[1]}`
  return String(fullName)
}

export function fmtNum(v: any): string {
  if (v === null || v === undefined || v === '') return ''
  const n = Number(v)
  if (!Number.isFinite(n)) return String(v)
  return Number.isInteger(n) ? String(n) : String(Number(n.toFixed(4)))
}
