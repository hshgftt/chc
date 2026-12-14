<script setup lang="ts">
import { computed, onMounted, reactive, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import * as api from '@/api'
import { PLATFORM_PAGES } from '@/platformPages'

const route = useRoute()
const router = useRouter()

const platforms = ref<any[]>([])
const expandedPlatforms = reactive<Record<number, boolean>>({})
const openSections = reactive({ platform: true, vehicle: true })

const activePlatformId = computed(() => Number(route.params.platformId || 0) || null)

function platformPath(pid: number, page: string) {
  return `/platform/${pid}/${page}`
}

function togglePlatform(pid: number) {
  expandedPlatforms[pid] = !expandedPlatforms[pid]
}

function toggleSection(key: 'platform' | 'vehicle') {
  openSections[key] = !openSections[key]
}

async function loadPlatforms() {
  try {
    platforms.value = (await api.listPlatforms()).items || []
    const target = activePlatformId.value || platforms.value[0]?.id
    if (target) expandedPlatforms[target] = true
  } catch {
    platforms.value = []
  }
}

watch(
  () => route.params.platformId,
  (pid) => {
    const n = Number(pid || 0)
    if (n) expandedPlatforms[n] = true
  },
)

onMounted(loadPlatforms)

function goDefault() {
  if (platforms.value.length) router.push(platformPath(platforms.value[0].id, 'basic'))
}
</script>

<template>
  <div class="app-shell">
    <aside class="sidebar">
      <div class="brand">
        <div class="brand-mark">VD</div>
        <div>
          <div class="brand-title">VD 项目管理</div>
          <div class="brand-sub">性能开发协同平台</div>
        </div>
      </div>

      <div class="sidebar-scroll">
        <!-- 一级：车型看板 -->
        <div class="tree-section">
          <router-link to="/dashboard" class="nav-item" :class="{ active: route.path === '/dashboard' }">
            <span class="nav-icon">◈</span>车型看板
          </router-link>
        </div>

        <!-- 一级：平台开发 → 二级：平台 → 三级：8 个页面 -->
        <div class="tree-section">
          <div class="tree-section-head" @click="toggleSection('platform')">
            <span class="tree-caret" :class="{ open: openSections.platform }">▶</span>
            平台开发
          </div>
          <div v-show="openSections.platform" class="tree-children">
            <div v-for="p in platforms" :key="p.id">
              <div class="tree-node-head" @click="togglePlatform(p.id)">
                <span class="tree-caret" :class="{ open: expandedPlatforms[p.id] }">▶</span>
                <span style="flex: 1">{{ p.name }}</span>
                <span class="module-count">{{ p.module_count }}</span>
              </div>
              <div v-show="expandedPlatforms[p.id]" class="tree-children">
                <router-link
                  v-for="pg in PLATFORM_PAGES"
                  :key="pg.key"
                  :to="platformPath(p.id, pg.key)"
                  class="tree-leaf"
                  :class="{ active: route.path === platformPath(p.id, pg.key) }"
                >
                  {{ pg.label }}
                </router-link>
              </div>
            </div>
            <div v-if="!platforms.length" class="tree-leaf" @click="goDefault">暂无平台</div>
          </div>
        </div>

        <!-- 一级：车型开发 -->
        <div class="tree-section">
          <div class="tree-section-head" @click="toggleSection('vehicle')">
            <span class="tree-caret" :class="{ open: openSections.vehicle }">▶</span>
            车型开发
          </div>
          <div v-show="openSections.vehicle" class="tree-children">
            <router-link
              to="/development-planning"
              class="nav-item sub"
              :class="{ active: route.path === '/development-planning' }"
            >
              开发策划
            </router-link>
            <router-link
              to="/target-definition"
              class="nav-item sub"
              :class="{ active: route.path === '/target-definition' }"
            >
              目标定义
            </router-link>
          </div>
        </div>
      </div>

      <div class="sidebar-foot">
        数据模型：平台结构层 / 指标目录层 / 通用数据层<br />
        平台目标、实车调校等页面按需逐步开放
      </div>
    </aside>
    <div class="main-area">
      <router-view :key="route.fullPath" />
    </div>
  </div>
</template>
