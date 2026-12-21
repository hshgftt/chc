/** 通用页面装配契约（与后端 app/schemas/page.py 一一对应） */

export type ValueForm =
  | 'plain'
  | 'lte'
  | 'gte'
  | 'pm'
  | 'range_closed'
  | 'range_lo_open'
  | 'range_hi_open'
  | 'formula_gte'
  | 'text'

export interface Cell {
  value_form: ValueForm | string | null
  num_min: number | null
  num_max: number | null
  text_value: string | null
  version?: number | null
  updated_by?: string | null
  updated_at?: string | null
}

export interface CellIn {
  row_id: string
  field_key: string
  dim_key: string
  value_form: string | null
  num_min: number | null
  num_max: number | null
  text_value: string | null
  version?: number | null
}

export interface Column {
  dim_key: string
  label: string
  role?: string | null
  sort_no: number
  readonly: boolean
  source_id?: string | null
}

export interface Field {
  field_key: string
  label: string
  unit?: string | null
  value_type?: string
  direction?: string | null
  sort_no?: number
  source?: string | null
}

export interface Row {
  row_id: string
  row_key: string
  name: string
  section_key: string
  unit?: string | null
  direction: string
  sort_no: number
  attrs: Record<string, any>
  values: Record<string, Cell>
  verdict?: string | null
  verdict_basis?: Record<string, any> | null
}

export interface Panel {
  key: string
  label: string
  layout: string
  module_key?: string | null
  editable: boolean
  columns: Column[]
  fields: Field[]
  rows: Row[]
  row_columns: Array<{ field_key: string; label: string; options?: Array<{ value: string; label: string }>; dim_key?: string }>
  meta: Record<string, any>
  hint?: string | null
}

export interface PageRevision {
  id: string
  scope_type: string
  scope_id: string
  rev_no: number
  status: 'draft' | 'pending_review' | 'published'
  reason?: string | null
  is_editable: boolean
  published_at?: string | null
}

export interface PageView {
  page_key: string
  title: string
  revision: PageRevision
  ref_pin?: {
    revision_id?: string | null
    rev_no?: number | null
    pinned: boolean
    stale: boolean
    has_newer?: boolean
    latest_revision_id?: string | null
    latest_rev_no?: number | null
  } | null
  platform?: Record<string, any> | null
  sub_project?: Record<string, any> | null
  sources: Record<string, Array<Record<string, any>>>
  project_derived: Record<string, any>
  panels: Panel[]
  notes: Array<Record<string, any>>
  vehicles: Array<{ id: string; full_name: string; [key: string]: any }>
}

export interface FormValueIn {
  page_key?: string
  section_key?: string
  field_key: string
  value_text?: string | null
  version?: number | null
}

export interface SourceIn {
  key?: string | null
  role: string
  seq: number
  vehicle_id?: string | null
  attachment_id?: string | null
}
