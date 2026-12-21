<script setup lang="ts">
import { computed, onMounted } from 'vue'
import { useRoute } from 'vue-router'
import { usePageView } from '@/composables/usePageView'
import { useMetaStore } from '@/stores/meta'
import { useToastStore } from '@/stores/toast'
import { platformPageKey } from '@/platformPages'
import VersionBar from '@/components/common/VersionBar.vue'
import PanelTable from '@/components/page/PanelTable.vue'
import FormPanel from '@/components/page/FormPanel.vue'
import SourcePicker from '@/components/page/SourcePicker.vue'
import DocList from '@/components/page/DocList.vue'

/**
 * 通用平台页：8 个页面共用一条平台版本轨，页面差异全部来自后端配方（views.py）。
 * 单元格改动进 Pinia pending，450ms 防抖批量 PUT；表单 / 来源 / 备注按板块保存。
 */
const route = useRoute()
const platformId = computed(() => String(route.params.platformId || ''))
const pageKey = platformPageKey(String(route.params.page || route.meta.page || ''))

const ctx = usePageView(
  { kind: 'platform', scopeType: 'platform', id: () => platformId.value },
  pageKey,
)
const meta = useMetaStore()
const toast = useToastStore()

const page = computed(() => ctx.data.value)
const bodyPanels = computed(() => (page.value?.panels || []).filter((p) => p.layout !== 'sources'))
const sourcePanels = computed(() => (page.value?.panels || []).filter((p) => p.layout === 'sources'))

async function saveNow() {
  await ctx.flush()
  if (ctx.error.value) toast.push(ctx.error.value, 'err')
  else toast.push('已保存', 'ok')
}

onMounted(() => {
  void Promise.all([ctx.boot(), meta.loadVehicles().catch(() => {})])
})
</script>

<template>
  <header class="page-header">
    <h1 class="page-title">
      {{ page?.title || '平台开发' }}
      <span class="page-subtitle">
        平台开发 / {{ page?.platform?.name || '加载中…' }} · 页面配方驱动 · 单元格改动自动批量保存
      </span>
    </h1>
    <div class="header-spacer"></div>
    <span v-if="page?.platform" class="tag tag-blue">{{ page.platform.name }}</span>
    <VersionBar
      owner-type="platform"
      :owner-id="platformId"
      :submit-handler="async (reason, comment) => ctx.submit(reason, comment)"
    />
  </header>

  <div class="page-body" v-loading="ctx.loading.value">
    <template v-if="page">
      <div class="form-hint" style="margin-bottom: 10px">
        <template v-if="ctx.isHistory.value">正在只读查看历史版 V{{ page.revision.rev_no }}，不可编辑。</template>
        <template v-else-if="!ctx.editable.value">
          当前 V{{ page.revision.rev_no }} 待审批 / 不可编辑；可撤销提交后继续修改。
        </template>
        <template v-else>
          编辑单元格后 <strong>450ms 自动保存</strong>（{{ pageKey }}，带乐观锁校验）；表单 / 车型来源按板块保存。
        </template>
      </div>

      <template v-for="panel in bodyPanels" :key="panel.key">
        <FormPanel v-if="panel.layout === 'form'" :panel="panel" :ctx="ctx" />
        <DocList v-else-if="panel.layout === 'docs'" :panel="panel" />
        <PanelTable
          v-else-if="panel.layout === 'metric_by_dim' || panel.layout === 'field_by_dim'"
          :panel="panel"
          :ctx="ctx"
        />
        <div v-else class="sub-card">
          <div class="sub-card-head">
            <span class="panel-title" style="font-size: 13px">{{ panel.label }}</span>
            <span class="tag">保留入口</span>
          </div>
          <p class="form-hint" style="padding: 0 12px 12px">{{ panel.hint }}</p>
        </div>
      </template>

      <SourcePicker
        v-for="panel in sourcePanels"
        :key="panel.key"
        :panel="panel"
        :ctx="ctx"
      />
    </template>
    <div v-else-if="!ctx.loading.value" class="empty-state">
      加载失败：{{ ctx.error.value || '页面不存在' }}
    </div>
  </div>

  <div v-if="page" class="footer-bar">
    <span class="form-hint">
      <template v-if="ctx.conflictCount.value">
        有 {{ ctx.conflictCount.value }} 格版本冲突，请刷新后再保存：{{ ctx.error.value }}
      </template>
      <template v-else-if="ctx.error.value">{{ ctx.error.value }}</template>
      <template v-else-if="ctx.pendingCount.value">待保存 {{ ctx.pendingCount.value }} 格…</template>
      <template v-else-if="ctx.saving.value">正在保存…</template>
      <template v-else>所有改动已自动保存。版本提交由审批流控制。</template>
    </span>
    <el-button size="small" :disabled="!ctx.pendingCount.value || !ctx.editable.value" @click="saveNow">
      立即保存
    </el-button>
  </div>
</template>
