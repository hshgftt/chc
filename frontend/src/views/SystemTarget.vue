<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { useRoute } from 'vue-router'
import { ElMessage } from 'element-plus'
import * as api from '@/api'
import PanelSection from '@/components/common/PanelSection.vue'
import VersionBar from '@/components/common/VersionBar.vue'

const route = useRoute()
const platformId = computed(() => Number(route.params.platformId))

const data = ref<any | null>(null)
const loading = ref(false)
const saving = ref(false)

async function load() {
  loading.value = true
  try {
    data.value = await api.getSystemTarget(platformId.value)
  } catch (e: any) {
    ElMessage.error(e.message)
  } finally {
    loading.value = false
  }
}

function collectCells() {
  const cells: Record<string, Record<string, Record<string, string>>> = {}
  for (const mod of data.value?.modules || []) {
    const ds: Record<string, Record<string, string>> = {}
    for (const sec of mod.sections || []) {
      for (const row of sec.rows || []) {
        const vals: Record<string, string> = {}
        for (const col of mod.target_columns || []) {
          const v = row.cells?.[col.key] ?? ''
          if (v !== '' && v !== null && v !== undefined) vals[col.key] = String(v)
        }
        if (Object.keys(vals).length) ds[row.row_key] = vals
      }
    }
    cells[mod.dataset] = ds
  }
  return cells
}

const versionState = ref<any>({ cleared: false, readonly: false, active_version: 1 })
function onVersion(st: any) {
  versionState.value = st
  if (st.readonly) load()
}

async function save() {
  if (versionState.value.readonly) {
    ElMessage.warning('历史版为已归档快照，不支持保存；如需调整请先回到活跃版')
    return
  }
  if (!data.value) return
  saving.value = true
  try {
    data.value = await api.saveSystemTarget(platformId.value, { cells: collectCells() })
    ElMessage.success('保存成功')
  } catch (e: any) {
    ElMessage.error(e.message)
  } finally {
    saving.value = false
  }
}

onMounted(load)
</script>

<template>
  <header class="page-header">
    <h1 class="page-title">
      系统&amp;零部件性能目标
      <span class="page-subtitle">
        平台开发 / {{ data?.platform?.name || '加载中…' }} · KC 与衬套（行与列来自平台结构接口 JSON）
      </span>
    </h1>
    <div class="header-spacer"></div>
    <span v-if="data?.platform" class="tag tag-blue">{{ data.platform.name }}</span>
    <span class="tag">结构驱动</span>
    <VersionBar
      owner-type="platform"
      :owner-id="platformId"
      scope="platform.system_target"
      @loaded="onVersion"
      @upgraded="load"
      @restored="load"
    />
  </header>

  <div class="page-body" v-loading="loading">
    <template v-if="data">
      <div class="form-hint" style="margin-bottom: 10px">
        数据来源：平台表格结构接口 v2.0（KC 的列 = 前/后悬架方案；衬套刚度列 = X/Y/Z/TX/TY/TZ）。
        目标值存通用数据层（dataset = system.&lt;模块键&gt;）；「达成确认」当前保存文本，截图上传与平台主管确认流程待接入。
      </div>

      <PanelSection
        v-for="mod in data.modules"
        :key="mod.module_key"
        :title="mod.module_name"
        :tag="`${mod.module_key} · ${mod.row_count} 行`"
        :default-open="true"
      >
        <div v-if="!mod.sections.length" class="empty-state" style="padding: 20px">
          当前平台在该模块下暂无结构行（接口未返回数据）。
        </div>

        <div v-for="sec in mod.sections" :key="sec.key" class="sub-card">
          <div class="sub-card-head">
            <span class="panel-title" style="font-size: 13px">{{ sec.label }}</span>
            <span class="module-count">{{ sec.rows.length }} 行</span>
          </div>
          <div class="table-scroll">
            <table class="grid-table">
              <thead>
                <tr>
                  <th
                    v-for="f in mod.info_fields"
                    :key="f.key"
                    :class="{ 'sticky-col': f === mod.info_fields[0] }"
                    style="text-align: left"
                  >
                    {{ f.label }}
                  </th>
                  <th
                    v-for="c in mod.target_columns"
                    :key="c.key"
                    :style="{ minWidth: (c.width || 110) + 'px' }"
                    :title="c.key"
                  >
                    {{ c.label }}
                  </th>
                </tr>
              </thead>
              <tbody>
                <tr v-for="row in sec.rows" :key="row.row_key">
                  <td
                    v-for="(f, fi) in mod.info_fields"
                    :key="f.key"
                    :class="{ 'sticky-col': fi === 0 }"
                    style="text-align: left"
                  >
                    {{ row.data[f.key] || '—' }}
                  </td>
                  <td v-for="c in mod.target_columns" :key="c.key" style="text-align: center">
                    <select
                      v-if="c.input === 'select'"
                      class="cell-select"
                      v-model="row.cells[c.key]"
                      style="width: 92px"
                    >
                      <option value="">—</option>
                      <option v-for="opt in c.options || []" :key="opt" :value="opt">{{ opt }}</option>
                    </select>
                    <input
                      v-else
                      class="cell-input num"
                      v-model="row.cells[c.key]"
                      :placeholder="'—'"
                    />
                  </td>
                </tr>
              </tbody>
            </table>
          </div>
        </div>
      </PanelSection>
    </template>
    <div v-else-if="!loading" class="empty-state">平台不存在或加载失败。</div>
  </div>

  <div v-if="data" class="footer-bar">
    <span class="form-hint">
      保存范围：系统&amp;零部件性能目标（KC / 衬套目标 / 衬套刚度 / 衬套参数 / 液压衬套），按模块写入 owner=platform 的 matrix_cell。
    </span>
    <el-button type="primary" :loading="saving" @click="save">保存</el-button>
  </div>
</template>
