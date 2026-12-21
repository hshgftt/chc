<script setup lang="ts">
import { onMounted } from 'vue'
import { useRouter } from 'vue-router'
import { useDashboardStore } from '@/stores/dashboard'

/** 看板：检索 / 加载 / 进入项目都走 Pinia dashboard store */
const router = useRouter()
const dashboard = useDashboardStore()

onMounted(() => {
  void dashboard.load()
})

function openProject(p: any) {
  dashboard.openProject(p)
  router.push('/development-planning')
}
</script>

<template>
  <header class="page-header">
    <h1 class="page-title">
      车型看板<span class="page-subtitle">汇总层 · 项目信息汇总，数据来源于各项目实时数据</span>
    </h1>
    <div class="header-spacer"></div>
    <el-input v-model="dashboard.keyword" clearable placeholder="按品牌 / 平台 / 车系 / 项目检索" style="width: 260px" />
  </header>

  <div class="page-body" v-loading="dashboard.loading">
    <div class="panel">
      <div class="panel-body flush">
        <div class="table-scroll">
          <table class="grid-table" style="width: 100%">
            <thead>
              <tr>
                <th style="width: 110px">车型代号</th>
                <th style="text-align: left">项目名称</th>
                <th style="width: 90px">品牌</th>
                <th style="width: 90px">车系</th>
                <th style="width: 150px">平台</th>
                <th style="width: 90px">子项目数</th>
                <th style="width: 160px">更新时间</th>
                <th style="width: 90px">操作</th>
              </tr>
            </thead>
            <tbody>
              <tr v-for="p in dashboard.filtered" :key="p.id">
                <td><strong>{{ p.code }}</strong></td>
                <td>{{ p.name || '—' }}</td>
                <td>{{ p.brand || '—' }}</td>
                <td>{{ p.series || '—' }}</td>
                <td>{{ p.platform_name || '—' }}</td>
                <td style="text-align: center">{{ p.sub_project_count }}</td>
                <td class="small muted">{{ (p.updated_at || '').slice(0, 19).replace('T', ' ') }}</td>
                <td style="text-align: center">
                  <el-button link type="primary" size="small" @click="openProject(p)">进入项目</el-button>
                </td>
              </tr>
              <tr v-if="!dashboard.filtered.length">
                <td colspan="8" class="muted" style="text-align: center; padding: 24px">暂无项目</td>
              </tr>
            </tbody>
          </table>
        </div>
      </div>
    </div>
    <div class="form-hint" style="margin-top: 8px">
      说明：看板当前展示项目基础汇总（来源 /api/projects）；体系文件到期预警、各阶段进阶时间等字段待后续接入。
    </div>
  </div>
</template>
